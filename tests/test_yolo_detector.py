import builtins
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from src.yolo_detector import IoUTracker, YOLO26Detector


class FakeTensor:
    def __init__(self, value: np.ndarray):
        self.value = value

    def cpu(self) -> "FakeTensor":
        return self

    def numpy(self) -> np.ndarray:
        return self.value


class FakeBoxes:
    def __init__(
        self,
        xyxy: list[list[float]],
        class_ids: list[int],
        scores: list[float],
    ):
        self.xyxy = FakeTensor(np.asarray(xyxy, dtype=np.float32).reshape(-1, 4))
        self.cls = FakeTensor(np.asarray(class_ids, dtype=np.float32))
        self.conf = FakeTensor(np.asarray(scores, dtype=np.float32))


class FakeModel:
    names = {0: "car", 1: "person"}

    def __init__(self):
        self.calls: list[dict] = []
        self.boxes = FakeBoxes([[10, 20, 50, 60]], [0], [0.9])

    def predict(self, **kwargs):
        self.calls.append(kwargs)
        return [SimpleNamespace(boxes=self.boxes)]


class YOLO26InitializationTests(unittest.TestCase):
    def test_rejects_unknown_model_format(self) -> None:
        with self.assertRaisesRegex(ValueError, "checkpoint"):
            YOLO26Detector("model.bin")

    def test_reports_when_ultralytics_is_not_installed(self) -> None:
        with patch.dict(sys.modules, {"ultralytics": None}):
            with self.assertRaisesRegex(RuntimeError, "Install project dependencies"):
                YOLO26Detector("model.pt")

    def test_initializes_ultralytics_checkpoint_and_class_names(self) -> None:
        model = FakeModel()
        with patch.dict(
            sys.modules,
            {"ultralytics": SimpleNamespace(YOLO=lambda *args, **kwargs: model)},
        ):
            detector = YOLO26Detector("model.pt")

        self.assertIs(detector.model, model)
        self.assertEqual(detector.names, ["car", "person"])

    def test_falls_back_to_sibling_onnx_when_torch_dll_loading_fails(self) -> None:
        real_import = builtins.__import__

        def import_with_blocked_torch(name, *args, **kwargs):
            if name == "ultralytics":
                raise OSError("Application Control blocked torch_python.dll")
            return real_import(name, *args, **kwargs)

        with tempfile.TemporaryDirectory() as directory:
            checkpoint = Path(directory) / "model.pt"
            onnx_path = checkpoint.with_suffix(".onnx")
            checkpoint.touch()
            onnx_path.touch()
            onnx_path.with_suffix(".labels.json").write_text(
                json.dumps({"0": "car"}), encoding="utf-8"
            )
            network = SimpleNamespace()
            with (
                patch("builtins.__import__", side_effect=import_with_blocked_torch),
                patch("cv2.dnn.readNetFromONNX", return_value=network),
            ):
                detector = YOLO26Detector(checkpoint)

        self.assertIs(detector.onnx_net, network)
        self.assertEqual(detector.loaded_path, onnx_path)
        self.assertEqual(detector.names, ["car"])


class YOLO26InferenceTests(unittest.TestCase):
    def test_onnx_boxes_are_unpadded_and_filtered(self) -> None:
        detector, _ = self.detector_with_fake_model()
        detector.onnx_net = SimpleNamespace(
            setInput=lambda blob: self.assertEqual(blob.shape, (1, 3, 640, 640)),
            getUnconnectedOutLayersNames=lambda: ("output",),
            forward=lambda _: np.array([[[20, 200, 100, 260, 0.9, 1],
                                         [0, 0, 0, 0, 0.1, 0]]], dtype=np.float32),
        )
        boxes, _, classes, scores, _ = detector.infer(np.zeros((160, 320, 3), np.uint8), 0.3)
        np.testing.assert_array_equal(boxes, [[10, 20, 50, 50]])
        np.testing.assert_array_equal(classes, [1])
        np.testing.assert_allclose(scores, [0.9])

    def test_decodes_yolo26_logits_and_normalized_boxes(self) -> None:
        detector, _ = self.detector_with_fake_model()
        detector.names.append("autorickshaw")
        detector.onnx_net = SimpleNamespace(
            setInput=lambda blob: self.assertEqual(blob.shape, (1, 3, 640, 640)),
            getUnconnectedOutLayersNames=lambda: ("logits", "pred_boxes"),
            forward=lambda _: [
                np.array([[[-4.0, 2.0], [-4.0, 0.0]]], dtype=np.float32),
                np.array([[[0.03125, 0.3125, 0.15625, 0.40625],
                           [0.0, 0.0, 0.0, 0.0]]], dtype=np.float32),
            ],
        )

        boxes, _, classes, scores, _ = detector.infer(
            np.zeros((160, 320, 3), dtype=np.uint8), 0.7
        )

        np.testing.assert_array_equal(boxes, [[10, 20, 50, 50]])
        np.testing.assert_array_equal(classes, [1])
        np.testing.assert_allclose(scores, [1 / (1 + np.exp(-2))])

    @staticmethod
    def detector_with_fake_model() -> tuple[YOLO26Detector, FakeModel]:
        detector = YOLO26Detector.__new__(YOLO26Detector)
        detector.input_width = 640
        detector.input_height = 640
        detector.device = "cpu"
        detector.onnx_net = None
        detector.rickshaw_net = None
        detector.names = ["car", "person"]
        detector.model_class_count = len(detector.names)
        detector.tracker = IoUTracker()
        model = FakeModel()
        detector.model = model
        return detector, model

    def test_runs_model_and_returns_boxes_tracks_classes_and_scores(self) -> None:
        detector, model = self.detector_with_fake_model()

        boxes, track_ids, class_ids, confidences, names = detector.infer(
            np.zeros((100, 100, 3), dtype=np.uint8), 0.3
        )

        np.testing.assert_array_equal(boxes, [[10, 20, 50, 60]])
        np.testing.assert_array_equal(track_ids, [1])
        np.testing.assert_array_equal(class_ids, [0])
        np.testing.assert_allclose(confidences, [0.9])
        self.assertEqual(names, ["car", "person"])
        self.assertEqual(len(model.calls), 1)
        self.assertEqual(model.calls[0]["conf"], 0.3)
        self.assertEqual(model.calls[0]["device"], "cpu")

    def test_scene_merge_keeps_people_and_extra_cars_without_double_counting(self):
        detector, _ = self.detector_with_fake_model()
        detector.names = ["car"]
        scene, model = self.detector_with_fake_model()
        scene.names = ["car", "person", "bench"]
        model.boxes = FakeBoxes([[10,20,50,60], [10,20,50,60], [60,20,100,60],
                                 [101,20,150,60], [1,2,3,4]],
                                [0,1,0,2,2], [.95,.85,.75,.65,.1])
        detector.add_scene_model(scene, vehicles={"car"})
        frame = np.zeros((100,160,3), dtype=np.uint8)
        _, tracks, ids, _, names = detector.infer(frame,.4,scene_frame=frame)
        self.assertEqual([names[i] for i in ids], ["car","person","car","bench"])
        self.assertNotEqual(ids[0], ids[2])
        self.assertEqual(len(set(tracks)),4)
        np.testing.assert_array_equal(tracks, detector.infer(frame,.4,scene_frame=frame)[1])
        self.assertEqual(len(detector.infer(frame,.4)[0]),1)
        self.assertEqual(len(model.calls),2)

    def test_tracks_cycles_rickshaws_and_motorcycles(self) -> None:
        detector, model = self.detector_with_fake_model()
        detector.names = ["cycle", "auto-rickshaw", "cycle rickshaw", "motorcycle"]
        model.boxes = FakeBoxes(
            [
                [10, 20, 50, 60],
                [60, 20, 100, 60],
                [110, 20, 150, 60],
                [160, 20, 200, 60],
            ],
            [0, 1, 2, 3],
            [0.9, 0.9, 0.9, 0.9],
        )

        boxes, track_ids, class_ids, confidences, names = detector.infer(
            np.zeros((100, 220, 3), dtype=np.uint8), 0.3
        )

        self.assertEqual(len(boxes), 4)
        self.assertEqual(set(track_ids), {1, 2, 3, 4})
        self.assertEqual(set(class_ids), {0, 1, 2, 3})
        np.testing.assert_allclose(confidences, [0.9] * 4)
        self.assertEqual(names, detector.names)

    def test_large_frames_use_full_frame_and_overlapping_crop_passes(self) -> None:
        detector, model = self.detector_with_fake_model()

        boxes, _, class_ids, _, _ = detector.infer(
            np.zeros((720, 1280, 3), dtype=np.uint8), 0.3
        )

        self.assertEqual(len(model.calls), 3)
        self.assertEqual(
            [call["source"].shape[:2] for call in model.calls],
            [(720, 1280), (720, 768), (720, 768)],
        )
        np.testing.assert_array_equal(boxes, [[10, 20, 50, 60], [522, 20, 562, 60]])
        np.testing.assert_array_equal(class_ids, [0, 0])

    def test_nms_suppresses_same_class_duplicates_but_keeps_other_classes(self) -> None:
        boxes = np.array(
            [[10, 10, 50, 50], [11, 11, 51, 51], [10, 10, 50, 50]]
        )
        class_ids = np.array([0, 0, 1])
        scores = np.array([0.9, 0.8, 0.85], dtype=np.float32)

        kept_indices = YOLO26Detector._nms_indices(boxes, class_ids, scores)

        np.testing.assert_array_equal(kept_indices, [0, 2])

    def test_box_cut_by_inner_tile_edge_does_not_start_a_second_track(self):
        detector, model = self.detector_with_fake_model()
        model.boxes = FakeBoxes([[0, 15, 45, 85]], [0], [0.9])
        boxes, *_ = detector.infer(np.zeros((720, 1280, 3), dtype=np.uint8), 0.3)
        np.testing.assert_array_equal(boxes, [[0, 15, 45, 85]])

    def test_small_frames_use_single_full_frame_pass(self) -> None:
        detector, _ = self.detector_with_fake_model()

        self.assertEqual(
            detector._inference_regions((480, 640)),
            [(0, 0, 640, 480)],
        )


class IoUTrackerTests(unittest.TestCase):
    def test_tracks_objects_across_frames_and_assigns_new_ids(self) -> None:
        tracker = IoUTracker()
        first_ids = tracker.update(
            np.array([[10, 10, 40, 40], [100, 100, 140, 140]]),
            np.array([2, 3]),
        )
        next_ids = tracker.update(
            np.array([[12, 10, 42, 40], [100, 100, 140, 140], [200, 200, 240, 240]]),
            np.array([2, 3, 2]),
        )

        np.testing.assert_array_equal(first_ids, [1, 2])
        np.testing.assert_array_equal(next_ids, [1, 2, 3])

    def test_tracks_do_not_match_different_classes(self) -> None:
        tracker = IoUTracker()
        first_id = tracker.update(np.array([[10, 10, 40, 40]]), np.array([2]))
        second_id = tracker.update(np.array([[10, 10, 40, 40]]), np.array([3]))

        self.assertNotEqual(first_id[0], second_id[0])


if __name__ == "__main__":
    unittest.main()
