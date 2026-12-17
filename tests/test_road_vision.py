import json
import os
import time
from types import SimpleNamespace
from unittest.mock import Mock, patch

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from src import main
from src.services.camera_wall import CameraWall, Packet, load_cameras
from src.services.road_vision import ALPHABET, Detection, read_plate, rider_alerts


def obj(name, *coords):
    return Detection(name, coords, 0.9)


BIKE = obj("motorcycle", 10, 100, 180, 200)
PEOPLE = [obj("person", x, 30, x + 40, 160) for x in (10, 70, 130)]


def test_triple_riding_and_passenger_helmet():
    heads = [obj("helmet", 15, 30, 40, 60), obj("no-helmet", 135, 30, 165, 60)]
    hits = rider_alerts([BIKE, *PEOPLE], heads, "off")
    assert [d.name for d in hits] == [
        "Possible triple riding (3)",
        "Possible missing helmet",
    ]
    assert hits[1].box == heads[1].box
    assert not rider_alerts([BIKE, *PEOPLE[:2]], heads, "off")


def test_ambiguous_bike_or_missing_head_does_not_infer_helmet_violation():
    assert not rider_alerts([BIKE, PEOPLE[0]], [], "off")
    other = obj("motorcycle", 5, 105, 185, 205)
    assert not rider_alerts(
        [BIKE, other, *PEOPLE], [obj("no-helmet", 15, 30, 40, 60)], "off"
    )


def test_phone_requires_associated_rider_or_configured_driver_side():
    phone = obj("cell phone", 40, 73, 47, 87)
    car = obj("car", 0, 0, 210, 200)
    assert not rider_alerts([phone, PEOPLE[0]], [], "off")
    for side in ("off", "right"):
        assert not rider_alerts([phone, PEOPLE[0], car], [], side)
    assert (
        rider_alerts([phone, PEOPLE[0], car], [], "left")[0].name == "Phone near driver"
    )
    assert (
        rider_alerts([phone, PEOPLE[0], BIKE], [], "off")[0].name == "Phone near rider"
    )


@pytest.mark.parametrize(
    ("text", "score", "expected"),
    [
        ("AP03BK4921", 0.95, "AP03BK4921"),
        ("AP03BK4921", 0.35, "Unconfirmed plate"),
        ("XYZ", 0.99, "Unconfirmed plate"),
        ("", 0.99, "Unconfirmed plate"),
    ],
)
def test_plate_validation(text, score, expected):
    model = Mock()
    slots = np.zeros((1, 10, len(ALPHABET)))
    for i, char in enumerate(text.ljust(10, "_")):
        slots[0, i, ALPHABET.index(char)] = score
    model.get_inputs.return_value = [SimpleNamespace(name="image")]
    model.run.return_value = [slots]
    assert read_plate(model, np.zeros((30, 120, 3), np.uint8))[0] == expected


def test_operator_camera_endpoint(monkeypatch):
    monkeypatch.setenv("TRAFFIC_VIEWER_TOKEN", "v" * 48)
    monkeypatch.setenv("TRAFFIC_OPERATOR_TOKEN", "o" * 48)
    client = TestClient(main.app)
    with patch.object(main, "pipeline_engine") as engine:
        engine.camera_wall.snapshot.return_value = {"cameras": []}
        for prefix, code in [("", 401), ("v", 403), ("o", 200)]:
            response = client.post(
                "/api/operations/cameras",
                headers={"Authorization": "Bearer " + prefix * 48},
            )
            assert response.status_code == code
            assert response.headers["cache-control"] == "no-store"
        engine.camera_wall.snapshot.assert_called_once()
    ui = TestClient(main.dashboard_app)
    assert 'id="cameraWall"' in ui.get("/").text
    assert "/api/operations/cameras" in ui.get("/static/cameras.js").text


def test_camera_configuration(monkeypatch):
    monkeypatch.setenv("ROAD_CAMERAS", '[{"name":"North","source":1}]')
    assert load_cameras()[0].source == 1
    for src in ("http://private:secret@invalid", -1, True):
        monkeypatch.setenv(
            "ROAD_CAMERAS", json.dumps([{"name": "West", "source": src}])
        )
        with pytest.raises(ValueError) as exc:
            load_cameras()
        assert "secret" not in str(exc.value)


def test_camera_refreshes_sample_after_model_load(monkeypatch):
    monkeypatch.setenv("ROAD_CAMERAS", "[]")
    frame = np.zeros((90, 160, 3), np.uint8)
    engine = SimpleNamespace(
        grabber=SimpleNamespace(has_source=True, source_version=1),
        review_packet=Packet(frame, time.monotonic(), 1, "off"),
    )
    wall = CameraWall(engine)
    fresh = frame.copy()
    model = Mock()

    def load():
        engine.grabber.source_version = 2
        engine.review_packet = Packet(fresh, time.monotonic(), 2, "left")
        return model

    model.scan.return_value = []
    wall.until = time.monotonic() + 5
    with patch("src.services.camera_wall.RoadVision", side_effect=load), patch.object(
        wall.stop, "wait", side_effect=[False, True]
    ):
        wall._analyze()
    assert model.scan.call_args.args[0] is fresh
    assert model.scan.call_args.args[1] == "left"
    assert wall.results["Primary"][0] == 2


def test_primary_switch_hides_previous_plate(monkeypatch):
    monkeypatch.setenv("ROAD_CAMERAS", "[]")
    frame = np.zeros((90, 160, 3), np.uint8)
    engine = SimpleNamespace(
        grabber=SimpleNamespace(has_source=True, source_version=1),
        review_packet=Packet(frame, time.monotonic(), 1, "off"),
    )
    wall = CameraWall(engine)
    with patch("src.services.camera_wall.RoadVision") as model:
        model.return_value.scan.return_value = [obj("AP03BK4921", 5, 5, 60, 25)]
        try:
            for _ in range(50):
                row = wall.snapshot()["cameras"][0]
                if row.get("jpeg"):
                    break
                time.sleep(0.05)
            assert row["findings"][0]["label"] == "AP03BK4921"
            engine.grabber.source_version = 2
            assert "jpeg" not in wall.snapshot()["cameras"][0]
            engine.grabber.has_source = False
            assert "Simulation" in wall.snapshot()["cameras"][0]["status"]
        finally:
            wall.close()
        assert all(not t.is_alive() for t in wall.threads)


@pytest.mark.skipif(
    os.getenv("TEST_ROAD_MODELS") != "1", reason="Optional model smoke test"
)
def test_two_real_model_feeds(monkeypatch, tmp_path):
    configs = []
    for plate in ["AP03BK4921", "KA01AB1234"]:
        path = str(tmp_path / (plate + ".avi"))
        out = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"MJPG"), 5, (880, 480))
        assert out.isOpened()
        frame = np.full((480, 880, 3), 40, np.uint8)
        frame[190:290, 180:700] = 250
        cv2.putText(frame, plate, (190, 269), 0, 2.45, (0, 0, 0), 5, cv2.LINE_AA)
        for _ in range(160):
            out.write(frame)
        out.release()
        configs.append({"name": plate, "source": path})
    monkeypatch.setenv("ROAD_CAMERAS", json.dumps(configs))
    # Keep cold model loading outside the timed two-feed playback check.
    from src.services.road_vision import RoadVision

    model = RoadVision()
    model.scan(np.zeros_like(frame))
    monkeypatch.setattr("src.services.camera_wall.RoadVision", lambda: model)
    wall = CameraWall(
        SimpleNamespace(review_packet=None, grabber=SimpleNamespace(has_source=False))
    )
    try:
        for _ in range(60):
            rows = wall.snapshot()["cameras"][1:]
            if len(rows) == 2 and all(row.get("findings") for row in rows):
                break
            time.sleep(1)
        assert len(rows) == 2
        assert all(row.get("findings") for row in rows), [row["status"] for row in rows]
        assert all(row["findings"][0]["label"] == row["name"] for row in rows)
    finally:
        wall.close()
    assert all(not t.is_alive() for t in wall.threads)

def test_wall_shows_scene_objects_separately_from_alerts(monkeypatch):
    from src.services import road_vision
    from src.services.camera_wall import preview

    model = road_vision.RoadVision.__new__(road_vision.RoadVision)
    model.scene = Mock()
    model.plate = Mock()
    result = Mock()
    result.names = {1: "bicycle", 4: "airplane", 56: "chair"}
    result.boxes.data.cpu.return_value.tolist.return_value = [
        [10, 10, 40, 40, 0.8, label] for label in result.names
    ]
    model.scene.predict.return_value = [result]
    monkeypatch.setattr(road_vision, "detect", lambda *args: [])
    frame = np.zeros((80, 80, 3), np.uint8)
    sample = preview(frame, model.scan(frame))
    assert "classes" not in model.scene.predict.call_args.kwargs
    assert [item["label"] for item in sample["objects"]] == list(result.names.values())
    assert not sample["findings"]


def test_supported_labels_preserve_transport_and_everyday_objects():
    from src.services.pipeline import APPoliceRadarSafetyEngine

    engine = APPoliceRadarSafetyEngine.__new__(APPoliceRadarSafetyEngine)
    engine.model = SimpleNamespace(
        names=["autorickshaw", "bus", "train", "boat", "airplane", "chair", "dog"],
        scene_model=None,
    )
    assert engine.supported_labels(False) == ["airplane", "boat", "bus", "train"]
    assert engine.supported_labels(True) == ["airplane", "boat", "bus", "chair", "dog", "train"]
