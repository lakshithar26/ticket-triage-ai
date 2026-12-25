"""Serving functions used by the SageMaker scikit-learn container."""
import json
import os

import joblib


def model_fn(model_dir):
    return joblib.load(os.path.join(model_dir, "model.joblib"))


def input_fn(body, content_type):
    if content_type != "application/json":
        raise ValueError(f"Unsupported content type: {content_type}")
    text = json.loads(body)["text"]
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-empty string")
    return text


def predict_fn(text, model):
    probs = model.predict_proba([text])[0]
    best = probs.argmax()
    return {
        "priority": str(model.classes_[best]),
        "confidence": round(float(probs[best]), 4),
        "probabilities": {str(c): round(float(p), 4) for c, p in zip(model.classes_, probs)},
    }


def output_fn(prediction, accept):
    return json.dumps(prediction)
