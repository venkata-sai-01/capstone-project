import cv2
import numpy as np
import os
import tempfile
from pathlib import Path
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from src.main import (
    _video_source_mode,
    app,
    dashboard_app,
    vahan_db,
)


VIEWER_TOKEN = "v" * 48
OPERATOR_TOKEN = "o" * 48


class ProtectedApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.environment = patch.dict(
            os.environ,
            {
                "TRAFFIC_VIEWER_TOKEN": VIEWER_TOKEN,
                "TRAFFIC_OPERATOR_TOKEN": OPERATOR_TOKEN,
            },
            clear=False,
        )
        self.environment.start()
        self.client = TestClient(app)

    def tearDown(self) -> None:
        self.environment.stop()

    def test_protected_data_requires_a_token(self) -> None:
        response = self.client.get("/api/vahan_lookup", params={"query": "demo"})
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.headers["cache-control"], "no-store")

    def test_risk_uses_recorded_violations_and_latest_vehicle_count(self):
        headers = {"Authorization": f"Bearer {VIEWER_TOKEN}"}
        engine = SimpleNamespace(latest_vehicle_count=lambda: 4)
        with tempfile.TemporaryDirectory() as directory:
            log = Path(directory) / "violations.csv"
            def risk():
                return self.client.get("/api/risk_summary", headers=headers).json()
            with patch("src.main.CSV_LOG_FILE", log), patch("src.main.DATABASE_URL", ""), patch("src.main.pipeline_engine", engine):
                self.assertEqual(risk()["risk_level"], "Insufficient data")
                log.write_text("Statutory_Section\n")
                self.assertEqual(risk()["risk_score"], 6)
                with log.open("a") as file:
                    file.write("184 dangerous driving\n")
                self.assertEqual(risk()["risk_score"], 20)
                self.assertEqual(risk()["severe_violation_count"], 1)
                engine.latest_vehicle_count = lambda: None
                self.assertIsNone(risk()["risk_score"])
                self.assertEqual(risk()["violation_count"], 1)

    def test_quality_rejects_missing_or_unreviewed_labels(self):
        headers = {"Authorization": f"Bearer {OPERATOR_TOKEN}"}
        for body in ({}, {"actual": None, "predicted": None},
                     {"actual": " UNKNOWN ", "predicted": "car"}, {"actual": "car", "predicted": ""}):
            with self.subTest(body=body):
                response = self.client.post("/api/model_quality", headers=headers, json=body)
                self.assertEqual(response.status_code, 422)

    def test_removed_quantum_endpoints_are_not_registered(self) -> None:
        paths = app.openapi()["paths"]
        self.assertFalse(any(path.startswith("/api/quantum/") for path in paths))

    def test_dashboard_serves_page_and_external_assets(self) -> None:
        dashboard_client = TestClient(dashboard_app)
        page = dashboard_client.get("/")
        self.assertEqual(page.status_code, 200)
        self.assertIn('/static/dashboard.css', page.text)
        self.assertIn('/static/dashboard.js', page.text)
        self.assertEqual(dashboard_client.get("/static/dashboard.css").status_code, 200)
        self.assertEqual(dashboard_client.get("/static/dashboard.js").status_code, 200)

    def test_video_source_status_distinguishes_camera_simulator_and_upload(self) -> None:
        sources = (
            (SimpleNamespace(src=0, has_source=True), "camera"),
            (SimpleNamespace(src="synthetic_sim", has_source=False), "simulator"),
            (SimpleNamespace(src="C:\\videos\\sample.mp4", has_source=True), "uploaded_video"),
        )
        for grabber, expected in sources:
            with self.subTest(expected=expected), patch("src.main.pipeline_grabber", grabber):
                self.assertEqual(_video_source_mode(), expected)

    def test_auth_session_returns_the_authenticated_role(self) -> None:
        response = self.client.get(
            "/api/auth/session",
            headers={"Authorization": f"Bearer {OPERATOR_TOKEN}"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"authenticated": True, "role": "operator"})

    def test_auth_session_rejects_missing_tokens(self) -> None:
        response = self.client.get("/api/auth/session")
        self.assertEqual(response.status_code, 401)

    def test_local_demo_mode_allows_protected_http_and_websocket_actions(self) -> None:
        with patch("src.main.LOCAL_DEMO_NO_AUTH", True), patch.dict(
            os.environ,
            {"TRAFFIC_VIEWER_TOKEN": "", "TRAFFIC_OPERATOR_TOKEN": ""},
        ):
            response = self.client.get("/api/auth/session")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), {"authenticated": True, "role": "operator"})

            response = self.client.post("/api/switch_source", params={"source": "sim"})
            self.assertEqual(response.status_code, 200)

            with self.client.websocket_connect("/ws/telemetry") as websocket:
                self.assertEqual(
                    websocket.receive_json(),
                    {"type": "authenticated", "role": "operator"},
                )

    def test_auth_failures_include_cors_headers_for_dashboard_origins(self) -> None:
        for origin in ("http://127.0.0.1:8080", "http://localhost:8080"):
            with self.subTest(origin=origin):
                response = self.client.get(
                    "/api/auth/session",
                    headers={"Origin": origin, "Authorization": "Bearer invalid-token"},
                )
                self.assertEqual(response.status_code, 401)
                self.assertEqual(
                    response.headers.get("access-control-allow-origin"),
                    origin,
                )
                self.assertEqual(
                    response.json()["detail"],
                    "The bearer access token is invalid.",
                )

    def test_auth_preflight_allows_authorization_header(self) -> None:
        response = self.client.options(
            "/api/auth/session",
            headers={
                "Origin": "http://127.0.0.1:8080",
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "authorization",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.headers.get("access-control-allow-origin"),
            "http://127.0.0.1:8080",
        )
        self.assertIn("authorization", response.headers.get("access-control-allow-headers", "").lower())

    def test_missing_server_tokens_fail_closed_and_health_root_stays_public(self) -> None:
        with patch.dict(
            os.environ,
            {"TRAFFIC_VIEWER_TOKEN": "", "TRAFFIC_OPERATOR_TOKEN": ""},
        ):
            response = self.client.get(
                "/api/vahan_lookup",
                params={"query": "demo"},
                headers={"Authorization": f"Bearer {VIEWER_TOKEN}"},
            )
        self.assertEqual(response.status_code, 503)
        self.assertEqual(self.client.get("/").status_code, 200)

    def test_viewer_can_read_records_but_cannot_change_sources(self) -> None:
        with patch.object(vahan_db, "search_records", return_value=[]):
            response = self.client.get(
                "/api/vahan_lookup",
                params={"query": "demo"},
                headers={"Authorization": f"Bearer {VIEWER_TOKEN}"},
            )
        self.assertEqual(response.status_code, 200)

        response = self.client.post(
            "/api/switch_source",
            params={"source": "sim"},
            headers={"Authorization": f"Bearer {VIEWER_TOKEN}"},
        )
        self.assertEqual(response.status_code, 403)

    def test_operator_can_change_sources(self) -> None:
        response = self.client.post(
            "/api/switch_source",
            params={"source": "sim"},
            headers={"Authorization": f"Bearer {OPERATOR_TOKEN}"},
        )
        self.assertEqual(response.status_code, 200)

    def test_upload_rejects_unsupported_extensions_and_oversized_files(self) -> None:
        headers = {"Authorization": f"Bearer {OPERATOR_TOKEN}"}
        response = self.client.post(
            "/api/upload_video",
            headers=headers,
            files={"file": ("payload.exe", b"not a video", "application/octet-stream")},
        )
        self.assertEqual(response.status_code, 415)

        with tempfile.TemporaryDirectory() as upload_dir, patch(
            "src.main.VIDEO_UPLOAD_DIR", upload_dir
        ), patch("src.main.MAX_VIDEO_UPLOAD_BYTES", 3):
            response = self.client.post(
                "/api/upload_video",
                headers=headers,
                files={"file": ("clip.mp4", b"four", "video/mp4")},
            )
            self.assertEqual(response.status_code, 413)
            self.assertEqual(os.listdir(upload_dir), [])

    def test_upload_rejects_undecodable_content_and_cleans_temporary_file(self) -> None:
        headers = {"Authorization": f"Bearer {OPERATOR_TOKEN}"}
        with tempfile.TemporaryDirectory() as upload_dir, patch(
            "src.main.VIDEO_UPLOAD_DIR", upload_dir
        ):
            response = self.client.post(
                "/api/upload_video",
                headers=headers,
                files={"file": ("clip.mp4", b"not a video", "video/mp4")},
            )
            self.assertEqual(response.status_code, 415)
            self.assertEqual(os.listdir(upload_dir), [])

    def test_appeal_upload_rejects_mismatched_and_invalid_image_content(self) -> None:
        headers = {"Authorization": f"Bearer {OPERATOR_TOKEN}"}
        with tempfile.TemporaryDirectory() as upload_dir, patch(
            "src.main.CITIZEN_UPLOAD_DIR", upload_dir
        ):
            mismatch = self.client.post(
                "/api/appeals/upload_evidence",
                headers=headers,
                files={"file": ("evidence.jpg", b"not an image", "image/png")},
            )
            invalid_image = self.client.post(
                "/api/appeals/upload_evidence",
                headers=headers,
                files={"file": ("evidence.jpg", b"not an image", "image/jpeg")},
            )
            self.assertEqual(mismatch.status_code, 415)
            self.assertEqual(invalid_image.status_code, 415)
            self.assertEqual(os.listdir(upload_dir), [])

    def test_appeal_upload_uses_generated_filename_for_valid_image(self) -> None:
        encoded, image = cv2.imencode(
            ".jpg", np.zeros((8, 8, 3), dtype=np.uint8)
        )
        self.assertTrue(encoded)
        headers = {"Authorization": f"Bearer {OPERATOR_TOKEN}"}
        with tempfile.TemporaryDirectory() as upload_dir, patch(
            "src.main.CITIZEN_UPLOAD_DIR", upload_dir
        ):
            response = self.client.post(
                "/api/appeals/upload_evidence",
                headers=headers,
                files={
                    "file": (
                        "..\\evidence.jpg",
                        image.tobytes(),
                        "image/jpeg",
                    )
                },
            )

        self.assertEqual(response.status_code, 200)
        stored_path = response.json()["evidence_path"]
        self.assertEqual(os.path.dirname(stored_path), upload_dir)
        self.assertNotEqual(os.path.basename(stored_path), "evidence.jpg")


if __name__ == "__main__":
    unittest.main()
