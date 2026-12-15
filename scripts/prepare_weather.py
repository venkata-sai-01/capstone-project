"""Expand only the IDD training partition. Keep original evaluation frames untouched."""

from pathlib import Path
import hashlib
import shutil

import cv2
import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "datasets/idd_vehicle_pilot"
TARGET = ROOT / "runs/weather-data"


def variants(frame, seed):
    rng = np.random.default_rng(seed)
    dark = np.power(frame / 255.0, 1.55) * 135 + rng.normal(0, 3, frame.shape)
    yield "night", dark.clip(0, 255).astype("uint8")
    rain = np.zeros(frame.shape[:2], np.uint8)
    h, w = rain.shape
    for x, y in rng.integers([0, 0], [w, h], (max(1, h * w // 1700), 2)):
        cv2.line(rain, (x, y), (x - 4, y + 16), 80, 1)
    yield (
        "rain",
        cv2.addWeighted(
            frame,
            0.75,
            cv2.cvtColor(cv2.GaussianBlur(rain, (3, 3), 0), cv2.COLOR_GRAY2BGR),
            1,
            22,
        ),
    )


def prepare():
    meta = yaml.safe_load((SOURCE / "data.yaml").read_text())
    keep = [1, 2, 3, 4, 5, 6, 11, 12, 13, 14]
    seen = set()
    for part in ("test", "val", "train"):
        images = TARGET / part / "images"
        labels = TARGET / part / "labels"
        for path in (images, labels):
            path.mkdir(exist_ok=True, parents=True)
        for path in sorted((SOURCE / part / "images").glob("*.jpg")):
            digest = hashlib.sha256(path.read_bytes()).digest()
            if digest in seen:
                continue
            seen.add(digest)
            rows = []
            for line in (
                (path.parent.parent / "labels" / (path.stem + ".txt"))
                .read_text()
                .splitlines()
            ):
                cls, rest = line.split(maxsplit=1)
                if int(cls) in keep:
                    rows.append(f"{keep.index(int(cls))} {rest}")
            text = "\n".join(rows)
            shutil.copyfile(path, images / path.name)
            (labels / (path.stem + ".txt")).write_text(text)
            if part == "train":
                for mode, image in variants(
                    cv2.imread(str(path)), int.from_bytes(digest[:4], "big")
                ):
                    if not cv2.imwrite(str(images / (mode + "_" + path.name)), image):
                        raise IOError(path)
                    (labels / (mode + "_" + path.stem + ".txt")).write_text(text)
        print(part, len(list(images.glob("*.jpg"))))
    meta.update(
        path=TARGET.as_posix(), names=[meta["names"][i] for i in keep], nc=len(keep)
    )
    (TARGET / "data.yaml").write_text(yaml.safe_dump(meta))


if __name__ == "__main__":
    prepare()
