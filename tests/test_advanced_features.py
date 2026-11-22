import tempfile
import unittest
from unittest.mock import patch

from src.services.advanced_features import AdvancedTrafficFeatures


class AdvancedTrafficFeatureTests(unittest.TestCase):
    def test_violation_explanation_is_local_and_structured(self) -> None:
        features = AdvancedTrafficFeatures()
        result = features.explain_violation(
            "Riding without helmet",
            "AP16BX1234",
            0.91,
        )

        self.assertEqual(result["plate"], "AP16BX1234")
        self.assertIn("194D", result["section"])
        self.assertEqual(result["fine_inr"], 1000)
        self.assertEqual(result["evidence_quality"], "HIGH")

    def test_duplicate_check_window(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            with patch(
                "src.services.advanced_features._connect_database",
                side_effect=lambda _db: __import__(
                    "src.config", fromlist=["_connect_database"]
                )._connect_database(
                    temporary_directory + "\\citizen_safety.db"
                ),
            ):
                features = AdvancedTrafficFeatures()
                first = features.is_duplicate(
                    "AP16BX1234",
                    "no helmet",
                    "ECH-100",
                )
                second = features.is_duplicate(
                    "AP16BX1234",
                    "no helmet",
                    "ECH-101",
                )
                self.assertFalse(first["duplicate"])
                self.assertTrue(second["duplicate"])
                self.assertEqual(second["original_challan"], "ECH-100")

    def test_assistant_answers_without_external_ai(self) -> None:
        features = AdvancedTrafficFeatures()
        result = features.assistant_answer("How can I appeal a challan?")

        self.assertFalse(result["external_ai"])
        self.assertIn("appeal", result["answer"].lower())


if __name__ == "__main__":
    unittest.main()
