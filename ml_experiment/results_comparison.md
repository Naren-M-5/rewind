# REWIND ML experiment results

Dataset: `C:\Users\Nithish\Downloads\rewind-main\rewind-main\evals\cases_50.jsonl`; seed: `17`; split sizes: train=29, val=9, test=12.

| Model | Accuracy | Macro F1 | Latency ms/sample |
|---|---:|---:|---:|
| TF-IDF + Logistic Regression | 0.6667 | 0.2667 | 0.271 |
| DistilBERT fine-tuned | 0.6667 | 0.2667 | 122.111 |

### TF-IDF + Logistic Regression

| Metric | Value |
|---|---:|
| Accuracy | 0.6667 |
| Macro F1 | 0.2667 |
| Avg inference latency (ms/sample) | 0.271 |

| Class | Precision | Recall | F1 |
|---|---:|---:|---:|
| refund | 0.0000 | 0.0000 | 0.0000 |
| redelivery | 0.0000 | 0.0000 | 0.0000 |
| human_review | 0.6667 | 1.0000 | 0.8000 |

Confusion matrix (rows = expected, columns = predicted; order: `refund`, `redelivery`, `human_review`):

```text
0 0 3
0 0 1
0 0 8
```

### DistilBERT fine-tuned

| Metric | Value |
|---|---:|
| Accuracy | 0.6667 |
| Macro F1 | 0.2667 |
| Avg inference latency (ms/sample) | 122.111 |

| Class | Precision | Recall | F1 |
|---|---:|---:|---:|
| refund | 0.0000 | 0.0000 | 0.0000 |
| redelivery | 0.0000 | 0.0000 | 0.0000 |
| human_review | 0.6667 | 1.0000 | 0.8000 |

Confusion matrix (rows = expected, columns = predicted; order: `refund`, `redelivery`, `human_review`):

```text
0 0 3
0 0 1
0 0 8
```
