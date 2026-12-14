"""Install pinned model files for the camera wall without loading downloaded code."""

import hashlib
import shutil
import tempfile
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
MODELS = {
    "road-scene.pt": (
        "https://github.com/ultralytics/assets/releases/download/v8.4.0/yolo26n.pt",
        "9b09cc8bf347f0fc8a5f7657480587f25db09b34bf33b0652110fb03a8ad4fef",
    ),
    "road-helmet.onnx": (
        "https://huggingface.co/Smolry/Helmet-classifer/resolve/main/helmet.onnx",
        "d7f1c2a38c341d55dae7478f3ba19a27ac2b3a6d4006cd843eebebbc5508888a",
    ),
    "road-plate.onnx": (
        "https://huggingface.co/morsetechlab/yolov11-license-plate-detection/resolve/main/license-plate-finetune-v1n.onnx",
        "693133a1db97a3ba1e90068986f80afb72c3fcddb681e57181a89a9a3dc351d6",
    ),
    "road-ocr.onnx": (
        "https://github.com/ankandrew/fast-plate-ocr/releases/download/arg-plates/cct_s_v2_global.onnx",
        "384bbbd2cea3ef54761d3df70822ef3a349ee1a112aeafddbe0e3ba06bc6e47b",
    ),
}


def install():
    folder = ROOT / "assets/models"
    folder.mkdir(parents=True, exist_ok=True)
    for name, (url, digest) in MODELS.items():
        path = folder / name
        if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == digest:
            print("Verified", name)
            continue
        with tempfile.TemporaryDirectory(dir=folder) as temp:
            target = Path(temp) / name
            with urlopen(url, timeout=180) as response, target.open("wb") as output:
                shutil.copyfileobj(response, output)
            if hashlib.sha256(target.read_bytes()).hexdigest() != digest:
                raise ValueError(
                    f"Unexpected checksum for {name}. Existing files unchanged."
                )
            target.replace(path)
        print("Installed", name)


if __name__ == "__main__":
    install()
