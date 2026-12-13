"""Time a warm 600-frame loop with the same local demo video in both modes."""
import json
import os
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from src.services import pipeline
from src.services.operations import Operations


def measure(fast, folder):
    src = "uploads/videos/42479-431756043_medium.mp4"
    grabber = pipeline.DynamicTrafficGrabber(src)
    if not grabber.duration:
        raise RuntimeError("Demo file unavailable")
    with patch.dict(os.environ, TRAFFIC_FAST=str(int(fast)), TRAFFIC_ALL_OBJECTS="0"), patch.object(
        pipeline, "Operations", return_value=Operations(folder)
    ), patch.object(pipeline, "CSV_LOG_FILE", str(folder/"records.csv")):
        engine = pipeline.APPoliceRadarSafetyEngine(grabber, "assets/models/idd-road-vehicles-yolo26n.pt")
    get_packet = grabber.get_packet
    frames = 0
    started = None

    def packet(timeout):
        nonlocal frames, started
        item = get_packet(timeout)
        if item is not None:
            if frames == 10:
                started = time.perf_counter()
            if frames == 610:
                engine.running = False
                return None
            frames += 1
        return item

    grabber.get_packet = packet
    grabber.start()
    engine.running = True
    try:
        engine._inference_worker()
        seconds = time.perf_counter()-started
        return dict(fast=fast, seconds=round(seconds, 2), fps=round(600/seconds, 2), device=engine.device)
    finally:
        grabber.stop()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        results = [measure(fast, Path(tmp)) for fast in (False, True)]
        Path("reports/idd-road-vehicles/stream-modes.json").write_text(json.dumps(results, indent=2))
        print(results)

