"""Run the pipeline locally without AWS. Exits with 1 when the gate blocks the model.

    python scripts/local_pipeline.py                    # should pass
    python scripts/local_pipeline.py --corrupt-labels   # should be blocked
"""
import argparse
import datetime
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]


def run(script, *args):
    print(f"\n--- {script} ---", flush=True)
    subprocess.run([sys.executable, str(ROOT / "ml" / script), *map(str, args)], check=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--corrupt-labels", action="store_true")
    p.add_argument("--work-dir", type=pathlib.Path)
    a = p.parse_args()
    work = a.work_dir or ROOT / ".local" / ("corrupt" if a.corrupt_labels else "good")

    run("prepare.py", "--input", ROOT / "data", "--train", work / "train", "--test", work / "test")
    run("train.py", "--train", work / "train", "--model-dir", work / "model",
        "--corrupt-labels", str(a.corrupt_labels).lower())
    run("evaluate.py", "--model", work / "model", "--test", work / "test",
        "--config", ROOT / "config", "--output", work / "evaluation")

    report = json.loads((work / "evaluation" / "evaluation.json").read_text())
    registry = work / "registry.json"
    registry.unlink(missing_ok=True)
    if not report["gate"]["passed"]:
        failed = [k for k, ok in report["gate"]["checks"].items() if not ok]
        print(f"\nGATE FAILED: model NOT registered. Failed checks: {', '.join(failed)}")
        return 1
    registry.write_text(json.dumps({
        "status": "PendingManualApproval",
        "registered_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "metrics": report["metrics"],
    }, indent=2))
    print("\nGATE PASSED: model registered locally as PendingManualApproval")
    return 0


if __name__ == "__main__":
    sys.exit(main())
