import unittest
from unittest.mock import Mock

import numpy as np

from src.services.road_measurements import DriverBeltClassifier, Passage


class RoadMeasurementTests(unittest.TestCase):
    def test_crossing_times_interpolate_in_both_directions(self):
        for first, last, expected in [(0, 300, "down"), (300, 0, "up")]:
            passage = Passage()
            passage.observe(first, 120.0, (100, 200))
            passage.observe(last, 123.0, (100, 200))
            self.assertEqual(passage.direction, expected)
            self.assertAlmostEqual(3.6 * 20 / passage.seconds, 72.0)

    def test_single_line_and_stalled_clock_cannot_measure_speed(self):
        passage = Passage()
        for y, t in [(50, 0), (150, 1), (250, 1)]:
            passage.observe(y, t, (100, 200))
        self.assertIsNone(passage.seconds)

    def test_opposing_carriageways_and_lane_change_at_the_gates(self):
        for x1, x2, expected in [(50, 50, True), (150, 150, False), (0, 200, None)]:
            passage = Passage()
            passage.observe(0, 0, (100, 200), x1)
            passage.observe(300, 3, (100, 200), x2)
            self.assertIs(passage.wrong_way("left_up", 100), expected)
            self.assertIsNone(passage.wrong_way("either", 100))

    def test_driver_crop_requires_unique_visible_person_on_configured_side(self):
        classifier = DriverBeltClassifier.__new__(DriverBeltClassifier)
        classifier.network = Mock()
        classifier.network.forward.return_value = np.array([[0.98, 0.02]])
        frame = np.random.default_rng(0).integers(0, 256, (200, 250, 3), dtype=np.uint8)
        vehicle = (0, 0, 240, 190)
        people = [(15, 15, 95, 120)]
        self.assertEqual(classifier.assess(frame, vehicle, people, "left"), "possibly unbelted")
        for boxes, side in [(people, "right"), (people * 2, "left"), (people, "off")]:
            self.assertEqual(classifier.assess(frame, vehicle, boxes, side), "unknown")
        classifier.network.forward.assert_called_once()
