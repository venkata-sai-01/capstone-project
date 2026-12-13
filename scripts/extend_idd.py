"""Build a vehicle-only candidate from complete entries in the local IDD archive."""
import hashlib
import json
import random
import struct
import zlib
from pathlib import Path

import yaml
from ultralytics import YOLO

pilot = Path("datasets/idd_vehicle_pilot")
target = Path("output/idd-extension")
ids = [1, 2, 3, 4, 5, 6, 11, 12, 13, 14]


def entries(stream):
    while (header := stream.read(30))[:4] == b"PK\x03\x04":
        crc, size, _, n, extra = struct.unpack_from("<IIIHH", header, 14)
        name = stream.read(n).decode()
        details = stream.read(extra)
        if size == 0xffffffff:
            size = struct.unpack_from("<Q", details, 12)[0]
        yield Path(name), stream.tell(), size, crc
        stream.seek(size, 1)


def prepare():
    labels = Path("datasets/indian_driving_dataset_idd/IDDDetectionsYOLODataset/train/labels")
    if not labels.is_dir():
        labels = Path("output/idd-labels")
    split = json.loads(Path("reports/idd-road-vehicles/splits.json").read_text())
    excluded = set(sum(split.values(), []))
    seen = {hashlib.sha256(p.read_bytes()).digest() for p in pilot.glob("*/images/*.jpg")}
    for part in ("train", "val"):
        for folder in ("images", "labels"):
            (target / part / folder).mkdir(parents=True, exist_ok=True)

    def save(part, name, image, label):
        rows = []
        for line in label.read_text().splitlines():
            category, coords = line.split(maxsplit=1)
            if int(category) in ids:
                rows.append(f"{ids.index(int(category))} {coords}")
        (target / part / "images" / name).write_bytes(image)
        (target / part / "labels" / label.name).write_text("\n".join(rows))

    for part in ("train", "val"):
        for p in (pilot / part / "images").glob("*.jpg"):
            save(part, p.name, p.read_bytes(), pilot / part / "labels" / p.with_suffix(".txt").name)
    with next(Path("datasets/indian_driving_dataset_idd").glob("*.zip")).open("rb") as stream:
        candidates = [(p, off, size, crc) for p, off, size, crc in entries(stream)
                      if p.parts[-3:-1] == ("train", "images") and p.name not in excluded]
        random.Random(42).shuffle(candidates)
        added = []
        for p, off, size, crc in candidates:
            label = labels / p.with_suffix(".txt").name
            if not label.exists() or (len(added) < 320 and not any(
                    line.startswith("1 ") for line in label.read_text().splitlines())):
                continue
            stream.seek(off)
            data = stream.read(size)
            if len(data) != size:
                continue
            image = zlib.decompress(data, -15)
            digest = hashlib.sha256(image).digest()
            if zlib.crc32(image) != crc or digest in seen:
                continue
            seen.add(digest)
            save("train", p.name, image, label)
            added.append(p.name)
            if len(added) == 640:
                break
    if len(added) != 640:
        raise ValueError("Expected 640 new images with IDD labels in output/idd-labels")
    (target / "added.json").write_text(json.dumps(added, indent=2))
    model = YOLO("assets/models/idd-road-vehicles-yolo26n.pt")
    config = target / "data.yaml"
    config.write_text(yaml.safe_dump(dict(path=str(target.resolve()), train="train/images",
                                          val="val/images", names=model.names)))
    if (target/"candidate").exists():
        raise FileExistsError("Choose a fresh candidate output directory before retraining")
    model.train(data=str(config.resolve()), epochs=2, imgsz=384, batch=8, workers=0,
                seed=42, project=str(target.resolve()), name="candidate", plots=False, amp=False)


if __name__ == "__main__":
    prepare()
