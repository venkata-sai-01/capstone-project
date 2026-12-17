import asyncio
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock

import numpy as np
import pytest
from cryptography.fernet import Fernet, InvalidToken
from fastapi.testclient import TestClient

from src import config, main
from src.services import (
    accounts,
    advanced_features,
    integrations as it,
    pipeline,
    trends,
)
from src.services.operations import Operations
from src.services.camera_wall import CameraWall, Packet


@pytest.fixture
def local(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATABASE_URL", "")
    monkeypatch.setattr(config, "SQLITE_DATABASE_DIR", str(tmp_path))
    monkeypatch.setattr(accounts, "DB", tmp_path / "auth.sqlite")
    monkeypatch.setattr(main, "limits", main.OrderedDict())
    monkeypatch.setenv("TRAFFIC_OPERATOR_TOKEN", "a" * 48)
    monkeypatch.setenv("TRAFFIC_VIEWER_TOKEN", "b" * 48)
    monkeypatch.setattr(
        main, "advanced_features", advanced_features.AdvancedTrafficFeatures()
    )
    return TestClient(main.app, headers={"Authorization": "Bearer " + "a" * 48})


@pytest.mark.parametrize("role", accounts.ROLES)
def test_sessions(local, role):
    accounts.set_user("dev", role, "example_test_password")
    assert (
        local.post("/api/auth/login", json=dict(name="dev", password="bad")).status_code
        == 401
    )
    reply = local.post(
        "/api/auth/login", json=dict(name="dev", password="example_test_password")
    )
    assert reply.headers["cache-control"] == "no-store"
    token = reply.json()["token"]
    local.headers["authorization"] = "Bearer " + token
    assert local.get("/api/v1/auth/session").json()["role"] == role
    assert local.get("/api/admin/audit").status_code == (
        200 if role == "admin" else 403
    )
    assert local.post("/api/appeals", json={}).status_code == (
        403 if role == "viewer" else 422
    )
    with local.websocket_connect("/ws/telemetry") as ws:
        ws.send_json(dict(type="auth", token=token))
        assert ws.receive_json()["role"] == role
    assert local.post("/api/auth/logout").is_success
    assert local.get("/api/auth/session").status_code == 401


def test_rate_limit(local):
    for _ in range(10):
        assert local.post("/api/auth/login", json={}).status_code == 422
    assert local.post("/api/auth/login", json={}).status_code == 429


def test_queue_and_appeal(local):
    url = "/api/challans/offline_queue"
    local.post(url, json={"challan_no": "DEMO"}).raise_for_status()
    result = local.post(url + "/sync").json()
    assert result["external_confirmed"] is False
    assert local.get(url).json()["items"][0]["status"] == "LOCAL_ONLY"
    appeal = local.post(
        "/api/appeals", json=dict(plate="DEMO", challan_no="x", reason="check")
    ).json()
    path = "/api/appeals/" + appeal["appeal_id"] + "/review"
    assert local.post(path, json={"status": "wrong"}).status_code == 400
    assert local.post(path, json={"status": "approved"}).is_success
    assert local.get("/api/appeals").json()["appeals"][0]["status"] == "APPROVED"
    local.post(
        "/api/model_quality", json=dict(actual="yes", predicted="yes", lighting="day")
    ).raise_for_status()
    assert local.get("/api/model_quality").json()["accuracy"] == 100
    for route in (
        "performance",
        "weather_advisory",
        "carbon_audit",
        "privacy/evidence_access",
        "assistant",
        "green_corridor/status",
        "violation/explanation?violation_type=helmet",
        "detections",
    ):
        assert local.get("/api/" + route).status_code in (200, 503)


def test_duplicate_race(local):
    def submit(index):
        return main.advanced_features.is_duplicate("AP123", "Speed", str(index))

    with ThreadPoolExecutor(6) as pool:
        rows = list(pool.map(submit, range(12)))
    assert sum(not row["duplicate"] for row in rows) == 1
    assert len({row["original_challan"] for row in rows}) == 1


def test_cipher_retention_and_analytics(tmp_path, monkeypatch):
    monkeypatch.setenv("TRAFFIC_EVIDENCE_KEY", Fernet.generate_key().decode())
    ops = Operations(tmp_path)
    frame = np.zeros((160, 320, 3), np.uint8)
    ops.observe(frame, 0, 1, True, 0, None, 3)
    key = ops.propose(frame)
    assert ops.evidence(key)["photo"]
    blob = ops.seal(key, b"test")
    with pytest.raises(InvalidToken):
        ops.unseal(key, blob[:-3] + b"xxx")
    ops.decide(key, False, "incorrect", None)
    for i in range(6):
        ops.last_sample = 0
        ops.sample(3, frame, [dict(kind="vehicle", label="car")])
    summary = trends.summarize(ops.db)
    assert list(summary["forecast"].values()) == [3]
    assert summary["categories"] == [("car", 6)]
    with sqlite3.connect(ops.db) as db:
        db.execute("UPDATE cases SET decided='2000-01-01'")
    db.close()
    monkeypatch.setenv("TRAFFIC_RETENTION_DAYS", "30")
    ops.retention()
    with pytest.raises(KeyError):
        ops.evidence(key)


def test_ledger_and_registry(local):
    ledger = it.ChallanBlockchainLedger()
    payload = {"challan_no": "A1", "plate_number": "AP01"}
    ledger.mint_challan_block(payload)
    payload["plate_number"] = "changed"
    assert it.ChallanBlockchainLedger().verify_chain_integrity()[0]
    assert ledger.get_latest_blocks()[-1]["challan_data"]["plate_number"] == "AP01"
    registry = it.APVehicleRegistryEngine()
    try:
        row = registry.resolve_plate_to_profile("AP 16 AB 1234", "car")
        assert row == registry.resolve_plate_to_profile("AP 16 AB 1234", "car")
        assert registry.search_records("1234")
        auditor = it.FleetCarbonEmissionAuditor()
        auditor.compute_vehicle_emission(row, 40)
        assert auditor.get_corridor_emission_summary()
    finally:
        registry.conn.close()


def test_citizen_and_signals(local, monkeypatch):
    portal = it.CitizenSafetyPortalEngine()
    monkeypatch.setattr(main, "citizen_portal", portal)
    monkeypatch.setattr(main, "evpp_engine", it.EmergencyVehiclePreemptionEngine())
    try:
        for path in (
            "citizen/report_hazard",
            "citizen/sos_alert",
            "green_corridor/trigger",
        ):
            assert local.post("/api/" + path, json={}).is_success
        assert local.get("/api/green_corridor/status").json()["active"]
        assert local.post("/api/green_corridor/cancel").is_success
        assert local.get("/api/citizen/list_reports").is_success
        assert len(portal.get_recent_reports()) == 2
    finally:
        portal.conn.close()


def test_camera_confirmation(monkeypatch):
    monkeypatch.setenv("ROAD_CAMERAS", "[]")
    wall = CameraWall(None)
    for stamp, version, expected in [
        (1, 1, False),
        (2, 1, True),
        (3, 2, False),
        (10, 2, False),
    ]:
        result = {"findings": [dict(label="AP123", box=[1, 1, 12, 12])]}
        wall._confirm("A", Packet(None, stamp, version, "off"), result)
        assert result["findings"][0]["confirmed"] is expected


def test_simulator_to_video(local, tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "DATABASE_URL", "")
    monkeypatch.setattr(pipeline, "CSV_LOG_FILE", str(tmp_path / "events.csv"))
    monkeypatch.setattr(pipeline, "Operations", lambda: Operations(tmp_path))
    monkeypatch.setattr(pipeline, "blockchain_ledger", it.ChallanBlockchainLedger())
    monkeypatch.setenv("TRAFFIC_DEVICE", "cpu")
    model = Mock(
        loaded_path=Path("demo.onnx"),
        names=["car"],
        scene_model=None,
        device="cpu",
    )
    model.infer.return_value = ([], [], [], [], ["car"])
    monkeypatch.setattr(pipeline, "YOLO26Detector", lambda *a, **k: model)
    grabber = it.DynamicTrafficGrabber("synthetic_sim")
    engine = pipeline.APPoliceRadarSafetyEngine(grabber, "demo.onnx")
    track = pipeline.WebRTCVideoStreamTrack(engine)
    assert asyncio.run(track.recv()).width == 1280
    grabber.start()
    try:
        packet = grabber.get_packet(timeout=3)
        assert packet is not None
    finally:
        grabber.stop()

    def process(data):
        engine.running = True

        def read(timeout):
            engine.running = False
            return data

        grabber.get_packet = read
        engine._inference_worker()

    process(packet)
    assert engine.latest_vehicle_count() > 0
    engine.update_params(
        calibrated=True,
        direction="up",
        driver_side="left",
        divider_x=300,
        conf=0.4,
        line1_y=220,
        line2_y=510,
        distance_m=10,
        speed_limit=50,
    )
    model.tracker.tracks = {}
    model.infer.return_value = (
        np.array([[100, 100, 250, 270]]),
        np.array([5]),
        np.array([0]),
        np.array([0.8]),
        ["car"],
    )
    process((packet[0], 10, grabber.source_version, True))
    assert engine.latest_vehicle_count() == 1
    assert engine.telemetry["speed_calibrated"]
    assert asyncio.run(track.recv()).height == 720
    model.infer.return_value = (
        np.array([[100, 100, 250, 270]]), np.array([9]), np.array([0]), np.array([0.32]), ["car"]
    )
    engine.update_params(conf=.25)
    process((packet[0], 11, grabber.source_version, True))
    assert engine.latest_vehicle_count() == 1
    assert 9 not in engine.passages
    assert 9 not in engine.trajectories
    engine.stop()


def test_runtime_lifecycle(local, monkeypatch, tmp_path):
    import threading
    import time

    engine = Mock(
        lock=threading.Lock(), telemetry={"fps": 15}, model_path=Path("demo.pt")
    )
    engine.get_latest_frame_and_telemetry.return_value = None, engine.telemetry
    monkeypatch.setattr(main, "APPoliceRadarSafetyEngine", lambda **kw: engine)
    monkeypatch.setattr(main, "VIDEO_SRC", "synthetic_sim")
    monkeypatch.setattr(main, "ap_rto_gateway", it.APRTOIntegrationGateway())
    main.ap_rto_gateway.outbox = it.Outbox(tmp_path / "runtime.sqlite")
    monkeypatch.setattr(main, "acoustic_radar", it.AcousticAnalysisEngine())
    monkeypatch.setattr(main, "DATABASE_URL", "")
    with TestClient(main.app, headers=dict(local.headers)) as client:
        for route in ("health", "system/overview", "detections"):
            assert client.get("/api/" + route).is_success
        with client.websocket_connect("/ws/telemetry") as ws:
            ws.send_json(dict(type="auth", token="a" * 48))
            assert ws.receive_json()["role"] == "operator"
            assert ws.receive_json() == {"fps": 15}
        time.sleep(0.25)
    engine.start.assert_called_once()
    engine.stop.assert_called_once()
    assert main.pipeline_engine is None
    assert not main.peer_connections


def test_local_evidence_and_data(local, tmp_path, monkeypatch):
    import cv2

    monkeypatch.setattr(main, "EVIDENCE_DIR", str(tmp_path))
    assert cv2.imwrite(str(tmp_path / "case.jpg"), np.zeros((100, 100, 3), np.uint8))
    assert (
        local.get("/api/view_snapshot?file=case.jpg").headers["content-type"]
        == "image/jpeg"
    )
    assert local.get("/api/view_snapshot?file=absent.jpg").status_code == 404
    assert len(main.advanced_features.evidence_accesses()) == 1
    monkeypatch.setattr(main, "CSV_LOG_FILE", tmp_path / "test.csv")
    assert local.get("/api/export_violations").status_code == 404
    (tmp_path / "test.csv").write_text("example")
    assert local.get("/api/export_violations").text == "example"
    monkeypatch.setattr(main, "blockchain_ledger", it.ChallanBlockchainLedger())
    assert local.get("/api/blockchain/ledger").json()["verified"]
    assert local.post("/api/traffic_signal/adaptive_toggle").json()["status"] == "ok"
    assert local.post(
        "/api/violations/duplicate_check", json=dict(plate="A", violation_type="X")
    ).is_success
    assert local.get("/api/vahan_lookup?query=TEST").is_success
    assert local.get("/api/hsrp_check?plate=AP01AB1234").is_success
    ui = TestClient(main.dashboard_app)
    for source in ("metrics", "frame", "notes"):
        assert ui.get("/pilot/source/" + source).is_success
    assert ui.get("/pilot/source/unknown").status_code == 404
    assert (
        local.post(
            "/api/pilot/ask", json=dict(example_id="unknown", question="test")
        ).status_code
        == 404
    )


def test_motion_and_environment():
    points = {1: [(i * 50, i * 4) for i in range(15)], 2: [(11, 5)] * 15}
    boxes = {1: np.array([1, 1, 101, 101]), 2: np.array([2, 5, 102, 105])}
    speeds = {1: 90, 2: 0}
    engine = it.PredictiveAccidentPreventionEngine()
    alerts, score = engine.analyze_behavior_and_predict_risk(
        points, speeds, boxes, {1: 1, 2: 1}
    )
    assert {r["type"] for r in alerts} == {"critical_tailgating", "erratic_weaving"}
    assert 0 < score <= 100
    incidents = it.VelocityCollisionIncidentDetector()
    assert len(incidents.evaluate_trajectories(points, speeds, boxes)) == 2
    assert not incidents.evaluate_trajectories(points, speeds, boxes)
    signal = it.SmartAdaptiveTrafficLightEngine()
    for color in ["YELLOW", "RED", "GREEN"]:
        signal.last_switch -= 40
        assert signal.update_cycle(12, 1, 0)["phase"] == color
    weather = it.EnvironmentalWeatherAnalyzer()
    for level, expected in [(55, "Rain"), (250, "Nighttime")]:
        frame = np.zeros((100, 100, 3), np.uint8)
        frame[: 50 if level == 55 else 8] = level
        assert expected in weather.analyze_frame_visibility(frame)["weather_condition"]


def test_camera_disconnect_and_recovery(monkeypatch):
    import cv2

    failed = Mock()
    failed.isOpened.return_value = False
    working = Mock()
    working.isOpened.return_value = True
    working.read.return_value = (True, np.zeros((100, 200, 3), np.uint8))
    monkeypatch.setattr(cv2, "VideoCapture", Mock(side_effect=[failed, working]))
    grabber = it.DynamicTrafficGrabber(0)
    assert not grabber.has_source
    grabber.watchdog.last_heartbeat -= 10
    assert not grabber.watchdog.check_health()
    assert grabber.watchdog.get_backoff() == 1
    assert grabber.get_frame(0.01) is None
    grabber.retry_at = 0
    grabber.start()
    try:
        assert grabber.get_frame(3).shape == (720, 1280, 3)
        assert grabber.has_source and grabber.watchdog.check_health()
    finally:
        grabber.stop()
    working.release.assert_called_once()


def test_delivery_receipts(local, monkeypatch):
    from unittest.mock import AsyncMock, MagicMock

    gateway = it.APRTOIntegrationGateway(
        "https://example.invalid", "x" * 48, "configured", "PRODUCTION"
    )
    factory = MagicMock()
    monkeypatch.setattr(it.aiohttp, "ClientSession", factory)
    factory.return_value.__aenter__.return_value = MagicMock()
    post = factory.return_value.__aenter__.return_value.post
    response = post.return_value.__aenter__.return_value
    response.status = 201
    response.json = AsyncMock(return_value={"receipt_id": "R", "challan_no": "CH"})
    assert asyncio.run(gateway._send_to_rto({"challan_no": "CH"}))
    assert not asyncio.run(gateway._send_to_rto({"challan_no": "other"}))
    response.status = 503
    assert not asyncio.run(gateway._send_to_rto({"challan_no": "CH"}))
    assert gateway.dispatch_status == "external_dispatch_failed"
    assert post.call_args.kwargs["allow_redirects"] is False


def test_gateway_worker_and_telemetry(local, monkeypatch):
    ledger = it.ChallanBlockchainLedger()
    monkeypatch.setattr(it, "blockchain_ledger", ledger)
    gateway = it.APRTOIntegrationGateway()
    gateway.outbox = it.Outbox(Path(config.SQLITE_DATABASE_DIR) / "delivery.sqlite")
    gateway.submit_challan_async(
        dict(challan_no="C", plate_number="AP", fine_amount=0, timestamp="test")
    )
    assert ledger.verify_chain_integrity()[0]
    gateway.start()
    try:
        import time

        for _ in range(50):
            if gateway.total_dispatched:
                break
            time.sleep(0.02)
        assert gateway.total_dispatched == 1
    finally:
        gateway.stop()
    logger = it.TimeSeriesMetricsLogger()
    try:
        logger.log_point(2, "AP", 40)
        assert (
            logger.conn.cursor()
            .execute("SELECT speed_kmh FROM highway_telemetry")
            .fetchone()[0]
            == 40
        )
    finally:
        logger.conn.close()


def test_outbox_restart(tmp_path):
    path = tmp_path / "delivery.sqlite"
    box = it.Outbox(path)
    assert box.put("SANDBOX", {"challan_no": "C1"})
    assert not box.put("SANDBOX", {"challan_no": "C1"})
    assert it.Outbox(path).claim("PRODUCTION") is None
    body, attempt = it.Outbox(path).claim("SANDBOX")
    assert body["challan_no"] == "C1" and attempt == 1
    assert box.claim("SANDBOX") is None
    box.finish("SANDBOX", "C1", 1, "LOCAL_ONLY")
    assert box.counts("SANDBOX") == {"LOCAL_ONLY": 1}


def test_parking_and_summary(tmp_path, monkeypatch):
    monkeypatch.delenv("PILOT_OLLAMA_MODEL", raising=False)
    ops = Operations(tmp_path)
    assert trends.daily_brief(ops.db)["mode"] == "Recorded totals"
    items = [dict(kind="vehicle", bbox=[20, 10, 40, 50])]
    assert trends.parking(items, {"a": [0, 0, 60, 60], "b": [60, 0, 120, 60]}) == {
        "a": True,
        "b": False,
    }


def test_model_rollback(tmp_path, monkeypatch):
    from scripts import models
    import json

    first = tmp_path / "a.pt"
    first.write_bytes(b"first")
    next_model = tmp_path / "b.pt"
    next_model.write_bytes(b"second")
    monkeypatch.setattr(models, "MODEL_PATH", first)
    monkeypatch.setattr(models, "STATE", tmp_path / "state.json")
    models.select(next_model)
    assert json.loads(models.STATE.read_text())["active"] == models.version(next_model)
    models.select(None)
    assert json.loads(models.STATE.read_text())["active"] == models.version(first)


def test_expiry_and_failed_db_write(local, monkeypatch):
    accounts.set_user("tester", "operator", "only-a-fixture")
    token = local.post(
        "/api/auth/login", json=dict(name="tester", password="only-a-fixture")
    ).json()["token"]
    with accounts.connection() as db:
        db.execute("UPDATE sessions SET expires=0")
    assert accounts.identity(token) is None
    portal = it.CitizenSafetyPortalEngine()
    try:
        portal.conn.cursor().execute("DROP TABLE citizen_reports")
        with pytest.raises(sqlite3.Error):
            portal.create_report("HAZARD", "demo", "error")
        assert portal.reports == []
    finally:
        portal.conn.close()


def test_launch_and_shutdown(monkeypatch, tmp_path):
    import sys

    services = [(Mock(), Mock()), (Mock(), Mock())]
    monkeypatch.setattr(main, "PROJECT_ROOT", str(tmp_path))
    monkeypatch.setattr(main, "DASHBOARD_ORIGINS", [])
    for key in ["DASHBOARD_API_URL", "DASHBOARD_UI_URL", "DASHBOARD_API_INTERFACE_URL"]:
        monkeypatch.delenv(key, raising=False)
        monkeypatch.setattr(main, key, "")
    for key in ["VIDEO_SRC", "MODEL_PATH", "LOCAL_DEMO_NO_AUTH"]:
        monkeypatch.setattr(main, key, getattr(main, key))
    monkeypatch.setattr(main, "_start_auxiliary_server", Mock(side_effect=services))
    monkeypatch.setattr(main.uvicorn, "run", Mock())
    monkeypatch.setattr(sys, "argv", ["main", "--port", "8080"])
    with pytest.raises(SystemExit):
        main.run()
    monkeypatch.setattr(sys, "argv", ["main", "--source", "synthetic_sim"])
    main.run()
    assert main.VIDEO_SRC == "synthetic_sim"
    main.uvicorn.run.assert_called_once()
    for server, thread in services:
        assert server.should_exit
        thread.join.assert_called_once()


def test_road_scan_without_checkpoints():
    from src.services.road_vision import ALPHABET, RoadVision

    vision = RoadVision.__new__(RoadVision)
    vision.scene = Mock()
    pred = Mock(names={0: "person", 3: "motorcycle"})
    pred.boxes.data.cpu.return_value.tolist.return_value = [
        [10, 100, 180, 200, 0.94, 3],
        [10, 30, 50, 160, 0.98, 0],
    ]
    vision.scene.predict.return_value = [pred]
    vision.helmet = Mock()
    vision.helmet.get_inputs.return_value = [Mock(shape=[1, 3, 640, 640])]
    vision.helmet.run.return_value = [
        np.array([[[30, 45, 20, 25, 0.01, 0.92]]], dtype=np.float32).transpose(0, 2, 1)
    ]
    vision.plate = Mock()
    vision.plate.get_inputs.return_value = [Mock(shape=[1, 3, 640, 640])]
    vision.plate.run.return_value = [
        np.array([[[300, 300, 120, 35, 0.96]]], dtype=np.float32).transpose(0, 2, 1)
    ]
    vision.ocr = Mock()
    vision.ocr.get_inputs.return_value = [Mock()]
    slots = np.zeros((1, 10, len(ALPHABET)))
    for i, ch in enumerate("AP03BK4921"):
        slots[0, i, ALPHABET.index(ch)] = 0.97
    vision.ocr.run.return_value = [slots]
    results = vision.scan(np.zeros((640, 640, 3), np.uint8))
    assert {r.name for r in results if not r.scene_object} == {"Possible missing helmet", "AP03BK4921"}
    assert {r.name for r in results if r.scene_object} == {"motorcycle", "person"}


def test_file_capture_and_upload(local, monkeypatch, tmp_path):
    import cv2

    path = tmp_path / "clip.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, (128, 96))
    assert writer.isOpened()
    for _ in range(10):
        writer.write(np.full((96, 128, 3), 130, np.uint8))
    writer.release()
    grabber = it.DynamicTrafficGrabber("synthetic_sim")
    monkeypatch.setattr(main, "pipeline_grabber", grabber)
    monkeypatch.setattr(main, "VIDEO_UPLOAD_DIR", str(tmp_path))
    try:
        result = local.post(
            "/api/upload_video",
            files={"file": ("test.avi", path.read_bytes(), "video/x-msvideo")},
        )
        assert result.json()["video_source"] == "uploaded_video"
        grabber.start()
        packet = grabber.get_packet(3)
        assert packet[3] and packet[0].shape == (720, 1280, 3)
        assert grabber.duration[0] == pytest.approx(1)
    finally:
        grabber.stop()


def test_camera_worker_real_frame(monkeypatch):
    import cv2
    from types import SimpleNamespace

    monkeypatch.setenv("ROAD_CAMERAS", "[]")
    wall = CameraWall(None)
    cap = Mock()
    cap.get.return_value = 10

    def read():
        wall.stop.set()
        return True, np.zeros((20, 30, 3), np.uint8)

    cap.read.side_effect = read
    monkeypatch.setattr(cv2, "VideoCapture", Mock(return_value=cap))
    import time

    wall.until = time.monotonic() + 3
    wall._capture(
        SimpleNamespace(name="secondary", source="sample.avi", driver_side="off")
    )
    cap.read.assert_called_once()
    cap.release.assert_called_once()
    assert not wall.frames
