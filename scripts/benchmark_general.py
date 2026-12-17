"""Evaluate the general camera detector on fixed IDD splits and simulated weather."""

import argparse
import hashlib
import json
import time
from pathlib import Path

import cv2
import numpy as np
import yaml

from scripts.compare_idd_vehicles import load_yolo_labels, match_boxes
from scripts.prepare_weather import variants
from src.yolo_detector import YOLO26Detector
from src.services.visibility import EnvironmentalAdaptivityEngine, fit_frame

CLASSES = ("car", "motorcycle", "bus", "truck", "bicycle", "train")
ROOT = Path("datasets/idd_vehicle_pilot")


def metrics(actual, predicted, hits):
    return dict(
        labeled=actual,
        predicted=predicted,
        matched=hits,
        precision=round(hits / predicted, 4) if predicted else None,
        recall=round(hits / actual, 4) if actual else None,
        f1=round(2 * hits / (actual + predicted), 4) if actual + predicted else None,
    )


def measure(model, paths, thresholds, mode, weather="original"):
    labels = yaml.safe_load((ROOT / "data.yaml").read_text())["names"]
    totals = {t: {c: np.zeros(3, dtype=int) for c in CLASSES} for t in thresholds}
    model.full_frame_only = mode != "baseline"
    enhance = EnvironmentalAdaptivityEngine()
    elapsed = 0
    for i, path in enumerate(paths):
        frame = cv2.imread(str(path))
        truth, classes = load_yolo_labels(
            path.parent.parent / "labels" / (path.stem + ".txt"),
            frame.shape[:2],
            edge_tolerance_pixels=1.1,
        )
        frame, scale, offset = fit_frame(frame, 1280, 720)
        if weather != "original":
            frame = dict(variants(frame, i))[weather]
        start = time.perf_counter()
        if mode == "baseline":
            frame = enhance.enhance_frame(frame, gamma=1.05)
        elif mode == "detail":
            frame = enhance.prepare(frame, model, False, True)

        boxes, _, ids, scores, names = model.infer(frame, min(thresholds))
        elapsed += time.perf_counter() - start
        for c in CLASSES:
            actual = truth[classes == labels.index(c)].copy()
            actual = actual * scale + offset
            for t in thresholds:
                mask = (ids == names.index(c)) & (scores >= t)
                missed = match_boxes(actual, boxes[mask], scores[mask])
                totals[t][c] += (len(actual), mask.sum(), (~missed).sum())
    report = {}
    for t, counts in totals.items():
        report[str(t)] = {c: metrics(*row.tolist()) for c, row in counts.items()}
        report[str(t)]["overall"] = metrics(*sum(counts.values()).tolist())
    return dict(frames=len(paths), fps=round(len(paths) / elapsed, 2), results=report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, default=Path("assets/models/yolo26s.pt"))
    parser.add_argument("--split", choices=["val", "test"], default="val")
    parser.add_argument("--mode", choices=["baseline", "raw", "detail"], default="raw")
    parser.add_argument("--threshold", type=float)
    parser.add_argument("--weather", action="store_true")
    args = parser.parse_args()
    if args.split == "test" and not args.threshold:
        parser.error("Select a fixed threshold on validation first")
    paths = sorted((ROOT / args.split / "images").glob("*.jpg"))
    if not paths:
        raise ValueError("Missing IDD pilot images")
    model = YOLO26Detector(args.model)
    model.input_height = 1280 if args.mode == "detail" else 640
    model.full_frame_only = True
    model.infer(np.zeros((720, 1280, 3), np.uint8), 0.4)
    thresholds = (
        [args.threshold] if args.threshold else [0.15, 0.2, 0.25, 0.3, 0.35, 0.4]
    )
    out = dict(
        model=args.model.name,
        sha256=hashlib.sha256(args.model.read_bytes()).hexdigest(),
        split=args.split,
        size=model.input_height,
        mode=args.mode,
        input="1280x720",
        iou=0.5,
        timing="Warm CPU preprocessing, detection and tracking only",
        frames=[p.name for p in paths],
    )
    for condition in ["original", "night", "rain"] if args.weather else ["original"]:
        out[condition] = result = measure(
            model, paths, thresholds, args.mode, condition
        )
        print(
            condition,
            result["fps"],
            {t: v["overall"] for t, v in result["results"].items()},
            flush=True,
        )
        folder = Path("reports/general")
        folder.mkdir(exist_ok=True, parents=True)
        (folder / f"{args.model.stem}-{args.split}-{args.mode}-fitted.json").write_text(
            json.dumps(out, indent=2)
        )


if __name__ == "__main__":
    main()
