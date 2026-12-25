"""Train the ticket priority classifier. Runs locally or as a SageMaker Training job."""
import argparse
import os
import shutil

import joblib
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline


def main(a):
    df = pd.read_csv(os.path.join(a.train, "train.csv"))
    y = df["priority"]
    if a.corrupt_labels == "true":
        # Deliberate fault used to prove that the evaluation gate blocks a bad model.
        print("WARNING: training labels are being shuffled on purpose")
        y = y.sample(frac=1, random_state=0).reset_index(drop=True)
    model = make_pipeline(
        TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True),
        LogisticRegression(C=a.C, max_iter=1000, class_weight="balanced"),
    )
    model.fit(df["text"], y)
    os.makedirs(a.model_dir, exist_ok=True)
    joblib.dump(model, os.path.join(a.model_dir, "model.joblib"))
    # Ship the serving code inside the model archive so every version is self-contained.
    code_dir = os.path.join(a.model_dir, "code")
    os.makedirs(code_dir, exist_ok=True)
    here = os.path.dirname(os.path.abspath(__file__))
    shutil.copy(os.path.join(here, "inference.py"), code_dir)
    print("Model saved")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--C", type=float, default=5.0)
    p.add_argument("--corrupt-labels", choices=["true", "false"], default="false")
    p.add_argument("--train", default=os.environ.get("SM_CHANNEL_TRAIN", "/opt/ml/input/data/train"))
    p.add_argument("--model-dir", default=os.environ.get("SM_MODEL_DIR", "/opt/ml/model"))
    main(p.parse_args())
