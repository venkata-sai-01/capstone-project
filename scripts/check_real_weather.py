"""Evaluate on disjoint real rainy and clear-night BDD100K examples."""

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

import cv2
import numpy as np
import requests

from scripts.benchmark_general import CLASSES, metrics, match_boxes
from src.services.visibility import EnvironmentalAdaptivityEngine
from src.yolo_detector import YOLO26Detector

DATASET = "lance-format/BDD100K-enriched"
CACHE = Path("tmp/weather-samples")


def fetch(row):
    name = row["image_id"]
    if not name.replace("-", "").isalnum():
        raise ValueError("Invalid image ID")
    path = CACHE / (name + ".jpg")
    if not path.exists():
        url = row["image_bytes"]["src"]
        if not url.startswith("https://datasets-server.huggingface.co/cached-assets/"):
            raise ValueError("Unexpected image source")
        r = requests.get(url, timeout=25)
        r.raise_for_status()
        path.write_bytes(r.content)
    return {
        key: row[key]
        for key in (
            "image_id",
            "ann_categories",
            "ann_bboxes",
            "width",
            "height",
            "weather",
            "timeofday",
        )
    }


def samples(n):
    groups = {"rainy": [], "clear_night": []}
    for offset in range(1000, 4000, 100):
        r = requests.get(
            "https://datasets-server.huggingface.co/rows",
            params=dict(
                dataset=DATASET,
                config="default",
                split="train",
                offset=offset,
                length=100,
            ),
            timeout=25,
        )
        r.raise_for_status()
        for item in r.json()["rows"]:
            row = item["row"]
            if row["is_duplicate"]:
                continue
            if row["weather"] == "rainy":
                group = groups["rainy"]
            elif row["timeofday"] == "night" and row["weather"] == "clear":
                group = groups["clear_night"]
            else:
                continue
            if len(group) < n:
                group.append(row)
        if all(len(group) == n for group in groups.values()):
            break
    if any(len(group) != n for group in groups.values()):
        raise ValueError("Insufficient samples for the requested weather comparison")
    with ThreadPoolExecutor(6) as pool:
        return {k: list(pool.map(fetch, v)) for k, v in groups.items()}


def score(model, rows, baseline):
    enhancer = EnvironmentalAdaptivityEngine()
    model.full_frame_only = not baseline
    model.input_height = 640 if baseline else 1280
    counts = {name: np.zeros(3, dtype=int) for name in CLASSES}
    for row in rows:
        frame = cv2.imread(str(CACHE / (row["image_id"] + ".jpg")))
        frame = cv2.resize(frame, (1280, 720))
        frame = (
            enhancer.enhance_frame(frame, gamma=1.05)
            if baseline
            else enhancer.prepare(frame, model, False, True)
        )
        boxes, _, ids, scores, names = model.infer(frame, 0.4 if baseline else 0.25)
        truth = np.array(row["ann_bboxes"]).reshape(-1, 4)
        truth = truth * np.array([1280 / row["width"], 720 / row["height"]] * 2)
        labels = np.array(
            [
                {"motor": "motorcycle", "bike": "bicycle"}.get(c, c)
                for c in row["ann_categories"]
            ],
            dtype=str,
        )
        for c in CLASSES:
            actual = truth[labels == c]
            keep = ids == names.index(c)
            misses = match_boxes(actual, boxes[keep], scores[keep])
            counts[c] += (len(actual), keep.sum(), (~misses).sum())
    return metrics(*sum(counts.values()).tolist())


if __name__ == "__main__":
    CACHE.mkdir(parents=True, exist_ok=True)
    manifest = CACHE / "holdout.json"
    if not manifest.exists():
        manifest.write_text(json.dumps(samples(24)))
    groups = json.loads(manifest.read_text())
    model = YOLO26Detector("assets/models/yolo26s.pt")
    report = {}
    for name, rows in groups.items():
        report[name] = dict(
            ids=[row["image_id"] for row in rows],
            baseline=score(model, rows, True),
            detail=score(model, rows, False),
        )
        print(name, report[name]["baseline"], report[name]["detail"], flush=True)
        Path("reports/general/weather-holdout.json").write_text(
            json.dumps(report, indent=2)
        )
