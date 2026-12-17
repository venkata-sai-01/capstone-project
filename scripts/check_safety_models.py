"""Check the installed safety models against independently labeled regions."""

import argparse
import json
from pathlib import Path
import cv2

from scripts.evaluate_safety import evaluate
from src.services.road_vision import MODELS, Detection, detect, session
from src.services.road_measurements import DriverBeltClassifier


def helmet_prediction(box, heads):
    rider = Detection("person", box, 1)
    candidates = [h for h in heads if rider.contains(h, -0.1, 0.4, 0.1)]
    if len(candidates) != 1 or candidates[0].score < 0.6:
        return "unknown"
    return {"helmet": "worn", "no-helmet": "absent"}[candidates[0].name]


def helmets(manifest, folder):
    net = session(MODELS / "road-helmet.onnx")
    for i, row in enumerate(json.loads(manifest.read_text())):
        frame = cv2.imread(str(folder / row["image"]))
        if frame is None:
            raise ValueError("Missing helmet frame")
        heads = detect(net, frame, ["helmet", "no-helmet"], 0.55)
        yield dict(
            task="helmet",
            sample_id=str(i),
            actual=row["actual"],
            predicted=helmet_prediction(row["box"], heads),
        )


def belts(folder):
    model = DriverBeltClassifier(MODELS / "driver-seatbelt.onnx")
    if model.network is None:
        raise ValueError("Missing driver-seatbelt.onnx")
    files = sorted((folder / "images").glob("*.jpg"))
    if not files:
        raise ValueError("Missing belt test images")
    for path in files:
        frame = cv2.imread(str(path))
        height, width = frame.shape[:2]
        for i, line in enumerate(
            (folder / "labels" / (path.stem + ".txt")).read_text().splitlines()
        ):
            cls, x, y, w, h = line.split()
            x, y, w, h = map(float, (x, y, w, h))
            left, right = (
                max(0, round((x - w / 2) * width)),
                min(width, round((x + w / 2) * width)),
            )
            top, bottom = (
                max(0, round((y - h / 2) * height)),
                min(height, round((y + h / 2) * height)),
            )
            answer = model.classify_crop(frame[top:bottom, left:right])
            yield dict(
                task="seatbelt",
                sample_id=f"{path.stem}-{i}",
                actual={"0": "absent", "1": "worn"}[cls],
                predicted={
                    "possibly belted": "worn",
                    "possibly unbelted": "absent",
                    "unknown": "unknown",
                }[answer],
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--belts", type=Path, required=True)
    parser.add_argument(
        "--helmets", type=Path, default=Path("reports/general/helmet-review.json")
    )
    parser.add_argument(
        "--images", type=Path, default=Path("datasets/idd_vehicle_pilot/test/images")
    )
    args = parser.parse_args()
    rows = [*helmets(args.helmets, args.images), *belts(args.belts)]
    result = evaluate(rows)
    print(json.dumps(result, indent=2))
    Path("reports/general/safety.json").write_text(json.dumps(result, indent=2))
