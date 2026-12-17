"""Sample configured feeds with one shared inference worker and bounded memory."""

import base64
import logging
import os
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import cv2
from pydantic import BaseModel, Field, TypeAdapter

from .road_vision import RoadVision

LOG = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[2]


class Camera(BaseModel):
    model_config = {"extra": "forbid", "strict": True, "str_strip_whitespace": True}
    name: str = Field(min_length=1, max_length=60)
    source: str | int
    driver_side: Literal["left", "right", "off"] = "off"


def load_cameras():
    try:
        configs = TypeAdapter(list[Camera]).validate_json(
            os.getenv("ROAD_CAMERAS", "[]")
        )
        names = {"Primary"}
        sources = set()
        for config in configs:
            src = config.source
            if isinstance(src, int):
                valid = 0 <= src <= 99
            else:
                valid = (
                    src.startswith(("rtsp://", "rtsps://")) or (ROOT / src).is_file()
                )
            if not valid or config.name in names or src in sources:
                raise ValueError
            names.add(config.name)
            sources.add(src)
        if len(configs) > 7:
            raise ValueError
        return configs
    except (ValueError, OSError):
        raise ValueError(
            "Check ROAD_CAMERAS names, sources and driver_side values."
        ) from None


def preview(frame, findings):
    image = frame.copy()
    items = []
    objects = []
    for d in sorted(findings, key=lambda d: not d.scene_object):
        color = (180, 230, 60) if d.scene_object else (0, 190, 255)
        x, y, r, b = d.box
        cv2.rectangle(image, (x, y), (r, b), color, 2)
        cv2.putText(
            image,
            d.name,
            (x, max(20, y - 5)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            color,
            2,
            cv2.LINE_AA,
        )
        target = objects if d.scene_object else items
        target.append({"label": d.name, "score": round(d.score, 3), "box": d.box})
    if image.shape[1] > 800:
        image = cv2.resize(
            image, (800, max(1, round(800 * image.shape[0] / image.shape[1])))
        )
    ok, data = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 78])
    if not ok:
        raise ValueError("JPEG encoding failed")
    return {"jpeg": base64.b64encode(data).decode("ascii"), "findings": items, "objects": objects}


@dataclass
class Packet:
    frame: object
    taken: float
    version: int
    side: str


class CameraWall:
    def __init__(self, engine):
        self.engine = engine
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.threads = []
        self.frames = {}
        self.results = {}
        self.history = {}
        self.until = 0
        self.error = ""
        self.config_error = ""
        try:
            self.configs = load_cameras()
        except ValueError as exc:
            self.configs = []
            self.config_error = str(exc)

    def snapshot(self):
        with self.lock:
            if not self.threads and not self.stop.is_set():
                for c in self.configs:
                    self.threads.append(
                        threading.Thread(target=self._capture, args=(c,), daemon=True)
                    )
                self.threads.append(threading.Thread(target=self._analyze, daemon=True))
                for thread in self.threads:
                    thread.start()
            self.until = time.monotonic() + 12
            rows = []
            for name in ["Primary", *(c.name for c in self.configs)]:
                row = {"name": name, "status": "Waiting for frames"}
                packet = self._latest(name)
                if name == "Primary" and not self.engine.grabber.has_source:
                    row["status"] = (
                        "Simulation excluded. Upload a video or use a camera."
                    )
                elif packet and time.monotonic() - packet.taken < 15:
                    row["status"] = "Analyzing"
                    result = self.results.get(name)
                    if result and result[0] == packet.version:
                        age = time.monotonic() - result[1]
                        if age <= 30:
                            row.update(result[2], age=round(age, 1))
                        else:
                            row["status"] = "Stale sample"
                elif name != "Primary":
                    row["status"] = "Connecting or offline"
                rows.append(row)
            return {"cameras": rows, "message": self.error or self.config_error}

    def _latest(self, name):
        if name != "Primary":
            return self.frames.get(name)
        packet = self.engine.review_packet
        if (
            packet
            and self.engine.grabber.has_source
            and packet.version == self.engine.grabber.source_version
        ):
            return packet
        return None

    def _capture(self, config):
        src = config.source
        network = isinstance(src, str) and src.startswith(("rtsp://", "rtsps://"))
        file = isinstance(src, str) and not network
        version = 0
        while not self.stop.is_set():
            if time.monotonic() > self.until:
                self.stop.wait(0.5)
                continue
            cap = None
            try:
                if network:
                    cap = cv2.VideoCapture(
                        src,
                        cv2.CAP_FFMPEG,
                        [
                            cv2.CAP_PROP_OPEN_TIMEOUT_MSEC,
                            4000,
                            cv2.CAP_PROP_READ_TIMEOUT_MSEC,
                            4000,
                        ],
                    )
                else:
                    cap = cv2.VideoCapture(str(ROOT / src) if file else src)
                version += 1
                fps = cap.get(cv2.CAP_PROP_FPS) if file else 0
                while (
                    cap.isOpened()
                    and not self.stop.is_set()
                    and time.monotonic() < self.until
                ):
                    start = time.monotonic()
                    ok, image = cap.read()
                    if not ok:
                        break
                    with self.lock:
                        self.frames[config.name] = Packet(
                            image, time.monotonic(), version, config.driver_side
                        )
                    if file:
                        self.stop.wait(
                            max(
                                0,
                                1 / (fps if 1 <= fps <= 120 else 25)
                                - (time.monotonic() - start),
                            )
                        )
            except cv2.error:
                LOG.warning("Camera %s could not be read", config.name)
            finally:
                if cap is not None:
                    cap.release()
                with self.lock:
                    self.frames.pop(config.name, None)
            self.stop.wait(2)

    def _confirm(self, name, packet, result):
        version, stamp, old = self.history.get(name, (None, 0, []))
        if version != packet.version or not 0 < packet.taken - stamp <= 4:
            old = []
        current = result["findings"]
        for item in current:
            x, y, r, b = item["box"]
            def nearby(other):
                a, c, d, e = other["box"]
                return (other["label"] == item["label"]
                        and min(r, d) > max(x, a) and min(b, e) > max(y, c))

            matches = [other for other in old if nearby(other)]
            item["confirmed"] = (len(matches) == 1 and sum(nearby(o) for o in current) == 1
                                 and item["label"] != "Unconfirmed plate")
        self.history[name] = packet.version, packet.taken, current

    def _analyze(self):
        model = None
        while not self.stop.wait(0.2):
            if time.monotonic() > self.until:
                with self.lock:
                    self.results.clear()
                    self.history.clear()
                continue
            for name in ["Primary", *(c.name for c in self.configs)]:
                if self.stop.is_set() or time.monotonic() > self.until:
                    break
                with self.lock:
                    packet = self._latest(name)
                    previous = self.results.get(name)
                if packet is None or time.monotonic() - packet.taken > 15:
                    continue
                if previous and previous[0] == packet.version and packet.taken <= previous[1] + 0.75:
                    continue
                try:
                    if model is None:
                        model = RoadVision()
                        # Loading weights can outlast the source or the sample.
                        with self.lock:
                            packet = self._latest(name)
                        if self.stop.is_set() or packet is None or time.monotonic() - packet.taken > 15:
                            continue
                    result = preview(
                        packet.frame, model.scan(packet.frame, packet.side)
                    )
                    self._confirm(name, packet, result)
                    result["status"] = "Sampled"
                except Exception:
                    LOG.exception("Camera analysis failed for %s", name)
                    result = {
                        "status": "Analysis failed. Check model installation and server logs."
                    }
                    if model is None:
                        self.error = "Run python scripts/install_road_models.py and check dependencies."
                        self.stop.wait(5)
                else:
                    self.error = ""
                with self.lock:
                    self.results[name] = packet.version, packet.taken, result

    def close(self):
        self.stop.set()
        for thread in self.threads:
            thread.join(timeout=5)
        with self.lock:
            self.frames.clear()
            self.results.clear()
