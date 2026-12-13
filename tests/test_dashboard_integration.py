import os
import re
from unittest.mock import patch

from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from src.main import dashboard_app


def test_operations_controls_are_wired():
    client = TestClient(dashboard_app)
    page = client.get("/").text
    assert 'src="/static/operations.js"' in page
    assert 'href="/static/operations.css"' in page
    script = client.get("/static/operations.js")
    assert script.status_code == 200
    controls = re.findall(r"\$\('([^']+)'\)", script.text)
    assert "objectMode" in controls
    for control in controls:
        assert page.count(f'id="{control}"') == 1


def test_streamlit_viewers_cannot_write():
    viewer, operator = "v" * 48, "o" * 48
    with patch.dict(os.environ, TRAFFIC_VIEWER_TOKEN=viewer, TRAFFIC_OPERATOR_TOKEN=operator):
        app = AppTest.from_string("""
from unittest.mock import Mock, patch
from dashboard import app
advanced_features = Mock()
advanced_features.list_appeals.return_value = []
advanced_features.list_offline_queue.return_value = []
advanced_features.evidence_accesses.return_value = []
advanced_features.model_quality_summary.return_value = dict(
    accuracy=None, average_confidence=0, reviewed_examples=0)
advanced_features.explain_violation.return_value = {}
with patch.object(app, "advanced_features", advanced_features), patch.object(app, "urlopen", side_effect=OSError):
    app.render_advanced_features()
""", default_timeout=15)
        for token, disabled in [(viewer, True), (operator, False)]:
            app.session_state["access_token"] = token
            app.run()
            assert not app.exception
            buttons = {button.label: button.disabled for button in app.button}
            for label in ("Submit appeal", "Queue demo challan", "Synchronize queued challans",
                          "Check for duplicate"):
                assert buttons[label] is disabled
