"""Isolated DistilBERT versus TF-IDF baseline experiment for REWIND cases."""
from __future__ import annotations

import argparse
import json
import random
import time
from pathlib import Path


LABELS = ["refund", "redelivery", "human_review"]
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CASES = ROOT / "evals" / "cases_50.jsonl"
DEFAULT_RESULTS = Path(__file__).resolve().parent / "results_comparison.md"


def load_cases(path=DEFAULT_CASES):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def serialize_case(case):
    """Turn evidence into text while keeping the expected label out of input."""
    return json.dumps({"category": case["category"], "evidence": case["db_seed_data"]}, sort_keys=True)


def stratified_split(cases, seed=17, train_fraction=.6, val_fraction=.2):
    rng = random.Random(seed)
    buckets = {label: [] for label in LABELS}
    for case in cases:
        if case["expected_action"] not in buckets:
            raise ValueError(f"Unknown label: {case['expected_action']}")
        buckets[case["expected_action"]].append(case)
    split = {"train": [], "val": [], "test": []}
    for label in LABELS:
        rows = buckets[label]
        rng.shuffle(rows)
        n = len(rows)
        n_train = max(1, int(n * train_fraction))
        n_val = max(1, int(n * val_fraction))
        if n_train + n_val >= n:
            n_train, n_val = n - 2, 1
        split["train"].extend(rows[:n_train])
        split["val"].extend(rows[n_train:n_train + n_val])
        split["test"].extend(rows[n_train + n_val:])
    for rows in split.values():
        rng.shuffle(rows)
    return split


def classification_report(name, y_true, y_pred, labels=LABELS):
    from sklearn.metrics import accuracy_score, classification_report as sk_report, confusion_matrix, f1_score
    report = sk_report(y_true, y_pred, labels=labels, output_dict=True, zero_division=0)
    return {"name": name, "accuracy": accuracy_score(y_true, y_pred),
            "macro_f1": f1_score(y_true, y_pred, labels=labels, average="macro", zero_division=0),
            "per_class": {label: {metric: report[label][metric] for metric in ("precision", "recall", "f1-score")}
                          for label in labels}, "matrix": confusion_matrix(y_true, y_pred, labels=labels).tolist()}


def run_baseline(train, test):
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    vectorizer = TfidfVectorizer(ngram_range=(1, 2), min_df=1, sublinear_tf=True)
    x_train = vectorizer.fit_transform([serialize_case(c) for c in train])
    model = LogisticRegression(max_iter=1000, random_state=17)
    model.fit(x_train, [c["expected_action"] for c in train])
    texts = [serialize_case(c) for c in test]
    started = time.perf_counter()
    predictions = model.predict(vectorizer.transform(texts))
    latency = (time.perf_counter() - started) * 1000 / max(1, len(texts))
    result = classification_report("TF-IDF + Logistic Regression", [c["expected_action"] for c in test], predictions)
    result["latency_ms"] = latency
    return result


def choose_device(torch):
    if torch.cuda.is_available(): return torch.device("cuda")
    if hasattr(torch.backends, "mps") and torch.backends.mps.is_available(): return torch.device("mps")
    return torch.device("cpu")


def run_transformer(train, val, test, model_name, epochs, batch_size, learning_rate, seed):
    import numpy as np
    import torch
    from torch.utils.data import DataLoader, Dataset
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    torch.manual_seed(seed)
    if torch.cuda.is_available(): torch.cuda.manual_seed_all(seed)
    device = choose_device(torch)
    tokenizer = AutoTokenizer.from_pretrained(model_name)
    model = AutoModelForSequenceClassification.from_pretrained(model_name, num_labels=len(LABELS), id2label=dict(enumerate(LABELS)), label2id={v: i for i, v in enumerate(LABELS)})
    model.to(device)

    class Cases(Dataset):
        def __init__(self, rows):
            self.rows = rows
        def __len__(self): return len(self.rows)
        def __getitem__(self, index):
            row = self.rows[index]
            encoded = tokenizer(serialize_case(row), truncation=True, padding="max_length", max_length=256, return_tensors="pt")
            return {key: value.squeeze(0) for key, value in encoded.items()} | {"labels": torch.tensor(LABELS.index(row["expected_action"]), dtype=torch.long)}

    train_loader = DataLoader(Cases(train), batch_size=batch_size, shuffle=True)
    optimizer = torch.optim.AdamW(model.parameters(), lr=learning_rate)
    model.train()
    for _ in range(epochs):
        for batch in train_loader:
            batch = {key: value.to(device) for key, value in batch.items()}
            optimizer.zero_grad(set_to_none=True)
            loss = model(**batch).loss
            loss.backward()
            optimizer.step()
    # Validation is intentionally computed to make the split explicit and
    # available for extension, while final comparison uses the held-out test.
    model.eval()
    with torch.no_grad():
        for batch in DataLoader(Cases(val), batch_size=batch_size):
            batch = {key: value.to(device) for key, value in batch.items()}
            model(**batch)
        predictions = []
        started = time.perf_counter()
        for batch in DataLoader(Cases(test), batch_size=batch_size):
            batch = {key: value.to(device) for key, value in batch.items()}
            predictions.extend(model(**{key: value for key, value in batch.items() if key != "labels"}).logits.argmax(-1).cpu().tolist())
        latency = (time.perf_counter() - started) * 1000 / max(1, len(test))
    result = classification_report("DistilBERT fine-tuned", [c["expected_action"] for c in test], [LABELS[i] for i in predictions])
    result["latency_ms"] = latency
    result["device"] = str(device)
    return result


def markdown_result(result):
    lines = [f"### {result['name']}", "", "| Metric | Value |", "|---|---:|",
             f"| Accuracy | {result['accuracy']:.4f} |", f"| Macro F1 | {result['macro_f1']:.4f} |",
             f"| Avg inference latency (ms/sample) | {result['latency_ms']:.3f} |", "", "| Class | Precision | Recall | F1 |", "|---|---:|---:|---:|"]
    lines += [f"| {label} | {result['per_class'][label]['precision']:.4f} | {result['per_class'][label]['recall']:.4f} | {result['per_class'][label]['f1-score']:.4f} |" for label in LABELS]
    lines += ["", "Confusion matrix (rows = expected, columns = predicted; order: `refund`, `redelivery`, `human_review`):", "", "```text", *[" ".join(map(str, row)) for row in result["matrix"]], "```"]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--model", default="distilbert-base-uncased")
    parser.add_argument("--epochs", type=int, default=2)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--learning-rate", type=float, default=5e-5)
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument("--output", type=Path, default=DEFAULT_RESULTS)
    args = parser.parse_args(argv)
    split = stratified_split(load_cases(args.cases), seed=args.seed)
    baseline = run_baseline(split["train"], split["test"])
    transformer = run_transformer(split["train"], split["val"], split["test"], args.model, args.epochs, args.batch_size, args.learning_rate, args.seed)
    report = ["# REWIND ML experiment results", "", f"Dataset: `{args.cases}`; seed: `{args.seed}`; split sizes: train={len(split['train'])}, val={len(split['val'])}, test={len(split['test'])}.", "", "| Model | Accuracy | Macro F1 | Latency ms/sample |", "|---|---:|---:|---:|"]
    for result in (baseline, transformer):
        report.append(f"| {result['name']} | {result['accuracy']:.4f} | {result['macro_f1']:.4f} | {result['latency_ms']:.3f} |")
    report += ["", markdown_result(baseline), "", markdown_result(transformer)]
    args.output.write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(report))


if __name__ == "__main__":
    main()
