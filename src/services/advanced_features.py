import json
import os
import threading
import uuid
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional

if __package__ == "src.services":
    from src.config import CITIZEN_UPLOAD_DIR, EVIDENCE_DIR, _connect_database
else:
    from config import CITIZEN_UPLOAD_DIR, EVIDENCE_DIR, _connect_database


class AdvancedTrafficFeatures:
    """Local implementations for the project feature extension suite."""

    def __init__(self) -> None:
        self.db_file = "citizen_safety.db"
        self.lock = threading.Lock()
        os.makedirs(CITIZEN_UPLOAD_DIR, exist_ok=True)
        os.makedirs(EVIDENCE_DIR, exist_ok=True)
        self._init_db()

    def _init_db(self) -> None:
        connection = _connect_database(self.db_file)
        try:
            cursor = connection.cursor()
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS duplicate_violations (
                    duplicate_id TEXT PRIMARY KEY,
                    plate TEXT,
                    violation_type TEXT,
                    challan_no TEXT,
                    observed_at TEXT
                )
                """
            )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS offline_challan_queue (
                    queue_id TEXT PRIMARY KEY,
                    payload TEXT,
                    status TEXT,
                    created_at TEXT,
                    synced_at TEXT
                )
                """
            )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS violation_appeals (
                    appeal_id TEXT PRIMARY KEY,
                    challan_no TEXT,
                    plate TEXT,
                    reason TEXT,
                    evidence_path TEXT,
                    status TEXT,
                    created_at TEXT,
                    operator_note TEXT
                )
                """
            )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS evidence_access_log (
                    log_id TEXT PRIMARY KEY,
                    evidence_file TEXT,
                    role TEXT,
                    action TEXT,
                    accessed_at TEXT
                )
                """
            )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS model_quality_events (
                    event_id TEXT PRIMARY KEY,
                    camera TEXT,
                    lighting TEXT,
                    actual_outcome TEXT,
                    predicted_outcome TEXT,
                    confidence REAL,
                    recorded_at TEXT
                )
                """
            )
            cursor.execute("CREATE INDEX IF NOT EXISTS duplicate_window ON duplicate_violations(plate,violation_type,observed_at)")
            cursor.execute("CREATE INDEX IF NOT EXISTS queue_state ON offline_challan_queue(status,created_at)")
            connection.commit()
        finally:
            connection.close()

    def explain_violation(
        self,
        violation_type: str,
        plate: Optional[str] = None,
        confidence: Optional[float] = None,
    ) -> Dict[str, Any]:
        key = (violation_type or "").lower()
        explanations = {
            "no helmet": {
                "section": "Section 129/194D MV Act",
                "fine": 1000,
                "summary": "The rider was detected without a helmet.",
            },
            "without helmet": {
                "section": "Section 129/194D MV Act",
                "fine": 1000,
                "summary": "The rider was detected without a helmet.",
            },
            "helmet": {
                "section": "Compliance check",
                "fine": 0,
                "summary": "Helmet status could not be confirmed automatically.",
            },
            "overspeed": {
                "section": "Section 183 MV Act",
                "fine": 1000,
                "summary": "The recorded vehicle speed exceeded the configured corridor limit.",
            },
            "signal jump": {
                "section": "Section 119/177 MV Act",
                "fine": 1000,
                "summary": "The vehicle entered or crossed the stop area during a red signal.",
            },
            "wrong side": {
                "section": "Section 119/177 MV Act",
                "fine": 1000,
                "summary": "The vehicle was detected moving against the traffic direction.",
            },
            "triple riding": {
                "section": "Section 128/194C MV Act",
                "fine": 1000,
                "summary": "More than two riders were detected on a two-wheeler.",
            },
        }
        matched = None
        for name, value in explanations.items():
            if name in key:
                matched = value
                break
        if matched is None:
            matched = {
                "section": "Applicable Motor Vehicles Act provision",
                "fine": 500,
                "summary": "A traffic-rule violation was detected by the automated system.",
            }

        quality = max(0.0, min(100.0, float(confidence or 0.0) * 100))
        return {
            "plate": plate or "UNKNOWN",
            "violation": violation_type or "Unknown violation",
            "section": matched["section"],
            "fine_inr": matched["fine"],
            "summary": matched["summary"],
            "required_documents": ["Driving licence", "Vehicle registration", "Challan reference"],
            "appeal_process": "Submit the challan number, reason and fresh evidence for operator review.",
            "detection_confidence": round(quality, 1),
            "evidence_quality": "HIGH" if quality >= 80 else "MEDIUM" if quality >= 60 else "LOW",
            "automated_decision_notice": "This is a local prototype explanation, not legal advice.",
        }

    def is_duplicate(
        self,
        plate: str,
        violation_type: str,
        challan_no: str,
        window_minutes: int = 10,
    ) -> Dict[str, Any]:
        now = datetime.now()
        connection = _connect_database(self.db_file)
        try:
            cursor = connection.cursor()
            if getattr(connection, "is_postgres", False):
                cursor.execute("LOCK TABLE duplicate_violations IN SHARE ROW EXCLUSIVE MODE")
            else:
                cursor.execute("BEGIN IMMEDIATE")
            cursor.execute(
                """
                SELECT duplicate_id, challan_no, observed_at
                FROM duplicate_violations
                WHERE plate = ? AND lower(violation_type) = ?
                ORDER BY observed_at DESC LIMIT 1
                """,
                (plate.upper().strip(), violation_type.strip().lower()),
            )
            previous = cursor.fetchone()
            if previous:
                try:
                    previous_time = datetime.strptime(previous[2], "%Y-%m-%d %H:%M:%S")
                    if (now - previous_time).total_seconds() <= window_minutes * 60:
                        return {
                            "duplicate": True,
                            "original_challan": previous[1],
                            "window_minutes": window_minutes,
                        }
                except (TypeError, ValueError):
                    pass

            duplicate_id = str(uuid.uuid4())
            cursor.execute(
                "INSERT INTO duplicate_violations VALUES (?, ?, ?, ?, ?)",
                (
                    duplicate_id,
                    plate.upper().strip(),
                    violation_type.strip().lower(),
                    challan_no,
                    now.strftime("%Y-%m-%d %H:%M:%S"),
                ),
            )
            connection.commit()
            return {"duplicate": False, "original_challan": challan_no, "window_minutes": window_minutes}
        finally:
            connection.close()

    def enqueue_offline_challan(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        queue_id = f"Q-{uuid.uuid4().hex[:12].upper()}"
        created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        connection = _connect_database(self.db_file)
        try:
            cursor = connection.cursor()
            cursor.execute(
                "INSERT INTO offline_challan_queue VALUES (?, ?, ?, ?, ?)",
                (queue_id, json.dumps(payload, sort_keys=True), "QUEUED", created_at, None),
            )
            connection.commit()
        finally:
            connection.close()
        return {"queue_id": queue_id, "status": "QUEUED", "created_at": created_at}

    def list_offline_queue(self) -> List[Dict[str, Any]]:
        connection = _connect_database(self.db_file)
        try:
            cursor = connection.cursor()
            cursor.execute(
                "SELECT queue_id, payload, status, created_at, synced_at "
                "FROM offline_challan_queue ORDER BY created_at DESC"
            )
            return [
                {
                    "queue_id": row[0],
                    "payload": json.loads(row[1]),
                    "status": row[2],
                    "created_at": row[3],
                    "synced_at": row[4],
                }
                for row in cursor.fetchall()
            ]
        finally:
            connection.close()

    def sync_offline_queue(self) -> Dict[str, Any]:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        connection = _connect_database(self.db_file)
        try:
            cursor = connection.cursor()
            cursor.execute(
                "UPDATE offline_challan_queue SET status = ?, synced_at = ? WHERE status = ?",
                ("LOCAL_ONLY", now, "QUEUED"),
            )
            connection.commit()
            return {"synced": False, "status": "LOCAL_ONLY", "processed_at": now, "external_confirmed": False}
        finally:
            connection.close()

    def submit_appeal(
        self,
        challan_no: str,
        plate: str,
        reason: str,
        evidence_path: Optional[str] = None,
    ) -> Dict[str, Any]:
        appeal_id = f"APL-{uuid.uuid4().hex[:10].upper()}"
        created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        connection = _connect_database(self.db_file)
        try:
            cursor = connection.cursor()
            cursor.execute(
                "INSERT INTO violation_appeals VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    appeal_id,
                    challan_no,
                    plate.upper(),
                    reason,
                    evidence_path,
                    "SUBMITTED",
                    created_at,
                    None,
                ),
            )
            connection.commit()
        finally:
            connection.close()
        return {
            "appeal_id": appeal_id,
            "challan_no": challan_no,
            "status": "SUBMITTED",
            "created_at": created_at,
        }

    def list_appeals(self) -> List[Dict[str, Any]]:
        connection = _connect_database(self.db_file)
        try:
            cursor = connection.cursor()
            cursor.execute(
                "SELECT appeal_id, challan_no, plate, reason, evidence_path, status, "
                "created_at, operator_note FROM violation_appeals ORDER BY created_at DESC"
            )
            return [
                {
                    "appeal_id": row[0],
                    "challan_no": row[1],
                    "plate": row[2],
                    "reason": row[3],
                    "evidence_path": row[4],
                    "status": row[5],
                    "created_at": row[6],
                    "operator_note": row[7],
                }
                for row in cursor.fetchall()
            ]
        finally:
            connection.close()

    def review_appeal(self, appeal_id: str, status: str, note: str = "") -> Dict[str, Any]:
        status = status.upper()
        if status not in {"APPROVED", "REJECTED", "UNDER_REVIEW"}:
            raise ValueError("Status must be APPROVED, REJECTED, or UNDER_REVIEW.")
        connection = _connect_database(self.db_file)
        try:
            cursor = connection.cursor()
            cursor.execute(
                "SELECT 1 FROM violation_appeals WHERE appeal_id = ?",
                (appeal_id,),
            )
            if cursor.fetchone() is None:
                raise KeyError("Appeal not found.")
            cursor.execute(
                "UPDATE violation_appeals SET status = ?, operator_note = ? WHERE appeal_id = ?",
                (status, note, appeal_id),
            )
            connection.commit()
        finally:
            connection.close()
        return {"appeal_id": appeal_id, "status": status, "operator_note": note}

    def assistant_answer(self, question: str) -> Dict[str, Any]:
        text = (question or "").lower()
        if any(word in text for word in ("appeal", "dispute", "wrong")):
            answer = "Submit the challan number, a reason and fresh evidence through the appeal endpoint."
        elif any(word in text for word in ("challan", "fine", "penalty", "payment")):
            answer = "Open the traffic violations section to view a challan, evidence and fine amount."
        elif any(word in text for word in ("document", "license", "registration")):
            answer = "Keep your driving licence, registration certificate, insurance and challan reference available."
        elif any(word in text for word in ("safety", "hazard", "accident")):
            answer = "Use the citizen safety report endpoint to record a local hazard. It does not contact emergency services."
        else:
            answer = "Ask about challans, appeals, required documents or citizen safety reporting."
        return {
            "question": question,
            "answer": answer,
            "mode": "local_rule_based_assistant",
            "external_ai": False,
        }

    def risk_summary(
        self,
        violation_rows: Optional[Iterable[Dict[str, Any]]],
        vehicle_count: Optional[int] = None,
    ) -> Dict[str, Any]:
        rows = list(violation_rows or [])
        severe = sum(
            1
            for row in rows
            if any(
                term in str(row.get("Statutory_Section", "")).lower()
                for term in ("184", "collision", "dangerous")
            )
        )
        score = None
        level = "Insufficient data"
        if violation_rows is not None and vehicle_count is not None:
            score = min(100, int(len(rows) * 2 + severe * 12 + vehicle_count * 1.5))
            level = "HIGH" if score >= 70 else "MEDIUM" if score >= 40 else "LOW"
        return {
            "risk_score": score,
            "risk_level": level,
            "violation_count": len(rows) if violation_rows is not None else None,
            "severe_violation_count": severe if violation_rows is not None else None,
            "vehicle_count": vehicle_count,
            "basis": "Local aggregate heuristic; not validated for accident prevention.",
        }

    @staticmethod
    def _review_label(value: Any) -> str:
        label = value.strip().casefold() if isinstance(value, str) else ""
        return "" if label == "unknown" else label

    def record_model_quality(
        self,
        camera: str,
        lighting: str,
        actual: str,
        predicted: str,
        confidence: float,
    ) -> Dict[str, Any]:
        actual = self._review_label(actual)
        predicted = self._review_label(predicted)
        if not actual or not predicted:
            raise ValueError("Provide a reviewed actual label and a predicted label.")
        event_id = str(uuid.uuid4())
        recorded_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        connection = _connect_database(self.db_file)
        try:
            cursor = connection.cursor()
            cursor.execute(
                "INSERT INTO model_quality_events VALUES (?, ?, ?, ?, ?, ?, ?)",
                (event_id, camera, lighting, actual, predicted, float(confidence), recorded_at),
            )
            connection.commit()
        finally:
            connection.close()
        return {"event_id": event_id, "recorded_at": recorded_at}

    def model_quality_summary(self) -> Dict[str, Any]:
        connection = _connect_database(self.db_file)
        try:
            cursor = connection.cursor()
            cursor.execute(
                "SELECT actual_outcome, predicted_outcome, confidence, lighting, camera "
                "FROM model_quality_events"
            )
            rows = cursor.fetchall()
        finally:
            connection.close()
        total = len(rows)
        reviewed = [(self._review_label(row[0]), self._review_label(row[1])) for row in rows]
        reviewed = [(actual, predicted) for actual, predicted in reviewed if actual and predicted]
        lighting = {}
        for actual, predicted, _, condition, _ in rows:
            a, p = self._review_label(actual), self._review_label(predicted)
            if a and p:
                group = lighting.setdefault(str(condition).lower(), {"correct": 0, "total": 0})
                group["total"] += 1
                group["correct"] += int(a == p)
        correct = sum(actual == predicted for actual, predicted in reviewed)
        average_confidence = round(sum(float(row[2]) for row in rows) / total, 2) if total else 0.0
        return {
            "total_events": total,
            "lighting": lighting,
            "reviewed_examples": len(reviewed),
            "correct_predictions": correct,
            "accuracy": round(correct / len(reviewed) * 100, 2) if reviewed else None,
            "average_confidence": average_confidence,
        }

    def log_evidence_access(self, evidence_file: str, role: str, action: str) -> None:
        connection = _connect_database(self.db_file)
        try:
            cursor = connection.cursor()
            cursor.execute(
                "INSERT INTO evidence_access_log VALUES (?, ?, ?, ?, ?)",
                (
                    str(uuid.uuid4()),
                    os.path.basename(evidence_file),
                    role,
                    action,
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                ),
            )
            connection.commit()
        finally:
            connection.close()

    def evidence_accesses(self) -> List[Dict[str, Any]]:
        connection = _connect_database(self.db_file)
        try:
            cursor = connection.cursor()
            cursor.execute(
                "SELECT evidence_file, role, action, accessed_at "
                "FROM evidence_access_log ORDER BY accessed_at DESC LIMIT 100"
            )
            return [
                {"evidence_file": row[0], "role": row[1], "action": row[2], "accessed_at": row[3]}
                for row in cursor.fetchall()
            ]
        finally:
            connection.close()


advanced_features = AdvancedTrafficFeatures()
