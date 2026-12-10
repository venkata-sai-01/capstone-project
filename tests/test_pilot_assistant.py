import io
import json
from unittest.mock import patch

from fastapi.testclient import TestClient

from src.main import app, dashboard_app
from src.services import pilot_assistant as pilot


def test_answer_retrieves_motorcycle_numbers_and_links_to_report():
    frame = pilot.pilot_results()["fine_tuned_miss"]["frame"]
    def local_model(request, timeout):
        payload = json.loads(request.data)
        context = json.loads(payload["messages"][1]["content"])
        assert context["example_id"] == frame
        assert "22.3%" in context["evidence"]["motorcycle"]
        assert "27.8%" in context["evidence"]["motorcycle"]
        assert "car" not in context["evidence"]
        content = json.dumps({"answer": context["evidence"]["motorcycle"],
                              "sources": ["motorcycle"]})
        return io.BytesIO(json.dumps({"message": {"content": content}}).encode())

    with patch.object(pilot, "urlopen", local_model), patch("src.main.LOCAL_DEMO_NO_AUTH", True):
        response = TestClient(app).post("/api/pilot/ask", json={
            "example_id": frame, "question": "Summarize the motorcycle experiment."})
    assert response.status_code == 200
    result = response.json()
    assert result["mode"] == "Local model answer"
    assert TestClient(dashboard_app).get(result["sources"][0]["url"]).json() == pilot.pilot_results()


def test_frame_cause_is_bounded_and_sources_open():
    frame = pilot.pilot_results()["fine_tuned_miss"]["frame"]
    result = pilot.answer(frame, "Was the miss caused by the silver car blocking it?")
    assert "silver car" in result["answer"]
    assert "did not establish" in result["answer"]
    for source in result["sources"]:
        assert TestClient(dashboard_app).get(source["url"]).is_success


def test_offline_evidence_and_invalid_example():
    frame = pilot.pilot_results()["fine_tuned_miss"]["frame"]
    with patch.object(pilot, "urlopen", side_effect=OSError):
        result = pilot.answer(frame, "How many motorcycles did it find?")
    assert result["mode"] == "Verified pilot answer"
    assert "correct detections: pretrained 69, fine-tuned 86" in result["answer"]
    with patch("src.main.LOCAL_DEMO_NO_AUTH", True):
        assert TestClient(app).post("/api/pilot/ask", json={
            "example_id": "unknown", "question": "What did it miss?"}).status_code == 404


def test_model_cannot_attach_invented_numbers_to_a_real_citation():
    frame = pilot.pilot_results()["fine_tuned_miss"]["frame"]
    content = json.dumps({"answer": "Motorcycle recall reached 99%.", "sources": ["motorcycle"]})
    response = io.BytesIO(json.dumps({"message": {"content": content}}).encode())
    with patch.object(pilot, "urlopen", return_value=response):
        result = pilot.answer(frame, "Summarize the motorcycle experiment.")
    assert "99%" not in result["answer"]
    assert "27.8%" in result["answer"]
