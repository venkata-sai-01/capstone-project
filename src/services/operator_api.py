"""Authenticated FastAPI routes for the operator dashboard."""
import json
import re
import uuid
from datetime import datetime
from typing import Literal

from fastapi import HTTPException, Response
from pydantic import BaseModel, Field

from .operations import ROOT, CLASSES, encoded, jpeg

# Keep existing annotation IDs stable for saved training sets.
REVIEW_CLASSES = [name for name in CLASSES if name != "autorickshaw"]


class Decision(BaseModel):
    action: Literal["approve", "reject"]
    reason: str = Field(min_length=1, max_length=500)


class Annotation(BaseModel):
    label: str
    bbox: tuple[int, int, int, int]


class Correction(BaseModel):
    capture: uuid.UUID
    boxes: list[Annotation] = Field(max_length=200)
    lighting: Literal["day", "night", "rain"]


def register(app, engine, quality):
    captures = {}

    def live():
        current = engine()
        if current is None:
            raise HTTPException(503, "Pipeline unavailable")
        return current

    @app.get("/api/operations/daily")
    def daily():
        from .trends import daily_brief
        return daily_brief(live().operations.db)

    @app.get("/api/operations/trends")
    def trends():
        from .trends import summarize
        return summarize(live().operations.db)

    @app.get("/api/operations")
    def overview():
        current = live()
        return dict(**current.operations.overview(), device=current.model.device, fast=current.fast_mode,
                    all_objects=current.all_objects,
                    lighting=quality.model_quality_summary()["lighting"])

    @app.post("/api/operations/cameras")
    def camera_samples():
        """Request operator-only camera samples and renew the short monitoring session."""
        return live().camera_wall.snapshot()

    @app.post("/api/operations/objects")
    def objects(enabled: bool):
        current = live()
        with current.lock:
            current.all_objects = enabled
        return {"all_objects": enabled, "supported_labels": current.supported_labels(enabled)}

    @app.post("/api/operations/performance")
    def performance(fast: bool):
        current = live()
        with current.lock:
            current.fast_mode = fast
        return {"fast": fast}

    @app.get("/api/operations/models")
    def models():
        report = ROOT / "reports/idd-road-vehicles/candidates.json"
        if not report.exists():
            raise HTTPException(404, "Run scripts.benchmark_candidates first")
        return json.loads(report.read_text())

    @app.post("/api/operations/evidence/{key}")
    def evidence(key: uuid.UUID):
        try:
            result = live().operations.evidence(key.hex)
            quality.log_evidence_access(key.hex, "operator", "review")
            return result
        except KeyError:
            raise HTTPException(404, "Unknown case") from None

    @app.post("/api/operations/decision/{key}")
    def decision(key: uuid.UUID, body: Decision):
        current = live()
        try:
            number = current.operations.decide(key.hex, body.action == "approve",
                                               body.reason, current.issue_reviewed)
            return {"challan": number}
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc

    @app.get("/api/operations/reports/{period}")
    def report(period: str):
        if not re.fullmatch(r"\d{4}-\d{2}(-\d{2})?", period):
            raise HTTPException(422, "Expected YYYY-MM or YYYY-MM-DD")
        try:
            datetime.strptime(period, "%Y-%m" if len(period)==7 else "%Y-%m-%d")
        except ValueError:
            raise HTTPException(422, "Invalid calendar date") from None
        return Response(live().operations.report(period), media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="traffic-{period}.pdf"'})

    @app.post("/api/operations/capture")
    def capture():
        ops = live().operations
        with ops.lock:
            if ops.capture is None:
                raise HTTPException(409, "Wait for a frame")
            frame, detections, camera = ops.capture
            key = uuid.uuid4().hex
            photo = jpeg(frame)
            if len(captures) >= 12:
                captures.pop(next(iter(captures)))
            captures[key] = photo, detections, camera, frame.shape[:2]
            return dict(capture=key, image=encoded(photo), detections=detections, classes=REVIEW_CLASSES)

    @app.post("/api/operations/corrections")
    def correct(body: Correction):
        ops = live().operations
        key = body.capture.hex
        with ops.lock:
            if key not in captures:
                raise HTTPException(409, "Capture expired or already saved")
            image, detections, camera, (h,w) = captures[key]
            lines = []
            for box in body.boxes:
                x,y,r,b = box.bbox
                if not (box.label in REVIEW_CLASSES and 0 <= x < r <= w and 0 <= y < b <= h):
                    raise HTTPException(422, "Invalid vehicle or box outside the frame")
                lines.append(f"{CLASSES.index(box.label)} {(x+r)/(2*w)} {(y+b)/(2*h)} {(r-x)/w} {(b-y)/h}")
            out = ops.folder / "corrections"
            for folder in ("images","labels","reviews"):
                (out/folder).mkdir(parents=True, exist_ok=True)
            (out/"images"/(key+".jpg")).write_bytes(image)
            (out/"labels"/(key+".txt")).write_text("\n".join(lines))
            (out/"classes.txt").write_text("\n".join(CLASSES))
            (out/"reviews"/(key+".json")).write_text(json.dumps(dict(camera=camera,
                original=detections, reviewed=body.model_dump(mode="json"))))
            ops.score_review(key, body.lighting, detections, body.boxes, camera)
            captures.pop(key)
        return {"saved":len(lines)}

