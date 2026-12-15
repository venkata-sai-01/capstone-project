"""Compare full-frame autorickshaw detection on the same local IDD pilot test images."""

import json
import os
from pathlib import Path

import cv2
from scripts.compare_idd_vehicles import match_boxes, load_yolo_labels
from src.yolo_detector import YOLO26Detector


def main():
    os.environ["TRAFFIC_RICKSHAW_FUSION"] = "1"
    root = Path("assets/models")
    model = YOLO26Detector(
        root / "idd-road-vehicles-yolo26n.pt", rickshaw_path=root / "autorickshaw.onnx"
    )
    specialist = model.rickshaw_net
    if specialist is None:
        raise RuntimeError("Missing specialist model")
    model.full_frame_only = True
    results = {}
    for mode, network in [("baseline", None), ("fusion", specialist)]:
        model.rickshaw_net = network
        matched = predicted = actual = 0
        paths = sorted(Path("datasets/idd_vehicle_pilot/test/images").glob("*.jpg"))
        for path in paths:
            frame = cv2.imread(str(path))
            truth, ids = load_yolo_labels(
                path.parent.parent / "labels" / (path.stem + ".txt"),
                frame.shape[:2],
                edge_tolerance_pixels=1.1,
            )
            truth = truth[ids == 1]
            boxes, _, classes, scores, names = model.infer(frame, 0.25)
            keep = classes == names.index("autorickshaw")
            actual += len(truth)
            predicted += int(keep.sum())
            matched += int((~match_boxes(truth, boxes[keep], scores[keep])).sum())
        results[mode] = dict(
            frames=len(paths),
            matched=matched,
            labeled=actual,
            predicted=predicted,
            recall=matched / actual,
            precision=matched / max(1, predicted),
        )
        print(mode, results[mode], flush=True)
    Path("reports/fusion.json").write_text(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
