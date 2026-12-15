import json
import logging
import os
from pathlib import Path
from typing import Any

import cv2
import numpy as np


class IoUTracker:
    def __init__(self, max_missed_frames: int = 12, minimum_iou: float = 0.25):
        self.max_missed_frames = max_missed_frames
        self.minimum_iou = minimum_iou
        self.next_track_id = 1
        self.velocity = {}
        self.tracks: dict[int, tuple[np.ndarray, int, int]] = {}

    @staticmethod
    def _iou(first: np.ndarray, second: np.ndarray) -> float:
        left = max(float(first[0]), float(second[0]))
        top = max(float(first[1]), float(second[1]))
        right = min(float(first[2]), float(second[2]))
        bottom = min(float(first[3]), float(second[3]))
        intersection = max(0.0, right - left) * max(0.0, bottom - top)
        first_area = max(0.0, float(first[2] - first[0])) * max(
            0.0, float(first[3] - first[1])
        )
        second_area = max(0.0, float(second[2] - second[0])) * max(
            0.0, float(second[3] - second[1])
        )
        union = first_area + second_area - intersection
        return intersection / union if union > 0.0 else 0.0

    def update(self, boxes: np.ndarray, class_ids: np.ndarray) -> np.ndarray:
        for track_id, (box, class_id, missed) in list(self.tracks.items()):
            self.tracks[track_id] = (box, class_id, missed + 1)

        matches: list[tuple[float, int, int]] = []
        for detection_index, (box, class_id) in enumerate(zip(boxes, class_ids)):
            for track_id, (track_box, track_class, age) in self.tracks.items():
                if int(class_id) == track_class:
                    overlap = self._iou(box, track_box)
                    if track_id in self.velocity and age <= 3:
                        predicted = track_box + age * self.velocity[track_id]
                        overlap = max(overlap, self._iou(box, predicted) * .95)
                    if overlap >= self.minimum_iou:
                        matches.append((overlap, detection_index, track_id))

        track_ids = np.full(len(boxes), -1, dtype=int)
        matched_detections: set[int] = set()
        matched_tracks: set[int] = set()
        for _, detection_index, track_id in sorted(matches, reverse=True):
            if detection_index in matched_detections or track_id in matched_tracks:
                continue
            track_ids[detection_index] = track_id
            old, _, age = self.tracks[track_id]
            delta = (boxes[detection_index] - old) / age
            self.velocity[track_id] = np.tile((delta[:2] + delta[2:]) / 2, 2)
            self.tracks[track_id] = (
                boxes[detection_index].astype(float),
                int(class_ids[detection_index]),
                0,
            )
            matched_detections.add(detection_index)
            matched_tracks.add(track_id)

        for detection_index, box in enumerate(boxes):
            if detection_index in matched_detections:
                continue
            track_id = self.next_track_id
            self.next_track_id += 1
            track_ids[detection_index] = track_id
            self.tracks[track_id] = (box.astype(float), int(class_ids[detection_index]), 0)

        self.tracks = {
            track_id: track
            for track_id, track in self.tracks.items()
            if track[2] <= self.max_missed_frames
        }
        self.velocity = {k: v for k, v in self.velocity.items() if k in self.tracks}
        return track_ids


class YOLO26Detector:
    TILE_FRACTION = 0.6
    TILE_SPLIT_THRESHOLD = 1.5

    def __init__(self, model_path: str | Path, device: str = "cpu", rickshaw_path: Path | None = None):
        model_path = Path(model_path)
        self.onnx_net: cv2.dnn.Net | None = None
        self.rickshaw_net: cv2.dnn.Net | None = None
        if model_path.suffix.lower() == ".onnx":
            self._load_onnx(model_path)
        elif model_path.suffix.lower() == ".pt":
            try:
                from ultralytics import YOLO
            except ModuleNotFoundError as exc:
                if exc.name != "ultralytics":
                    raise
                raise RuntimeError(
                    "Ultralytics is required for YOLO26. Install project dependencies "
                    "with 'pip install -r requirements.txt'."
                ) from exc
            except OSError as exc:
                onnx_path = model_path.with_suffix(".onnx")
                if not onnx_path.is_file() or not onnx_path.with_suffix(".labels.json").is_file():
                    raise
                logging.getLogger(__name__).warning(
                    "Could not load PyTorch for %s (%s); using ONNX model %s instead.",
                    model_path,
                    exc,
                    onnx_path,
                )
                self._load_onnx(onnx_path)
            else:
                self._load_ultralytics(model_path, YOLO)

        else:
            raise ValueError(f"Expected a YOLO26 .pt checkpoint or end-to-end .onnx export, got {model_path}.")
        self.input_width = 640
        self.input_height = 640
        self.device = device
        self.tracker = IoUTracker()
        self.scene_model = None
        self.model_class_count = len(self.names)
        if rickshaw_path and rickshaw_path.is_file() and (
            not any("rickshaw" in n.lower() for n in self.names)
            or ("autorickshaw" in self.names and os.getenv("TRAFFIC_RICKSHAW_FUSION") == "1")
        ):
            self.rickshaw_net = cv2.dnn.readNetFromONNX(str(rickshaw_path))
            if "autorickshaw" not in self.names:
                self.names.append("autorickshaw")

    def _load_onnx(self, model_path: Path) -> None:
        labels = json.loads(model_path.with_suffix(".labels.json").read_text(encoding="utf-8"))
        self.names = [labels[str(i)] for i in range(len(labels))]
        self.onnx_net = cv2.dnn.readNetFromONNX(str(model_path))
        self.loaded_path = model_path

    def _load_ultralytics(self, model_path: Path, yolo_class: Any) -> None:
        self.model = yolo_class(str(model_path), task="detect")
        self.loaded_path = model_path
        raw_names: Any = self.model.names
        if isinstance(raw_names, dict):
            self.names = [
                str(raw_names.get(index, raw_names.get(str(index), f"class_{index}")))
                for index in range(max((int(key) for key in raw_names), default=-1) + 1)
            ]
        else:
            self.names = [str(name) for name in raw_names]

    @staticmethod
    def _letterbox(frame):
        height, width = frame.shape[:2]
        scale = 640 / max(height, width)
        resized = cv2.resize(frame, (round(width * scale), round(height * scale)))
        h, w = resized.shape[:2]
        left, top = (640 - w) // 2, (640 - h) // 2
        padded = np.full((640, 640, 3), 114, dtype=np.uint8)
        padded[top:top+h, left:left+w] = resized
        return cv2.dnn.blobFromImage(padded, 1/255, swapRB=True), scale, left, top

    def _rickshaws(self, frame, threshold):
        rickshaw_net = self.rickshaw_net
        if rickshaw_net is None:
            raise RuntimeError("The auto-rickshaw ONNX model is not loaded.")
        height, width = frame.shape[:2]
        blob, scale, left, top = self._letterbox(frame)
        rickshaw_net.setInput(blob)
        rows = rickshaw_net.forward()[0].T
        candidates = rows[rows[:, 4] >= threshold]
        centers = candidates[:, :2] - [left, top]
        half_size = candidates[:, 2:4] / 2
        boxes = np.column_stack((centers - half_size, centers + half_size)) / scale
        boxes = np.clip(boxes, 0, [width, height, width, height])
        valid = (boxes[:, 2] > boxes[:, 0]) & (boxes[:, 3] > boxes[:, 1])
        return boxes[valid], candidates[valid, 4]

    def _predict_region(self, region, confidence_threshold):
        onnx_net = self.onnx_net
        if onnx_net is not None:
            blob, scale, left, top = self._letterbox(region)
            onnx_net.setInput(blob)
            output_names = onnx_net.getUnconnectedOutLayersNames()
            raw_outputs = onnx_net.forward(output_names)
            if isinstance(raw_outputs, np.ndarray):
                outputs = [raw_outputs]
            else:
                outputs = [np.asarray(output) for output in raw_outputs]
            if len(outputs) == 1:
                rows = outputs[0]
                if rows.ndim != 3 or rows.shape[0] != 1 or rows.shape[2] != 6:
                    raise ValueError(
                        f"Expected end-to-end YOLO26 output [1, N, 6], got {rows.shape}"
                    )
                rows = rows[0]
                rows = rows[rows[:, 4] >= confidence_threshold]
                boxes = (rows[:, :4] - np.array([left, top, left, top], np.float32)) / scale
                return boxes, rows[:, 5].astype(int), rows[:, 4]

            if len(outputs) != 2:
                raise ValueError(f"Expected one or two YOLO26 ONNX outputs, got {len(outputs)}")
            logits = next(
                (
                    output
                    for output in outputs
                    if output.ndim == 3 and output.shape[-1] == self.model_class_count
                ),
                None,
            )
            normalized_boxes = next(
                (
                    output
                    for output in outputs
                    if output.ndim == 3 and output.shape[-1] == 4
                ),
                None,
            )
            if (
                logits is None
                or normalized_boxes is None
                or logits.shape[:2] != normalized_boxes.shape[:2]
                or logits.shape[0] != 1
            ):
                shapes = [output.shape for output in outputs]
                raise ValueError(f"Unsupported YOLO26 ONNX output shapes: {shapes}")

            logits = logits[0]
            normalized_boxes = normalized_boxes[0]
            class_ids = np.argmax(logits, axis=1)
            confidences = 1.0 / (1.0 + np.exp(-np.clip(logits.max(axis=1), -80, 80)))
            selected = confidences >= confidence_threshold
            coordinates = normalized_boxes[selected] * self.input_width
            boxes = (coordinates - np.array([left, top, left, top], np.float32)) / scale
            return boxes, class_ids[selected], confidences[selected]

        options = dict(source=region, conf=float(confidence_threshold), imgsz=self.input_height, verbose=False)
        try:
            results = self.model.predict(device=self.device, **options)
        except RuntimeError as error:
            if not self.device.startswith("cuda") or "cuda" not in str(error).lower():
                raise
            logging.getLogger(__name__).warning("CUDA inference failed. Switching to CPU.")
            self.device = "cpu"
            self.model.to("cpu")
            self.model.predictor = None
            results = self.model.predict(device="cpu", **options)
        if not results or results[0].boxes is None:
            return np.empty((0, 4)), np.empty(0, dtype=int), np.empty(0)
        detections = results[0].boxes
        boxes = detections.xyxy.cpu().numpy().astype(np.float32)
        class_ids = detections.cls.cpu().numpy().astype(int)
        confidences = detections.conf.cpu().numpy().astype(np.float32)
        return boxes, class_ids, confidences

    def add_scene_model(self, detector, vehicles):
        """Use disjoint class IDs so secondary tracks cannot become enforcement tracks."""
        self.scene_model = detector
        self.scene_names = self.names + detector.names
        self.road_ids = {i for i, name in enumerate(self.scene_names) if name in vehicles}

    def _scene_duplicate(self, box, category, boxes, classes):
        for other, reference in zip(boxes, classes):
            if self.scene_names[category] == self.scene_names[reference]:
                threshold = .45
            elif category in self.road_ids and reference in self.road_ids:
                threshold = .65
            else:
                continue
            if IoUTracker._iou(box, other) >= threshold:
                return True
        return False

    def infer(
        self, frame: np.ndarray, confidence_threshold: float, *, scene_frame=None
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, list[str]]:
        frame_height, frame_width = frame.shape[:2]
        all_boxes: list[np.ndarray] = []
        all_class_ids: list[np.ndarray] = []
        all_confidences: list[np.ndarray] = []

        for left, top, right, bottom in self._inference_regions(frame.shape[:2]):
            region = frame[top:bottom, left:right]
            boxes, class_ids, confidences = self._predict_region(region, confidence_threshold)
            if not len(boxes):
                continue

            # A second crop or the full frame has the rest of objects cut by a
            # tile boundary. Keeping the fragment can create a second track.
            interior = np.ones(len(boxes), dtype=bool)
            if left > 0:
                interior &= boxes[:, 0] > 2
            if top > 0:
                interior &= boxes[:, 1] > 2
            if right < frame_width:
                interior &= boxes[:, 2] < right - left - 2
            if bottom < frame_height:
                interior &= boxes[:, 3] < bottom - top - 2
            boxes, class_ids, confidences = boxes[interior], class_ids[interior], confidences[interior]
            if not len(boxes):
                continue

            boxes[:, [0, 2]] += left
            boxes[:, [1, 3]] += top
            boxes[:, [0, 2]] = np.clip(boxes[:, [0, 2]], 0, frame_width)
            boxes[:, [1, 3]] = np.clip(boxes[:, [1, 3]], 0, frame_height)
            all_boxes.append(boxes)
            all_class_ids.append(class_ids)
            all_confidences.append(confidences)

        if self.rickshaw_net is not None:
            extra_boxes, extra_scores = self._rickshaws(frame, max(0.50, confidence_threshold))
            if len(extra_boxes):
                all_boxes.append(extra_boxes)
                all_class_ids.append(np.full(len(extra_boxes), self.names.index("autorickshaw"), dtype=int))
                all_confidences.append(extra_scores)
        if all_boxes:
            boxes = np.concatenate(all_boxes)
            class_ids = np.concatenate(all_class_ids)
            confidences = np.concatenate(all_confidences)
            kept_indices = self._nms_indices(boxes, class_ids, confidences)
            if self.rickshaw_net is not None:
                # One vehicle may be labelled by both models. Resolve close matches
                # in confidence order while preserving overlapping riders.
                chosen = []
                road_classes = {"car", "truck", "bus", "motorcycle", "bicycle"}
                for index in kept_indices:
                    name = self.names[class_ids[index]]
                    if any(
                        "autorickshaw" in (name, self.names[class_ids[other]])
                        and (name in road_classes or self.names[class_ids[other]] in road_classes)
                        and IoUTracker._iou(boxes[index], boxes[other]) >= 0.65
                        for other in chosen
                    ):
                        continue
                    chosen.append(index)
                kept_indices = np.asarray(chosen, dtype=int)
            boxes = boxes[kept_indices]
            class_ids = class_ids[kept_indices]
            confidences = confidences[kept_indices]
        else:
            boxes = np.empty((0, 4), dtype=int)
            class_ids = np.empty((0,), dtype=int)
            confidences = np.empty((0,), dtype=float)

        names = self.names
        if scene_frame is not None and self.scene_model is not None:
            if scene_frame.shape[:2] != frame.shape[:2]:
                raise ValueError("Scene and traffic frames must share pixel coordinates")
            names = self.scene_names
            extra, ids, scores = self.scene_model._predict_region(scene_frame, confidence_threshold)
            mapped = ids + len(self.names)
            extra = np.clip(extra, 0, [frame_width, frame_height, frame_width, frame_height])
            valid = ((scores >= confidence_threshold)
                     & (extra[:, 2] > extra[:, 0]) & (extra[:, 3] > extra[:, 1]))
            if valid.any():
                extra, mapped, scores = extra[valid], mapped[valid], scores[valid]
                keep = self._nms_indices(extra, mapped, scores)
                keep = [i for i in keep if not self._scene_duplicate(extra[i], mapped[i], boxes, class_ids)]
                boxes = np.concatenate((boxes, extra[keep]))
                class_ids = np.concatenate((class_ids, mapped[keep]))
                confidences = np.concatenate((confidences, scores[keep]))

        track_ids = self.tracker.update(boxes, class_ids)
        return boxes.astype(int), track_ids, class_ids, confidences, names

    def _inference_regions(
        self, image_shape: tuple[int, int]
    ) -> list[tuple[int, int, int, int]]:
        height, width = image_shape
        if getattr(self, "full_frame_only", False):
            return [(0, 0, width, height)]

        def axis_regions(length: int, input_length: int) -> tuple[int, list[int]]:
            if length <= input_length * self.TILE_SPLIT_THRESHOLD:
                return length, [0]
            tile_length = min(
                length,
                max(input_length, int(round(length * self.TILE_FRACTION))),
            )
            return tile_length, [0, length - tile_length]

        tile_width, x_starts = axis_regions(width, self.input_width)
        tile_height, y_starts = axis_regions(height, self.input_height)
        if len(x_starts) == 1 and len(y_starts) == 1:
            return [(0, 0, width, height)]

        regions = [(0, 0, width, height)]
        regions.extend(
            (left, top, left + tile_width, top + tile_height)
            for top in y_starts
            for left in x_starts
        )
        return regions

    @staticmethod
    def _nms_indices(
        boxes: np.ndarray,
        class_ids: np.ndarray,
        scores: np.ndarray,
        iou_threshold: float = 0.45,
    ) -> np.ndarray:
        indices: list[int] = []
        for class_id in np.unique(class_ids):
            class_indices = np.flatnonzero(class_ids == class_id)
            boxes_for_nms = [
                [
                    float(boxes[index, 0]),
                    float(boxes[index, 1]),
                    float(boxes[index, 2] - boxes[index, 0]),
                    float(boxes[index, 3] - boxes[index, 1]),
                ]
                for index in class_indices
            ]
            keep = cv2.dnn.NMSBoxes(
                boxes_for_nms,
                scores[class_indices].tolist(),
                0.0,
                iou_threshold,
            )
            kept_local_indices = np.asarray(keep).reshape(-1).astype(int)
            indices.extend(class_indices[kept_local_indices].tolist())
        indices.sort(key=lambda index: float(scores[index]), reverse=True)
        return np.asarray(indices, dtype=np.int64)
