"""Frame-level observations only. No identity lookup or enforcement."""

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from .india_vehicle_codes import parse_indian_registration_plate

MODELS = Path(__file__).resolve().parents[2] / "assets/models"
ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ_"


@dataclass(frozen=True)
class Detection:
    name: str
    box: tuple[int, int, int, int]
    score: float
    scene_object: bool = False

    def contains(self, other, top=0, bottom=1, margin=0):
        x, y, r, b = self.box
        left, upper, right, lower = other.box
        cx, cy = (left + right) / 2, (upper + lower) / 2
        return x - margin * (r - x) <= cx <= r + margin * (r - x) and y + top * (
            b - y
        ) <= cy <= y + bottom * (b - y)


def rider_alerts(objects, heads, driver_side):
    bikes = [d for d in objects if d.name == "motorcycle"]
    cars = [d for d in objects if d.name in {"car", "truck", "bus"}]
    people = [d for d in objects if d.name == "person"]
    phones = [d for d in objects if d.name == "cell phone"]
    riders = {bike: [] for bike in bikes}
    for person in people:
        _left, top, _right, bottom = person.box
        matches = []
        for bike in bikes:
            x, y, r, b = bike.box
            if (
                bike.contains(person, -1.5, 0.6)
                and top < y
                and y + 0.15 * (b - y) <= bottom <= b + 0.12 * (b - y)
            ):
                matches.append(bike)
        if len(matches) == 1:
            riders[matches[0]].append(person)

    alerts = []
    occupants = []
    for bike, group in riders.items():
        if len(group) >= 3:
            alerts.append(
                Detection(
                    f"Possible triple riding ({len(group)})",
                    bike.box,
                    min(bike.score, *(d.score for d in group)),
                )
            )
        for person in group:
            occupants.append((person, "rider"))
            candidates = [h for h in heads if person.contains(h, -0.1, 0.4, 0.1)]
            if (
                len(candidates) == 1
                and candidates[0].score >= 0.6
                and candidates[0].name == "no-helmet"
                and sum(p.contains(candidates[0], -0.1, 0.4, 0.1) for p in people) == 1
            ):
                alerts.append(
                    Detection(
                        "Possible missing helmet",
                        candidates[0].box,
                        min(person.score, candidates[0].score),
                    )
                )
    if driver_side in {"left", "right"}:
        for car in cars:
            x, y, r, b = car.box
            drivers = [
                p
                for p in people
                if car.contains(p, 0, 0.65)
                and (p.box[0] + p.box[2] < x + r) == (driver_side == "left")
                and x <= p.box[0]
                and p.box[2] <= r
                and y <= p.box[1]
                and p.box[3] <= b
            ]
            if len(drivers) == 1:
                occupants.append((drivers[0], "driver"))
    for phone in phones:
        near = [role for p, role in occupants if p.contains(phone, 0, 0.72, 0.15)]
        if (
            len(near) == 1
            and sum(p.contains(phone, 0, 0.72, 0.15) for p in people) == 1
        ):
            alerts.append(Detection("Phone near " + near[0], phone.box, phone.score))
    return alerts


def session(path):
    import onnxruntime as ort

    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    import os
    if os.getenv("TRAFFIC_DEVICE", "auto") != "cpu" and "CUDAExecutionProvider" in ort.get_available_providers():
        try:
            return ort.InferenceSession(str(path), options, providers=["CUDAExecutionProvider", "CPUExecutionProvider"])
        except (RuntimeError, ValueError):
            pass
    return ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])


def detect(net, frame, labels, threshold):
    h, w = frame.shape[:2]
    ratio = 640 / max(w, h)
    width, height = max(1, round(w * ratio)), max(1, round(h * ratio))
    x, y = (640 - width) // 2, (640 - height) // 2
    canvas = np.full((640, 640, 3), 114, np.uint8)
    canvas[y : y + height, x : x + width] = cv2.resize(frame, (width, height))
    inp = net.get_inputs()[0]
    blob = cv2.dnn.blobFromImage(canvas, 1 / 255, swapRB=True)
    # The helmet export has a fixed batch of eight.
    if isinstance(inp.shape[0], int) and inp.shape[0] > 1:
        blob = np.repeat(blob, inp.shape[0], axis=0)
    rows = net.run(None, {inp.name: blob})[0][0].T
    scores = rows[:, 4:].max(axis=1)
    rows = rows[scores >= threshold]
    if not len(rows):
        return []
    scores = rows[:, 4:].max(axis=1)
    boxes = rows[:, :4].copy()
    boxes[:, :2] -= boxes[:, 2:] / 2
    boxes[:, :2] -= [x, y]
    boxes /= ratio
    result = []
    for i in np.ravel(
        cv2.dnn.NMSBoxes(boxes.tolist(), scores.tolist(), threshold, 0.45)
    ):
        left, top, width, height = boxes[i]
        box = (
            max(0, int(left)),
            max(0, int(top)),
            min(w, int(left + width)),
            min(h, int(top + height)),
        )
        if box[2] > box[0] and box[3] > box[1]:
            result.append(
                Detection(labels[rows[i, 4:].argmax()], box, float(scores[i]))
            )
    return result


def read_plate(net, crop):
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    if gray.mean() < 75 or gray.std() < 26:
        gray = cv2.createCLAHE(2.0, (4, 4)).apply(gray)
        crop = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    rgb = cv2.cvtColor(cv2.resize(crop, (128, 64)), cv2.COLOR_BGR2RGB)
    slots = net.run(None, {net.get_inputs()[0].name: rgb[None]})[0][0]
    text = "".join(ALPHABET[i] for i in slots.argmax(axis=1)).rstrip("_")
    score = float(slots[: len(text)].max(axis=1).mean()) if text else 0.0
    valid = parse_indian_registration_plate(text)
    return (text if valid and score >= 0.8 else "Unconfirmed plate"), score


class RoadVision:
    def __init__(self):
        from ultralytics import YOLO

        self.scene = YOLO(str(MODELS / "road-scene.pt"), task="detect")
        self.helmet = session(MODELS / "road-helmet.onnx")
        self.plate = session(MODELS / "road-plate.onnx")
        self.ocr = session(MODELS / "road-ocr.onnx")

    def scan(self, frame, driver_side="off"):
        pred = self.scene.predict(
            frame,
            imgsz=640,
            conf=0.3,
            device="cpu",
            verbose=False,
        )[0]
        objects = [
            Detection(pred.names[int(cls)], tuple(map(int, coords)), float(score), scene_object=True)
            for *coords, score, cls in pred.boxes.data.cpu().tolist()
        ]
        heads = []
        if any(d.name == "motorcycle" for d in objects) and any(
            d.name == "person" for d in objects
        ):
            heads = detect(self.helmet, frame, ["helmet", "no-helmet"], 0.55)
        findings = rider_alerts(objects, heads, driver_side)
        for plate in detect(self.plate, frame, ["plate"], 0.4)[:10]:
            x, y, r, b = plate.box
            if r - x < 36 or b - y < 10:
                continue
            text, score = read_plate(self.ocr, frame[y:b, x:r])
            findings.append(Detection(text, plate.box, min(score, plate.score)))
        return findings + objects
