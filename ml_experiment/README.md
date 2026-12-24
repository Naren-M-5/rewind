# REWIND dispute-recovery classifier experiment

This experiment is deliberately isolated from REWIND's runtime. It compares a
fine-tuned `distilbert-base-uncased` classifier with a TF-IDF + Logistic
Regression baseline on the synthetic cases in `../evals/cases_50.jsonl`.

## Local run

From the repository root:

```powershell
python -m pip install -r ml_experiment/requirements-ml.txt
python ml_experiment/train_classifier.py --epochs 2
```

The script auto-selects CUDA, Apple MPS, or CPU. Results are written to
`ml_experiment/results_comparison.md`.

## Google Colab

Upload or clone the repository, then run:

```python
%cd /content/rewind-main
!pip install -r ml_experiment/requirements-ml.txt
!python ml_experiment/train_classifier.py --epochs 2
```

Enable a GPU in **Runtime → Change runtime type → T4 GPU** for faster
fine-tuning. The split uses a fixed seed and preserves every action class in
train, validation, and test. The 50 cases are small and synthetic, so metrics
are an engineering comparison rather than a production-quality benchmark.

## Outputs

The console reports accuracy, macro F1, per-class precision/recall/F1,
confusion matrices, and average inference latency. The markdown comparison
also records the split sizes, device, model, and both model summaries.
