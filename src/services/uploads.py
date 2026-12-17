"""Bounded uploads and retention of server-managed video files."""

from contextlib import contextmanager
import logging
import os
from pathlib import Path
import re
import time

from fastapi import HTTPException, UploadFile


@contextmanager
def _stored_upload(file: UploadFile, path: str, limit: int, label: str):
    # Only remove files created by this request, including on validation failure.
    destination = open(path, "xb")
    try:
        with destination:
            total = 0
            while chunk := file.file.read(1024 * 1024):
                total += len(chunk)
                if total > limit:
                    raise HTTPException(
                        413,
                        f"{label} uploads are limited to {limit // (1024 * 1024)} MB.",
                    )
                destination.write(chunk)
            if not total:
                raise HTTPException(400, f"The uploaded {label.lower()} is empty.")
        yield
    except Exception:
        os.remove(path)
        raise


def expire_videos(directory, grabber, wall):
    """Expire only new server-managed files. Leave evidence and historical clips alone."""
    days = int(os.getenv("TRAFFIC_VIDEO_RETENTION_DAYS", "7"))
    if days <= 0 or wall.config_error:
        return 0
    cutoff = time.time() - days * 86400
    root = Path(__file__).resolve().parents[2]
    protected = {
        (root / c.source).resolve()
        for c in wall.configs
        if isinstance(c.source, str) and "://" not in c.source
    }
    removed = 0
    for path in Path(directory).glob("traffic-*"):
        if not re.fullmatch(r"traffic-[0-9a-f]{32}\.(mp4|avi|mov|mkv)", path.name):
            continue
        try:
            if path.is_symlink() or not path.is_file() or path.resolve() in protected:
                continue
            with grabber.lock:
                if (
                    isinstance(grabber.src, str)
                    and "://" not in grabber.src
                    and Path(grabber.src).resolve() == path.resolve()
                ):
                    continue
                if path.stat().st_mtime < cutoff:
                    path.unlink()
                    removed += 1
        except OSError:
            logging.warning("Could not expire managed video %s", path.name)
    return removed
