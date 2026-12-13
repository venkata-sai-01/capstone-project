"""Score independently labeled helmet and driver-belt observations from CSV."""
import argparse
import csv
import json
from pathlib import Path


def evaluate(rows):
    groups = {}
    seen = set()
    for row in rows:
        task, sample = row["task"], row["sample_id"].strip()
        if task not in {"helmet", "seatbelt"} or not sample or (task, sample) in seen:
            raise ValueError("Expected a unique sample_id per helmet or seatbelt task")
        seen.add((task, sample))
        actual, prediction = row["actual"], row["predicted"]
        if actual not in {"worn", "absent"} or prediction not in {"worn","absent","unknown"}:
            raise ValueError("Expected worn or absent, with unknown allowed only for predictions")
        g = groups.setdefault(task, dict(total=0, correct=0, unknown=0, tp=0, fp=0, absent=0))
        g["total"] += 1
        g["correct"] += actual == prediction
        g["unknown"] += prediction == "unknown"
        g["tp"] += actual == prediction == "absent"
        g["fp"] += actual == "worn" and prediction == "absent"
        g["absent"] += actual == "absent"
    if not groups:
        raise ValueError("No labeled observations")
    for g in groups.values():
        g["accuracy"] = g["correct"]/g["total"]
        g["recall"] = g["tp"]/g["absent"] if g["absent"] else None
        g["precision"] = g["tp"]/(g["tp"]+g["fp"]) if g["tp"]+g["fp"] else None
    return groups


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    args = parser.parse_args()
    with args.csv.open(encoding="utf-8-sig", newline="") as f:
        print(json.dumps(evaluate(csv.DictReader(f)), indent=2))

