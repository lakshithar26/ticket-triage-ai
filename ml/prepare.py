"""Clean, de-duplicate and split the tickets. Runs locally or as a Processing job."""
import argparse
import os

import pandas as pd
from sklearn.model_selection import train_test_split

LABELS = {"low", "medium", "high"}


def main(a):
    df = pd.read_csv(os.path.join(a.input, "tickets.csv")).dropna()
    unknown = set(df["priority"]) - LABELS
    if unknown:
        raise ValueError(f"Unexpected labels: {unknown}")
    df["text"] = df["subject"] + " " + df["body"]
    # Identical text in both splits would leak the answer into the test set.
    df = df.drop_duplicates("text")
    train, test = train_test_split(df, test_size=0.25, stratify=df["priority"], random_state=42)
    for name, part, folder in (("train", train, a.train), ("test", test, a.test)):
        os.makedirs(folder, exist_ok=True)
        part[["text", "priority"]].to_csv(os.path.join(folder, f"{name}.csv"), index=False)
        print(f"{name}: {len(part)} rows")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--input", default="/opt/ml/processing/input")
    p.add_argument("--train", default="/opt/ml/processing/train")
    p.add_argument("--test", default="/opt/ml/processing/test")
    main(p.parse_args())
