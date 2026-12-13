"""Compare IDD models on identical pilot test frames at the dashboard cutoff."""
import hashlib
import json
import time
from pathlib import Path

import cv2
import numpy as np
import yaml
from ultralytics import YOLO

from scripts.compare_idd_vehicles import match_boxes, load_yolo_labels, TARGETS


def benchmark(path, samples, names):
    model = YOLO(path)
    counts = {c: dict(found=0, labeled=0, predicted=0, exact=0) for c in TARGETS}
    elapsed = 0
    model.predict(np.zeros((720, 1280, 3), np.uint8), device="cpu", verbose=False)
    for p in samples:
        frame = cv2.imread(str(p))
        labels = p.parent.parent / "labels" / p.with_suffix(".txt").name
        truth, classes = load_yolo_labels(labels, frame.shape[:2], edge_tolerance_pixels=1.1)
        start = time.perf_counter()
        result = model.predict(frame, imgsz=640, conf=.4, device="cpu", verbose=False)[0]
        elapsed += time.perf_counter() - start
        boxes = result.boxes.cpu().numpy()
        for c, row in counts.items():
            actual = truth[classes == names.index(c)]
            selected = boxes.cls == list(model.names.values()).index(c)
            missed = match_boxes(actual, boxes.xyxy[selected], boxes.conf[selected])
            found = int(sum(~missed))
            row["found"] += found
            row["labeled"] += len(actual)
            row["predicted"] += int(selected.sum())
            row["exact"] += int(found == len(actual) == selected.sum())
    return dict(model=path.parents[1].name if path.name == "best.pt" else path.name, sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                fps=round(len(samples)/elapsed, 2), classes=counts)


if __name__ == "__main__":
    pilot = Path("datasets/idd_vehicle_pilot")
    samples = sorted((pilot / "test/images").glob("*.jpg"))
    assert len(samples) == 128
    names = yaml.safe_load((pilot / "data.yaml").read_text())["names"]
    candidate = Path("output/idd-extension/candidate/weights/best.pt")
    if not candidate.is_file():
        candidate = Path("runs/indian_vehicle_training/idd_pilot/weights/best.pt")
    models = [Path("assets/models/idd-road-vehicles-yolo26n.pt"), candidate]
    results = [benchmark(p, samples, names) for p in models]
    Path("reports/idd-road-vehicles/candidates.json").write_text(json.dumps(
        dict(frames=len(samples), confidence=.4, iou=.5, models=results), indent=2))

