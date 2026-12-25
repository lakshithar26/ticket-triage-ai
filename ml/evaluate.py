"""Evaluate a model and apply the release gate.

The same file runs in the SageMaker pipeline and in the local failure test, so
both use one definition of "good enough". Kept self-contained because a
Processing job uploads a single script.
"""
import argparse
import json
import os
import tarfile

import joblib
import pandas as pd
from sklearn.metrics import classification_report, confusion_matrix, f1_score, recall_score

LABELS = ["low", "medium", "high"]


def compute_metrics(y_true, y_pred, majority):
    high = [p for t, p in zip(y_true, y_pred) if t == "high"]
    macro = f1_score(y_true, y_pred, average="macro", labels=LABELS, zero_division=0)
    base = f1_score(y_true, [majority] * len(y_true), average="macro", labels=LABELS, zero_division=0)
    return {
        "macro_f1": round(float(macro), 4),
        "high_recall": round(float(recall_score(y_true, y_pred, labels=["high"], average="macro", zero_division=0)), 4),
        "high_as_low_rate": round(high.count("low") / max(len(high), 1), 4),
        "baseline_macro_f1": round(float(base), 4),
        "macro_f1_gain_over_baseline": round(float(macro - base), 4),
    }


def apply_gate(m, g):
    checks = {
        "macro_f1": m["macro_f1"] >= g["min_macro_f1"],
        "high_recall": m["high_recall"] >= g["min_high_recall"],
        "high_as_low_rate": m["high_as_low_rate"] <= g["max_high_as_low_rate"],
        "gain_over_baseline": m["macro_f1_gain_over_baseline"] >= g["min_macro_f1_gain_over_baseline"],
    }
    # "passed" is an integer because the pipeline's ConditionStep compares numbers.
    return {"passed": int(all(checks.values())), "checks": checks, "thresholds": g}


def main(a):
    archive = os.path.join(a.model, "model.tar.gz")
    if os.path.exists(archive):
        with tarfile.open(archive) as t:  # produced by our own training job
            t.extractall(a.model)
    model = joblib.load(os.path.join(a.model, "model.joblib"))
    test = pd.read_csv(os.path.join(a.test, "test.csv"))
    pred = model.predict(test["text"])
    metrics = compute_metrics(list(test["priority"]), list(pred), test["priority"].mode()[0])
    with open(os.path.join(a.config, "gate.json")) as f:
        gate = apply_gate(metrics, json.load(f))
    report = {
        "metrics": metrics,
        "gate": gate,
        "test_rows": len(test),
        "labels": LABELS,
        "confusion_matrix": confusion_matrix(test["priority"], pred, labels=LABELS).tolist(),
    }
    os.makedirs(a.output, exist_ok=True)
    with open(os.path.join(a.output, "evaluation.json"), "w") as f:
        json.dump(report, f, indent=2)
    print(classification_report(test["priority"], pred, zero_division=0))
    print(json.dumps({"metrics": metrics, "gate": gate}, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    base = "/opt/ml/processing/"
    p.add_argument("--model", default=base + "model")
    p.add_argument("--test", default=base + "test")
    p.add_argument("--config", default=base + "config")
    p.add_argument("--output", default=base + "evaluation")
    main(p.parse_args())
