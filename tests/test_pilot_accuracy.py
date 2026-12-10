"""End-to-end regression questions, kept out of the assistant training corpus."""
from unittest.mock import patch

import pytest

from src.services import pilot_assistant as pilot


@pytest.mark.parametrize(("question", "required", "source"), [
    ("For bikes, compare recall before and after tuning.", ["22.3%", "27.8%"], "metrics"),
    ("How many motorcycle false alarms did fine tuning produce?", ["64"], "metrics"),
    ("How many ground-truth cars were missed by the baseline?", ["173"], "metrics"),
    ("What precision did the tuned rickshaw detector achieve?", ["undefined"], "metrics"),
    ("How many actual two-wheelers were correctly detected after training?", ["86"], "metrics"),
    ("Give me the raw number of car predictions before training.", ["201"], "metrics"),
    ("What was car precision before and after training?", ["75.6%", "57.2%"], "metrics"),
    ("How many labeled autos were evaluated?", ["106"], "metrics"),
    ("What threshold did both checkpoints use?", ["0.25"], "metrics"),
    ("How big was the held-out pilot sample?", ["128"], "metrics"),
    ("Which object does the yellow annotation surround?", ["autorickshaw"], "frame"),
    ("Was the silver vehicle responsible for the miss?", ["did not establish"], "frame"),
    ("How many training and validation images did the pilot use?", ["256", "48"], "notes"),
    ("What recall did motorcycles achieve at night?", ["did not measure"], "notes"),
    ("What was the detector latency in milliseconds?", ["did not measure"], "notes"),
    ("How many helmets were missed?", ["did not measure"], "notes"),
])
def test_offline_accuracy(question, required, source):
    frame = pilot.pilot_results()["fine_tuned_miss"]["frame"]
    with patch.object(pilot, "urlopen", side_effect=OSError):
        result = pilot.answer(frame, question)
    for fragment in required:
        assert fragment in result["answer"].lower()
    assert any(item["url"] == "/pilot/source/" + source for item in result["sources"])
