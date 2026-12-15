"""Activate a known local model at next startup, preserving the previous selection."""

import argparse
import hashlib
import json
from pathlib import Path
from src.config import PROJECT_ROOT, MODEL_PATH

STATE = Path(PROJECT_ROOT, "data/private/model.json")


def version(path):
    path = Path(path).resolve(strict=True)
    if path.suffix.lower() not in (".pt", ".onnx"):
        raise ValueError("Expected .pt or .onnx")
    return {"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def select(path):
    state = (
        json.loads(STATE.read_text())
        if STATE.exists()
        else {"active": version(MODEL_PATH)}
    )
    active = version(path) if path else state.get("previous")
    if not active or version(active["path"]) != active:
        raise ValueError("No valid previous version")
    if active == state["active"]:
        return
    STATE.parent.mkdir(parents=True, exist_ok=True)
    temp = STATE.with_suffix(".tmp")
    temp.write_text(json.dumps(dict(active=active, previous=state["active"]), indent=2))
    temp.replace(STATE)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--activate")
    group.add_argument("--rollback", action="store_true")
    select(parser.parse_args().activate)
