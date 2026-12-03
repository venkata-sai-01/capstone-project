import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from src.main import app
from src.services.india_vehicle_codes import (
    parse_indian_registration_plate,
    validate_driver_name,
)


OPERATOR_TOKEN = "o" * 48


class IndianRegistrationValidationTests(unittest.TestCase):
    def test_parses_current_and_legacy_registration_prefixes(self) -> None:
        current = parse_indian_registration_plate("TG 09-BK 1234")
        legacy = parse_indian_registration_plate("TS09BK1234")

        self.assertIsNotNone(current)
        self.assertEqual(current["state_name"], "Telangana")
        self.assertEqual(current["rto_area"], "Khairtabad (Hyderabad)")
        self.assertEqual(legacy["state_name"], "Telangana")
        self.assertEqual(legacy["plate"], "TS09BK1234")

    def test_rejects_partial_or_unrecognized_registration_marks(self) -> None:
        for plate in (
            "AP 39 MN 123",
            "ZZ 01 AB 1234",
            "AP 39 MN 1234 extra",
            "AP--39 MN 1234",
            "AP\n39 MN 1234",
        ):
            with self.subTest(plate=plate):
                self.assertIsNone(parse_indian_registration_plate(plate))

    def test_unknown_local_rto_mapping_does_not_invalidate_plate_syntax(self) -> None:
        parsed = parse_indian_registration_plate("OD99AB1234")

        self.assertIsNotNone(parsed)
        self.assertFalse(parsed["rto_code_known"])
        self.assertIsNone(parsed["rto_area"])


class DriverNameValidationTests(unittest.TestCase):
    def test_accepts_unicode_names_and_common_name_punctuation(self) -> None:
        result = validate_driver_name("  O’Neil  José García ")

        self.assertTrue(result["valid"])
        self.assertEqual(result["normalized_name"], "O’Neil José García")

    def test_rejects_empty_digits_control_characters_and_long_names(self) -> None:
        for name in ("", "Driver 42", "Name\nInjected", "A" * 101):
            with self.subTest(name=name):
                self.assertFalse(validate_driver_name(name)["valid"])


class VehicleValidationApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.environment = patch.dict(
            os.environ,
            {
                "TRAFFIC_VIEWER_TOKEN": "v" * 48,
                "TRAFFIC_OPERATOR_TOKEN": OPERATOR_TOKEN,
            },
            clear=False,
        )
        self.environment.start()
        self.client = TestClient(app)
        self.headers = {"Authorization": f"Bearer {OPERATOR_TOKEN}"}

    def tearDown(self) -> None:
        self.environment.stop()

    def test_returns_plate_and_name_format_results_without_identity_claim(self) -> None:
        response = self.client.post(
            "/api/vehicle/validate",
            headers=self.headers,
            json={"plate": "TG 09 BK 1234", "driver_name": "A. P. Kumar"},
        )

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["registration"]["is_hsrp_compliant"])
        self.assertTrue(body["driver_name"]["valid"])
        self.assertFalse(body["identity_verified"])

    def test_rejects_missing_or_non_text_fields(self) -> None:
        for payload in (
            {"plate": "TG09BK1234"},
            {"plate": 1234, "driver_name": "Driver Name"},
        ):
            with self.subTest(payload=payload):
                response = self.client.post(
                    "/api/vehicle/validate",
                    headers=self.headers,
                    json=payload,
                )
                self.assertEqual(response.status_code, 400)

    def test_validation_endpoint_requires_authentication(self) -> None:
        response = self.client.post(
            "/api/vehicle/validate",
            json={"plate": "TG09BK1234", "driver_name": "Driver Name"},
        )

        self.assertEqual(response.status_code, 401)


if __name__ == "__main__":
    unittest.main()
