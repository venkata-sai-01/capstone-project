"""Measure the general detector in the camera pipeline after ten warmup frames."""

import argparse
import json
import os
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from src.services import pipeline
from src.services.operations import Operations


def measure(fast, folder, count):
    src = "uploads/videos/42479-431756043_medium.mp4"
    grabber = pipeline.DynamicTrafficGrabber(src)
    if not grabber.duration:
        raise RuntimeError("Demo file unavailable")
    with (
        patch.dict(os.environ, TRAFFIC_FAST=str(int(fast)), TRAFFIC_ALL_OBJECTS="1"),
        patch.object(pipeline, "Operations", return_value=Operations(folder)),
        patch.object(pipeline, "CSV_LOG_FILE", str(folder / "records.csv")),
    ):
        engine = pipeline.APPoliceRadarSafetyEngine(grabber, "assets/models/yolo26s.pt")
    get_packet = grabber.get_packet
    frames = 0
    started = None

    def packet(timeout):
        nonlocal frames, started
        item = get_packet(timeout)
        if item is not None:
            if frames == 10:
                started = time.perf_counter()
            if frames == count + 10:
                engine.running = False
                return None
            frames += 1
        return item

    grabber.get_packet = packet
    grabber.start()
    engine.running = True
    try:
        engine._inference_worker()
        seconds = time.perf_counter() - started
        return dict(
            fast=fast,
            frames=count,
            seconds=round(seconds, 2),
            fps=round(count / seconds, 2),
            device=engine.device,
            model=engine.model_path.name,
            confidence=engine.conf_threshold,
        )
    finally:
        grabber.stop()
        engine.stop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=600)
    args = parser.parse_args()
    if args.frames < 1:
        parser.error("Expected a positive frame count")
    with tempfile.TemporaryDirectory() as tmp:
        results = [measure(fast, Path(tmp), args.frames) for fast in (False, True)]
        Path("reports/general/stream-modes.json").write_text(
            json.dumps(results, indent=2)
        )
        print(results)
