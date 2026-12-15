"""Local operator evidence, sampled camera telemetry and period reports."""
import base64
import os
from cryptography.fernet import Fernet
import hashlib
import io
import json
import sqlite3
import threading
import time
import uuid
from collections import Counter, deque
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
CLASSES = ["autorickshaw", "bicycle", "bus", "car", "caravan", "motorcycle",
           "trailer", "train", "truck", "vehicle fallback"]


def jpeg(image):
    return cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 86])[1].tobytes()


def encoded(data):
    return base64.b64encode(data).decode("ascii")


class Operations:
    def __init__(self, folder=None):
        self.folder = folder or ROOT / "data" / "operations"
        self.folder.mkdir(parents=True, exist_ok=True)
        secret = os.getenv("TRAFFIC_EVIDENCE_KEY")
        self.cipher = Fernet(secret.encode()) if secret else None
        self.db = self.folder / "events.sqlite"
        self.lock = threading.RLock()
        self.frames = deque(maxlen=32)
        self.recording = {}
        self.previous = None
        self.source = None
        self.last_sample = self.last_seen = self.still = 0
        self.health = "Waiting"
        self.capture = None
        with closing(sqlite3.connect(self.db)) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS volumes(stamp TEXT,camera TEXT,category TEXT,n INTEGER);
                CREATE INDEX IF NOT EXISTS volume_time ON volumes(stamp);
                CREATE TABLE IF NOT EXISTS review_camera(id TEXT PRIMARY KEY,camera TEXT);
                CREATE TABLE IF NOT EXISTS cases (
                  id TEXT PRIMARY KEY, created TEXT, status TEXT, details TEXT,
                  photo BLOB, note TEXT, decided TEXT, challan TEXT);
                CREATE TABLE IF NOT EXISTS clips (id TEXT, offset REAL, frame BLOB);
                CREATE INDEX IF NOT EXISTS clips_case ON clips(id);
                CREATE TABLE IF NOT EXISTS samples (stamp TEXT, camera TEXT, vehicles INTEGER);
                CREATE INDEX IF NOT EXISTS by_time ON samples(stamp);
                CREATE TABLE IF NOT EXISTS reviews (id TEXT PRIMARY KEY, lighting TEXT,
                    matched INTEGER, predicted INTEGER, actual INTEGER);
            """)

    def seal(self, key, data):
        payload = key.encode() + b":" + data
        if self.cipher:
            return b"ENC1" + self.cipher.encrypt(payload)
        return b"SUM1" + hashlib.sha256(payload).digest() + data

    def unseal(self, key, data):
        if data is None:
            raise KeyError("Evidence expired")
        if data.startswith(b"ENC1"):
            if not self.cipher:
                raise ValueError("Evidence key required")
            owner, raw = self.cipher.decrypt(data[4:]).split(b":", 1)
            if owner != key.encode():
                raise ValueError("Evidence owner mismatch")
            return raw
        if data.startswith(b"SUM1"):
            if hashlib.sha256(key.encode() + b":" + data[36:]).digest() != data[4:36]:
                raise ValueError("Evidence integrity error")
            return data[36:]
        if not data.startswith(b"\xff\xd8"):
            raise ValueError("Unknown evidence format")
        return data

    def retention(self):
        days = int(os.getenv("TRAFFIC_RETENTION_DAYS", "0"))
        if days <= 0:
            return
        cutoff = (datetime.now() - timedelta(days=days)).isoformat()
        with self.lock, closing(sqlite3.connect(self.db)) as db, db:
            db.execute("UPDATE cases SET photo=NULL WHERE status='Rejected' AND decided<?", (cutoff,))
            db.execute("DELETE FROM clips WHERE id IN (SELECT id FROM cases WHERE photo IS NULL)")
            db.execute("DELETE FROM samples WHERE stamp<?", (cutoff,))
            db.execute("DELETE FROM volumes WHERE stamp<?", (cutoff,))

    def observe(self, frame, stamp, version, connected, src, duration, fps):
        now = time.monotonic()
        camera = (Path(str(src)).name if duration else
                  "Camera " + hashlib.sha256(str(src).encode()).hexdigest()[:6])
        if not connected:
            camera = "Simulation"
        with self.lock:
            if self.source != (version, camera) or (self.frames and stamp < self.frames[-1][0]):
                self.frames.clear()
                self.recording.clear()
                self.previous = None
                self.source = (version, camera)
                self.still = now
                self.last_sample = 0
            self.last_seen = now
            self.stamp = stamp
            if self.frames and stamp == self.frames[-1][0] and now - self.still >= 5:
                self.health = "Possibly frozen"
            if not self.frames or stamp - self.frames[-1][0] >= .19:
                small = cv2.resize(frame, (480, 270), interpolation=cv2.INTER_AREA)
                gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
                if self.previous is None or cv2.absdiff(gray, self.previous).mean() > .6:
                    self.still = now
                self.previous = gray
                self.health = ("Simulation" if not connected and src in ("sim", "synthetic_sim") else
                               "Disconnected / simulation" if not connected else
                               "Possibly frozen" if now - self.still >= 5 else
                               "Possibly blurry" if cv2.Laplacian(gray, cv2.CV_32F).var() < 30 else "Online")
                data = jpeg(small)
                self.frames.append((stamp, data))
                while self.frames and stamp - self.frames[0][0] > 5:
                    self.frames.popleft()
                if self.recording:
                    with closing(sqlite3.connect(self.db)) as db, db:
                        for key, start in list(self.recording.items()):
                            if stamp - start > 5:
                                del self.recording[key]
                            else:
                                db.execute("INSERT INTO clips VALUES (?,?,?)", (key, stamp-start, self.seal(key, data)))
            self.progress = None
            if duration:
                seconds, source_fps = duration
                processed = min(seconds, stamp + 1/source_fps)
                self.progress = dict(percent=round(100*processed/seconds, 1),
                                     eta=round((seconds-processed)*source_fps/fps) if fps else None)

    def sample(self, count, frame, detections):
        with self.lock:
            self.capture = (frame, detections, self.source[1])
            if time.monotonic() - self.last_sample < 10:
                return
            self.last_sample = time.monotonic()
            with closing(sqlite3.connect(self.db)) as db, db:
                counts = Counter(d["label"] for d in detections if d.get("kind") == "vehicle")
                db.executemany("INSERT INTO volumes VALUES (?,?,?,?)",
                               [(datetime.now().isoformat(), self.source[1], label, n) for label, n in counts.items()])
                db.execute("INSERT INTO samples VALUES (?,?,?)",
                           (datetime.now().isoformat(), self.source[1], count))

    def propose(self, frame, **details):
        key = uuid.uuid4().hex
        with self.lock, closing(sqlite3.connect(self.db)) as db, db:
            details.update(camera=self.source[1], position=self.stamp)
            db.execute("INSERT INTO cases VALUES (?,?, 'Pending',?,?,NULL,NULL,NULL)",
                       (key, datetime.now().isoformat(timespec="seconds"), json.dumps(details), self.seal(key, jpeg(frame))))
            db.executemany("INSERT INTO clips VALUES (?,?,?)",
                           [(key, t-self.stamp, self.seal(key, img)) for t, img in self.frames])
            self.recording[key] = self.stamp
        return key

    def evidence(self, key):
        with closing(sqlite3.connect(self.db)) as db:
            row = db.execute("SELECT photo,details,status FROM cases WHERE id=?", (key,)).fetchone()
            if not row:
                raise KeyError(key)
            frames = db.execute("SELECT offset,frame FROM clips WHERE id=? ORDER BY offset", (key,))
            return dict(photo=encoded(self.unseal(key, row[0])), details=json.loads(row[1]), status=row[2],
                        recording=key in self.recording,
                        frames=[[round(t, 3), encoded(self.unseal(key, img))] for t, img in frames])

    def decide(self, key, approve, note, issue):
        if not note.strip():
            raise ValueError("Enter the reason for the decision")
        with self.lock, closing(sqlite3.connect(self.db)) as db:
            with db:
                changed = db.execute("UPDATE cases SET status=?,note=?,decided=? WHERE id=? AND status='Pending'",
                                     ("Processing" if approve else "Rejected", note.strip(),
                                      datetime.now().isoformat(), key)).rowcount
                if not changed:
                    raise ValueError("Case unavailable or already reviewed")
            if approve:
                photo, details = db.execute("SELECT photo,details FROM cases WHERE id=?", (key,)).fetchone()
                try:
                    image = cv2.imdecode(np.frombuffer(self.unseal(key, photo), np.uint8), cv2.IMREAD_COLOR)
                    number = issue(image, **json.loads(details))
                except Exception:
                    with db:
                        db.execute("UPDATE cases SET status='Check failure' WHERE id=?", (key,))
                    raise
                with db:
                    db.execute("UPDATE cases SET status='Approved',challan=? WHERE id=?", (number, key))
                return number

    def score_review(self, key, lighting, detections, boxes, camera="Unknown"):
        # Each reviewed vehicle can satisfy at most one same-class prediction.
        remaining = list(boxes)
        predictions = [d for d in detections if d["kind"] == "vehicle"]
        for d in sorted(predictions, key=lambda d: -d["confidence"]):
            a,b,c,f = d["bbox"]
            best, overlap = None, 0.0
            for item in remaining:
                if item.label != d["label"]:
                    continue
                x,y,r,s = item.bbox
                intersection = max(0,min(c,r)-max(a,x)) * max(0,min(f,s)-max(b,y))
                union = (c-a)*(f-b) + (r-x)*(s-y) - intersection
                if union > 0 and intersection/union > overlap:
                    best, overlap = item, intersection/union
            if overlap >= .5:
                remaining.remove(best)
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("INSERT INTO review_camera VALUES (?,?)", (key, camera))
            db.execute("INSERT INTO reviews VALUES (?,?,?,?,?)",
                       (key, lighting, len(boxes)-len(remaining), len(predictions), len(boxes)))

    def overview(self):
        with closing(sqlite3.connect(self.db)) as db:
            reviewed = {light: [matched, predicted, actual] for light, matched, predicted, actual in
                        db.execute("SELECT lighting,sum(matched),sum(predicted),sum(actual) FROM reviews GROUP BY lighting")}
            cases = [dict(id=k, created=t, status=s, note=n, challan=c, **json.loads(d))
                     for k,t,s,d,n,c in db.execute(
                         "SELECT id,created,status,details,note,challan FROM cases "
                         "ORDER BY status='Pending' DESC, rowid DESC LIMIT 100")]
            density = db.execute("SELECT camera,round(avg(vehicles),1),max(vehicles),count(*) FROM samples "
                                 "WHERE stamp>=strftime('%Y-%m-%dT%H:%M:%S','now','localtime','-24 hours') "
                                 "GROUP BY camera ORDER BY 2 DESC").fetchall()
        return dict(reviewed=reviewed, cases=cases, density=density, progress=getattr(self, "progress", None),
                    health="No recent frames" if time.monotonic()-self.last_seen > 8 else self.health)

    def report(self, period):
        from reportlab.pdfgen.canvas import Canvas
        buffer = io.BytesIO()
        pdf = Canvas(buffer, pagesize=(595,842))
        pdf.setTitle("Traffic review " + period)
        pdf.setFillColorRGB(.05,.19,.26)
        pdf.rect(0,720,595,122,fill=1,stroke=0)
        pdf.setFillColorRGB(1,1,1)
        pdf.setFont("Helvetica-Bold",22)
        pdf.drawString(40,780,"Traffic safety   /   " + period)
        pdf.setFont("Helvetica",11)
        pdf.drawString(40,752,"Local demonstration   |   Cases by capture date   |   Simulated registration")
        pdf.setFillColorRGB(.05,.19,.26)
        y = 680
        with closing(sqlite3.connect(self.db)) as db:
            for title, query in [
                ("Review status   /   cases", "SELECT status,count(*) FROM cases WHERE created LIKE ? GROUP BY status"),
                ("Camera   /   mean vehicles per frame   /   peak   /   samples",
                 "SELECT camera,round(avg(vehicles),1),max(vehicles),count(*) FROM samples WHERE stamp LIKE ? GROUP BY camera")]:
                pdf.setFont("Helvetica-Bold",13)
                pdf.drawString(40,y,title)
                y -= 28
                pdf.setFont("Helvetica",11)
                for row in db.execute(query,(period+"%",)).fetchall() or [("No observations",)]:
                    pdf.drawString(40,y,"     /     ".join(str(v)[:45] for v in row))
                    y -= 21
                    if y < 65:
                        pdf.showPage()
                        y = 780
                y -= 26
        pdf.save()
        return buffer.getvalue()

    def scheduled_reports(self):
        self.retention()
        today = datetime.now().date()
        for period in (str(today-timedelta(days=1)), str(today.replace(day=1)-timedelta(days=1))[:7]):
            path = self.folder / f"traffic-{period}.pdf"
            if not path.exists():
                path.write_bytes(self.report(period))

