import os
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
from fastapi.testclient import TestClient

from scripts.evaluate_safety import evaluate
from src import main
from src.services import pipeline
from src.services.operations import Operations
from src.services.pipeline import APPoliceRadarSafetyEngine


class OperationsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ops = Operations(Path(tmp.name))
        self.frame = np.zeros((180, 320, 3), np.uint8)
        self.ops.observe(self.frame, 0, 1, True, "demo.mp4", (10, 25), 5)
        self.engine = SimpleNamespace(operations=self.ops, fast_mode=False, all_objects=True, model=SimpleNamespace(device="cpu"),
                                      issue_reviewed=Mock(return_value="CH-DEMO"))
        for context in (patch.object(main, "pipeline_engine", self.engine),
                        patch.object(main.advanced_features, "log_evidence_access"),
                        patch.object(main.advanced_features, "model_quality_summary", return_value={"lighting":{}}),
                        patch.dict(os.environ, TRAFFIC_OPERATOR_TOKEN="o"*48, TRAFFIC_VIEWER_TOKEN="v"*48)):
            context.start()
            self.addCleanup(context.stop)
        self.client = TestClient(main.app, headers={"Authorization":"Bearer "+"o"*48})

    def test_dispatch_requires_explicit_operator_and_no_second_decision(self):
        engine = APPoliceRadarSafetyEngine.__new__(APPoliceRadarSafetyEngine)
        engine.operations = self.ops
        engine.processed_violations = set()
        engine.vehicle_plates = {42:"DEMO"}
        engine.frame_limit = 50
        with patch("src.services.pipeline.ap_rto_gateway.submit_challan_async") as send:
            for _ in range(2):
                engine._dispatch_violation(42,"car","overspeed_lmv",65,self.frame,[1,2,40,60])
            send.assert_not_called()
        cases = self.ops.overview()["cases"]
        self.assertEqual(len(cases), 1)
        key = cases[0]["id"]
        self.assertEqual(cases[0]["status"], "Pending")
        path = "/api/operations/decision/"+key
        body = {"action":"approve","reason":"Checked the frame"}
        denied = self.client.post(path,json=body,headers={"Authorization":"Bearer "+"v"*48})
        self.assertEqual(denied.status_code,403)
        self.assertEqual(self.client.post(path,json=dict(body,reason=" ")).status_code,409)
        self.engine.issue_reviewed.assert_not_called()
        self.assertEqual(self.client.post("/api/operations/evidence/"+key).status_code,200)
        self.assertEqual(self.client.post(path,json=body).json()["challan"],"CH-DEMO")
        self.assertEqual(self.client.post(path,json=body).status_code,409)
        self.engine.issue_reviewed.assert_called_once()

    def test_reviewed_event_uses_original_limit_and_plate(self):
        engine = APPoliceRadarSafetyEngine.__new__(APPoliceRadarSafetyEngine)
        engine.lock = threading.Lock()
        engine.snapshot_dir = str(self.ops.folder)
        engine.csv_log_file = str(self.ops.folder/"review.csv")
        engine.total_violations = engine.total_fines_inr = 0
        engine.district_violation_counts = {}
        engine.violation_events = []
        profile = dict.fromkeys(("owner_name","dl_number","dto_office","district","veh_class",
                                 "make_model","fuel_type","fastag_id"), "Demo")
        key = self.ops.propose(self.frame, plate="AP 01 XX 0001", track_id=3, v_type="car",
                               violation_type="overspeed_lmv", speed=65, limit=50, box=[0,0,25,25],
                               captured="2026-12-10 11:15:00")
        with (patch.object(pipeline,"DATABASE_URL",""),
              patch.object(pipeline.vahan_db,"resolve_plate_to_profile",return_value=profile),
              patch.object(pipeline.ap_cctns_radar,"check_hotlist",return_value=None),
              patch.object(pipeline.emission_auditor,"compute_vehicle_emission"),
              patch.object(pipeline.timeseries_logger,"log_point"),
              patch.object(pipeline.ap_rto_gateway,"submit_challan_async") as dispatch):
            number = self.ops.decide(key, True, "Verified", engine.issue_reviewed)
        self.assertIn(number, Path(engine.csv_log_file).read_text(encoding="utf8"))
        self.assertEqual(dispatch.call_args.args[0]["speed_limit_kmh"],50)
        self.assertEqual(dispatch.call_args.args[0]["plate_number"],"AP 01 XX 0001")
        self.assertEqual(engine.total_violations,1)

    def test_rejection_and_bounded_replay(self):
        for i in range(1,65):
            self.ops.observe(self.frame,i/5,1,True,"demo.mp4",(20,25),5)
            if i == 30:
                key = self.ops.propose(self.frame)
        clip = self.ops.evidence(key)
        self.assertFalse(clip["recording"])
        self.assertEqual([clip["frames"][i][0] for i in (0,-1)],[-5,5])
        self.ops.decide(key,False,"Incorrect",self.engine.issue_reviewed)
        self.engine.issue_reviewed.assert_not_called()
        self.ops.observe(self.frame,0,2,False,"sim",None,0)
        self.assertEqual(len(self.ops.frames),1)
        self.assertIsNone(self.ops.progress)

    def test_review_export_and_summary(self):
        self.ops.sample(1,self.frame,[dict(kind="vehicle", label="car", bbox=[0,0,20,20],confidence=.9)])
        key = self.client.post("/api/operations/capture").json()["capture"]
        box = dict(label="car",bbox=[0,0,330,20])
        body = dict(capture=key,lighting="night",boxes=[box])
        path = "/api/operations/corrections"
        self.assertEqual(self.client.post(path,json=body).status_code,422)
        box["bbox"][2] = 20
        self.assertEqual(self.client.post(path,json=body).json(),{"saved":1})
        self.assertEqual(self.client.post(path,json=body).status_code,409)
        self.assertTrue((self.ops.folder/"corrections/labels"/(key+".txt")).read_text().startswith("3 "))
        summary = self.client.get("/api/operations").json()
        self.assertEqual(summary["reviewed"]["night"],[1,1,1])
        self.assertEqual(summary["density"][0][0],"demo.mp4")
        self.assertEqual(summary["progress"]["eta"],50)

    def test_object_mode_is_operator_controlled(self):
        self.engine.lock = threading.Lock()
        self.engine.supported_labels = lambda enabled: ["car", "person"] if enabled else ["car"]
        path = "/api/operations/objects?enabled=false"
        self.assertEqual(self.client.post(path, headers={"Authorization":"Bearer "+"v"*48}).status_code,403)
        self.assertTrue(self.engine.all_objects)
        self.assertEqual(self.client.post(path).json()["supported_labels"],["car"])
        self.assertFalse(self.engine.all_objects)

    def test_calendar_reports(self):
        for date in ["2026-12","2026-12-13"]:
            self.assertTrue(self.client.get("/api/operations/reports/"+date).content.startswith(b"%PDF"))
        self.assertEqual(self.client.get("/api/operations/reports/2026-02-31").status_code,422)
        self.ops.scheduled_reports()
        self.assertEqual(len(list(self.ops.folder.glob("*.pdf"))),2)

    def test_safety_metrics_count_abstentions(self):
        rows = [dict(task=task, sample_id="1",actual="absent",predicted="unknown")
                for task in ("seatbelt","helmet")]
        self.assertEqual(evaluate(rows)["helmet"]["recall"],0)
        self.assertIsNone(evaluate(rows)["seatbelt"]["precision"])
        with self.assertRaises(ValueError):
            evaluate(rows+rows)

