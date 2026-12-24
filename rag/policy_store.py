"""Small, local-only policy index with an optional sentence-transformers backend."""
from __future__ import annotations

import math
import re
from collections import Counter
from pathlib import Path

POLICY_DIR = Path(__file__).resolve().parents[1] / "policies"
_TOKEN = re.compile(r"[a-z0-9][a-z0-9_-]*", re.I)
_INDEX = None


def _chunks(text: str, size: int = 700) -> list[str]:
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks = []
    for paragraph in paragraphs:
        words, current, length = paragraph.split(), [], 0
        for word in words:
            if current and length + len(word) + 1 > size:
                chunks.append(" ".join(current)); current, length = [], 0
            current.append(word); length += len(word) + 1
        if current: chunks.append(" ".join(current))
    return chunks


def _load():
    global _INDEX
    if _INDEX is not None: return _INDEX
    docs = [{"source": path.name, "snippet": snippet}
            for path in sorted(POLICY_DIR.glob("*.md"))
            for snippet in _chunks(path.read_text(encoding="utf-8"))]
    if not docs: raise FileNotFoundError(f"No policy documents found in {POLICY_DIR}")
    try:
        from sentence_transformers import SentenceTransformer
        model = SentenceTransformer("all-MiniLM-L6-v2")
        vectors = model.encode([d["snippet"] for d in docs], normalize_embeddings=True)
        _INDEX = ("semantic", docs, model, vectors)
        return _INDEX
    except Exception:
        pass
    tokenized = [Counter(_TOKEN.findall(d["snippet"].lower())) for d in docs]
    df = Counter(token for row in tokenized for token in row)
    total, vectors = len(tokenized), []
    for row in tokenized:
        vector = {t: n * math.log((1 + total) / (1 + df[t])) for t, n in row.items()}
        norm = math.sqrt(sum(v * v for v in vector.values())) or 1.0
        vectors.append({t: v / norm for t, v in vector.items()})
    _INDEX = ("tfidf", docs, vectors, df)
    return _INDEX


def reset_policy_index() -> None:
    global _INDEX
    _INDEX = None


def search_policy_docs(query: str, top_k: int = 3) -> list[dict]:
    if not isinstance(query, str) or not query.strip() or top_k < 1: return []
    kind, docs, vectors, extra = _load()
    if kind == "semantic":
        encoded = vectors.encode([query], normalize_embeddings=True)[0]
        scored = [(float(sum(a * b for a, b in zip(encoded, vector))), i)
                  for i, vector in enumerate(extra)]
    else:
        df = extra; tokens = Counter(_TOKEN.findall(query.lower())); total = len(docs)
        q = {t: n * math.log((1 + total) / (1 + df[t])) for t, n in tokens.items() if t in df}
        norm = math.sqrt(sum(v * v for v in q.values())) or 1.0
        q = {t: v / norm for t, v in q.items()}
        scored = [(float(sum(q.get(t, 0.0) * v for t, v in vector.items())), i)
                  for i, vector in enumerate(vectors)]
    scored.sort(key=lambda x: (-x[0], docs[x[1]]["source"], x[1]))
    return [{**docs[i], "score": round(score, 6)} for score, i in scored[:top_k]]
