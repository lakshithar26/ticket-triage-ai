import json
import pathlib

from ml.evaluate import apply_gate, compute_metrics

GATE = json.loads((pathlib.Path(__file__).parents[1] / "config" / "gate.json").read_text())


def test_perfect_model_passes():
    y = ["low", "medium", "high"] * 10
    assert apply_gate(compute_metrics(y, y, "low"), GATE)["passed"] == 1


def test_majority_model_fails():
    y = ["low"] * 20 + ["medium"] * 5 + ["high"] * 5
    assert apply_gate(compute_metrics(y, ["low"] * 30, "low"), GATE)["passed"] == 0


def test_accurate_model_that_hides_high_tickets_fails():
    """95% macro performance is not enough if urgent tickets are marked low."""
    y = ["low", "medium", "high"] * 20
    pred = y[:]
    pred[2] = pred[5] = "low"
    result = apply_gate(compute_metrics(y, pred, "low"), GATE)
    assert result["checks"]["macro_f1"] and not result["checks"]["high_as_low_rate"]
    assert result["passed"] == 0
