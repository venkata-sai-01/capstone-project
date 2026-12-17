from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np


@dataclass
class Passage:
    previous: tuple[float, float] | None = None
    crossings: dict[int, float] = field(default_factory=dict)
    direction: str | None = None
    seconds: float | None = None
    previous_x: float = 0
    crossing_x: dict[int, float] = field(default_factory=dict)

    def observe(self, ground_y: float, timestamp: float, lines: tuple[int, int], ground_x: float = 0):
        if self.seconds is not None or not np.isfinite(timestamp):
            return
        previous = self.previous
        previous_x = self.previous_x
        self.previous_x = ground_x
        self.previous = ground_y, timestamp
        if previous is None:
            return
        y, start = previous
        if timestamp <= start or ground_y == y:
            return
        for line in lines:
            fraction = (line - y) / (ground_y - y)
            if 0 < fraction <= 1:
                self.crossings[line] = start + fraction * (timestamp - start)
                self.crossing_x[line] = previous_x + fraction * (ground_x - previous_x)
        if len(self.crossings) == 2:
            delta = self.crossings[lines[1]] - self.crossings[lines[0]]
            if abs(delta) > 0.06:
                self.seconds = abs(delta)
                self.direction = "down" if delta > 0 else "up"

    def wrong_way(self, permitted: str, divider_x: float):
        if self.direction is None or permitted == "either":
            return None
        if permitted in {"left_up", "left_down"}:
            left = [position < divider_x for position in self.crossing_x.values()]
            if len(set(left)) != 1:
                return None
            up = left[0] == (permitted == "left_up")
            permitted = "up" if up else "down"
        return self.direction != permitted


class DriverBeltClassifier:
    def __init__(self, path: Path):
        self.network = cv2.dnn.readNetFromONNX(str(path)) if path.is_file() else None

    def assess(self, frame, vehicle, people, driver_side):
        if self.network is None or driver_side not in {"left", "right"}:
            return "unknown"
        x1, y1, x2, y2 = vehicle
        width, height = x2 - x1, y2 - y1
        candidates = []
        for left, top, right, bottom in people:
            cx = (left + right) / 2
            if not (x1 <= left < right <= x2 and y1 <= top < bottom <= y2):
                continue
            if (cx < x1 + width / 2) != (driver_side == "left"):
                continue
            if top > y1 + height * 0.55 or right - left < 40 or bottom - top < 64:
                continue
            candidates.append((left, top, right, bottom))
        if len(candidates) != 1:
            return "unknown"
        left, top, right, bottom = candidates[0]
        return self.classify_crop(frame[top:bottom, left:right])

    def classify_crop(self, crop):
        """Classify a reviewed driver region independently of localization."""
        if self.network is None or crop.size == 0 or cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY).std() < 15:
            return "unknown"
        self.network.setInput(cv2.dnn.blobFromImage(crop, 1 / 255, (224, 224), swapRB=True))
        scores = self.network.forward().reshape(-1)
        if len(scores) != 2 or not np.all(np.isfinite(scores)):
            return "unknown"
        if scores.min() < 0 or scores.max() > 1:
            weights = np.exp(scores - scores.max())
            scores = weights / weights.sum()
        if scores.max() < 0.9 or abs(scores[0] - scores[1]) < .6:
            return "unknown"
        return ("possibly unbelted", "possibly belted")[int(scores.argmax())]
