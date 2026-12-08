"""Compare two vehicle checkpoints on the same IDD test frames, by class name."""

import argparse
import json
from pathlib import Path

import cv2
import numpy as np
import yaml
from ultralytics import YOLO

from scripts.evaluate_yolo import box_iou, collect_dataset, load_yolo_labels


TARGETS = ("car", "motorcycle", "autorickshaw")


def match_boxes(truth, boxes, scores):
    """Match predictions once each, in descending confidence order."""
    missed = np.ones(len(truth), dtype=bool)
    for index in np.argsort(-scores, kind="stable"):
        candidates = np.flatnonzero(missed)
        overlaps = box_iou(boxes[index], truth[candidates])
        if len(overlaps) and overlaps.max() >= 0.5:
            missed[candidates[overlaps.argmax()]] = False
    return missed


def evaluate(checkpoint, samples, names):
    model = YOLO(str(checkpoint))
    counts = {name: dict(labeled=0, predicted=0, matched=0) for name in TARGETS}
    example = None
    for path, labels in samples:
        frame = cv2.imread(str(path))
        truth, classes = load_yolo_labels(labels, frame.shape[:2], edge_tolerance_pixels=1.1)
        result = model.predict(frame, imgsz=640, conf=0.25, device="cpu", verbose=False)[0]
        boxes = result.boxes.xyxy.cpu().numpy()
        scores = result.boxes.conf.cpu().numpy()
        predicted = np.array([model.names[int(i)] for i in result.boxes.cls.tolist()], dtype=str)
        for name in TARGETS:
            labeled = truth[classes == names.index(name)]
            selected = predicted == name
            missed = match_boxes(labeled, boxes[selected], scores[selected])
            counts[name]["labeled"] += len(labeled)
            counts[name]["predicted"] += int(sum(selected))
            counts[name]["matched"] += int(sum(~missed))
            if example is None and name == "autorickshaw":
                for box in labeled[missed]:
                    if min(box[2:] - box[:2]) >= 55:
                        example = {"frame": path.name, "class": name, "box": box.astype(int).tolist()}
                        break
    for metrics in counts.values():
        tp = metrics["matched"]
        metrics["precision"] = tp / metrics["predicted"] if metrics["predicted"] else None
        metrics["recall"] = tp / metrics["labeled"] if metrics["labeled"] else None
    return {"checkpoint": str(checkpoint), "classes": counts}, example


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--trained", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    config = yaml.safe_load(args.data.read_text())
    images = args.data.parent / config.get("path", ".") / config["test"]
    samples = collect_dataset(images, images.parent / "labels")
    report = {"frames": [p.name for p, _ in samples], "confidence": 0.25, "match_iou": 0.5}
    report["baseline"], _ = evaluate(args.baseline, samples, config["names"])
    report["fine_tuned"], example = evaluate(args.trained, samples, config["names"])
    args.output.mkdir(parents=True, exist_ok=True)
    if example:
        frame = cv2.imread(str(images / example["frame"]))
        x1, y1, x2, y2 = example["box"]
        cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 200, 255), 4)
        if not cv2.imwrite(str(args.output / "missed-autorickshaw.jpg"), frame):
            raise OSError("Could not save annotated test frame")
    report["fine_tuned_miss"] = example
    (args.output / "comparison.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
