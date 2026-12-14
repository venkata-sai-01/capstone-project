import os
import threading
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

import pytest
from fastapi.testclient import TestClient

from src import config, main
from src.auth import AuthenticationConfigurationError, authenticate_token, configured_tokens


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("TRAFFIC_OPERATOR_TOKEN", "o" * 48)
    monkeypatch.setenv("TRAFFIC_VIEWER_TOKEN", "v" * 48)
    return TestClient(main.app, headers={"Authorization": "Bearer " + "o" * 48})


def test_example_environment(tmp_path, monkeypatch):
    example = Path(config.PROJECT_ROOT, ".env.example")
    local = tmp_path / ".env"
    local.write_bytes(example.read_bytes())
    monkeypatch.setattr(config, "PROJECT_ROOT", str(tmp_path))
    with patch.dict(os.environ, {"TRAFFIC_OPERATOR_TOKEN": "existing"}, clear=True):
        config._load_local_environment()
        assert os.environ["TRAFFIC_OPERATOR_TOKEN"] == "existing"
        assert "RTO_API_TOKEN" not in os.environ
        assert os.environ["SQLITE_DATABASE_DIR"] == "data"
        local.write_text("bad entry")
        with pytest.raises(ValueError, match="line 1"):
            config._load_local_environment()


def test_non_ascii_tokens(client, monkeypatch):
    assert authenticate_token("\u2603") is None
    monkeypatch.setenv("TRAFFIC_OPERATOR_TOKEN", "\u2603" * 48)
    with pytest.raises(AuthenticationConfigurationError):
        configured_tokens()


@pytest.mark.parametrize(("path", "body"), [
    ("/api/appeals", {"plate": "AB", "reason": " ", "challan_no": "1"}),
    ("/api/appeals/123/review", []),
    ("/api/challans/offline_queue", []),
    ("/api/violations/duplicate_check", {"plate": "X", "violation_type": "Y", "window_minutes": "bad"}),
    ("/api/citizen/report_hazard", {"plate_number": [1]}),
    ("/api/citizen/sos_alert", {"location": {}}),
    ("/api/green_corridor/trigger", []),
    ("/offer", {"type": "answer"}),
    ("/api/switch_source?source=typo", {}),
])
def test_invalid_requests(client, path, body):
    assert client.post(path, json=body).status_code == 422


def test_invalid_settings_leave_websocket_usable(client):
    with patch.object(main, "pipeline_engine") as engine, client.websocket_connect("/ws/telemetry") as ws:
        ws.send_json({"type": "auth", "token": "o" * 48})
        assert ws.receive_json()["role"] == "operator"
        ws.send_json({"speed_limit": 40, "conf": "nan"})
        assert "error" in ws.receive_json()
        engine.update_params.assert_not_called()
        ws.send_json({"speed_limit": 45})
        ws.send_json([])
        assert "error" in ws.receive_json()
        engine.update_params.assert_called_once_with(speed_limit=45)


def test_failed_offer_cleanup(client):
    offer = {"type": "offer", "sdp": "invalid"}
    with patch.object(main, "RTCPeerConnection") as factory:
        with patch.object(main, "master_track", None):
            assert client.post("/offer", json=offer).status_code == 503
            factory.assert_not_called()
        peer = factory.return_value
        peer.setRemoteDescription = AsyncMock(side_effect=ValueError)
        peer.close = AsyncMock()
        with patch.object(main, "master_track"), patch.object(main, "relay"):
            assert client.post("/offer", json=offer).status_code == 400
        peer.close.assert_awaited_once()
        assert peer not in main.peer_connections


def test_camera_fallback_reports_simulator(client):
    with patch("cv2.VideoCapture") as capture:
        capture.return_value.isOpened.return_value = False
        grabber = main.DynamicTrafficGrabber("synthetic_sim")
        with patch.object(main, "pipeline_grabber", grabber):
            response = client.post("/api/switch_source?source=0")
        capture.assert_called_once_with(0)
        assert response.json()["video_source"] == "simulator"


def test_simulator_and_partial_line_update():
    with patch("cv2.VideoCapture") as capture:
        grabber = main.DynamicTrafficGrabber("synthetic_sim")
        capture.assert_not_called()
        assert not grabber.has_source
    engine = main.APPoliceRadarSafetyEngine.__new__(main.APPoliceRadarSafetyEngine)
    engine.lock = threading.Lock()
    engine.line2_y = 520
    engine.update_params(line1_y=620)
    assert engine.line2_y == 650


def test_failed_citizen_write_does_not_publish_report():
    portal = main.CitizenSafetyPortalEngine.__new__(main.CitizenSafetyPortalEngine)
    portal.lock = threading.Lock()
    portal.reports = []
    portal.conn = Mock()
    portal.conn.commit.side_effect = RuntimeError
    with pytest.raises(RuntimeError):
        portal.create_report("HAZARD", "demo", "test")
    assert not portal.reports
