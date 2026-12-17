import os
import threading
import time
from types import SimpleNamespace

import numpy as np

from scripts.check_safety_models import helmet_prediction
from src.services.pipeline import APPoliceRadarSafetyEngine
from src.services.road_vision import Detection
from src.services.uploads import expire_videos
from src.services.visibility import EnvironmentalAdaptivityEngine, fit_frame


def test_cleanup_protects_active_camera_evidence_and_legacy_files(
    tmp_path, monkeypatch
):
    monkeypatch.delenv("TRAFFIC_VIDEO_RETENTION_DAYS", raising=False)
    paths = [tmp_path / ("traffic-" + str(i) * 32 + ".mp4") for i in range(4)]
    expired, primary, secondary, fresh = paths
    paths.extend(
        [
            tmp_path / ("a" * 32 + ".mp4"),
            tmp_path / "demo.mov",
            tmp_path / ("traffic-" + "b" * 32 + ".jpg"),
        ]
    )
    for path in paths:
        path.write_bytes(b"example")
        if path != fresh:
            old = time.time() - 8 * 86400
            os.utime(path, (old, old))
    grabber = SimpleNamespace(lock=threading.Lock(), src=str(primary))
    wall = SimpleNamespace(
        configs=[SimpleNamespace(source=str(secondary))], config_error=""
    )
    assert expire_videos(tmp_path, grabber, wall) == 1
    assert not expired.exists() and all(p.exists() for p in paths[1:])
    grabber.src = 0
    monkeypatch.setenv("TRAFFIC_VIDEO_RETENTION_DAYS", "0")
    assert expire_videos(tmp_path, grabber, wall) == 0
    monkeypatch.setenv("TRAFFIC_VIDEO_RETENTION_DAYS", "3")
    wall.config_error = "bad config"
    assert expire_videos(tmp_path, grabber, wall) == 0
    wall.config_error = ""
    assert expire_videos(tmp_path, grabber, wall) == 1
    assert not primary.exists() and secondary.exists()


def test_live_and_file_modes_follow_source_until_overridden():
    engine = APPoliceRadarSafetyEngine.__new__(APPoliceRadarSafetyEngine)
    engine._fast_override = None
    engine.grabber = SimpleNamespace(has_source=True, duration=None)
    assert engine.fast_mode
    engine.grabber.duration = (30, 30)
    assert not engine.fast_mode
    engine.fast_mode = True
    assert engine.fast_mode


def test_detail_darkness_and_fast_profiles_reset_size():
    prepare = EnvironmentalAdaptivityEngine().prepare
    model = SimpleNamespace()
    bright = np.full((100, 120, 3), 130, np.uint8)
    dark = np.full_like(bright, 20)
    prepare(bright, model, False, True)
    assert model.full_frame_only and model.input_height == 1280
    assert prepare(dark, model, False, True).mean() > 20
    assert not model.full_frame_only and model.input_height == 640
    assert prepare(dark, model, True, True) is dark
    assert model.full_frame_only and model.input_height == 640
    prepare(bright, model, False, False)
    assert not model.full_frame_only and model.input_height == 640


def test_camera_letterbox_matches_evaluation_coordinates():
    image, scale, offset = fit_frame(np.ones((480, 640, 3), np.uint8), 1280, 720)
    assert image.shape == (720, 1280, 3)
    assert scale == (1.5,) * 4 and offset == (160, 0, 160, 0)
    assert image[:, 160:1120].all() and not image[:, :160].any()


def test_helmet_check_abstains_on_missing_ambiguous_and_weak_predictions():
    box = (0, 0, 100, 200)
    head = Detection("no-helmet", (30, 10, 70, 40), 0.9)
    assert helmet_prediction(box, [head]) == "absent"
    assert helmet_prediction(box, []) == "unknown"
    assert helmet_prediction(box, [head, head]) == "unknown"
    assert helmet_prediction(box, [Detection("helmet", head.box, 0.55)]) == "unknown"
