"""Image preparation and optional road masking."""

from typing import List, Optional, Tuple
import cv2
import numpy as np


def fit_frame(frame, width, height):
    """Return the letterboxed image and its source-to-display coordinate mapping."""
    h, w = frame.shape[:2]
    scale = min(width / w, height / h)
    nw, nh = max(1, round(w * scale)), max(1, round(h * scale))
    top, left = (height - nh) // 2, (width - nw) // 2
    if (h, w) == (height, width):
        return frame, (1, 1, 1, 1), (0, 0, 0, 0)
    image = cv2.resize(frame, (nw, nh))
    padded = cv2.copyMakeBorder(
        image, top, height - nh - top, left, width - nw - left, cv2.BORDER_CONSTANT
    )
    return padded, (nw / w, nh / h) * 2, (left, top) * 2


class EnvironmentalAdaptivityEngine:
    """Applies CLAHE and Gamma correction to normalize extreme glare, rain, and nighttime shadows."""

    def __init__(
        self, clip_limit: float = 2.0, tile_grid_size: Tuple[int, int] = (8, 8)
    ):
        self.clahe = cv2.createCLAHE(clipLimit=clip_limit, tileGridSize=tile_grid_size)

    def prepare(self, frame, detector, fast, native):
        """Select a single live pass, native detail or enhanced overlapping crops."""
        if fast:
            detector.full_frame_only = True
            detector.input_height = 640
            return frame
        gray = cv2.cvtColor(frame[::8, ::8], cv2.COLOR_BGR2GRAY)
        # Dim streets benefit from local contrast and overlapping zoomed crops.
        detector.full_frame_only = native and float(gray.mean()) >= 65
        detector.input_height = 1280 if detector.full_frame_only else 640
        if not detector.full_frame_only:
            return self.enhance_frame(frame, gamma=1.05)
        return self.enhance_frame(frame, gamma=1) if float(gray.std()) < 32 else frame

    def enhance_frame(
        self, bgr_frame: np.ndarray, apply_clahe: bool = True, gamma: float = 1.1
    ) -> np.ndarray:
        if not apply_clahe and abs(gamma - 1.0) < 0.01:
            return bgr_frame

        inv_gamma = 1.0 / max(0.1, gamma)
        table = np.array(
            [((i / 255.0) ** inv_gamma) * 255 for i in range(256)], dtype=np.uint8
        )
        gamma_corrected = cv2.LUT(bgr_frame, table)

        if not apply_clahe:
            return gamma_corrected

        lab = cv2.cvtColor(gamma_corrected, cv2.COLOR_BGR2LAB)
        l_channel, a_channel, b_channel = cv2.split(lab)
        l_clahe = self.clahe.apply(l_channel)
        lab_enhanced = cv2.merge((l_clahe, a_channel, b_channel))
        return cv2.cvtColor(lab_enhanced, cv2.COLOR_LAB2BGR)


class DynamicROIMasker:
    """Bitwise mask operator to ignore non-corridor regions (trees, sky, sidewalks)."""

    def __init__(self, width: int = 1280, height: int = 720):
        self.width = width
        self.height = height
        self.polygon_roi: Optional[np.ndarray] = None
        self.mask: np.ndarray = np.full((height, width), 255, dtype=np.uint8)

    def set_roi_polygon(self, points: List[Tuple[int, int]]):
        poly = np.array(points, dtype=np.int32)
        self.polygon_roi = poly
        self.mask = np.zeros((self.height, self.width), dtype=np.uint8)
        cv2.fillPoly(self.mask, [poly], (255,))

    def apply(self, frame: np.ndarray) -> np.ndarray:
        if self.polygon_roi is None:
            return frame
        return cv2.bitwise_and(frame, frame, mask=self.mask)
