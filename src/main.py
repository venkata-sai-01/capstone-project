import argparse
import logging
import psutil
from collections import OrderedDict

if __package__:
    from src.services import accounts
else:
    from services import accounts
import asyncio
import csv
import hashlib
import hmac
import importlib
import json
import os
import queue
import random
import re
import sqlite3
import threading
import time
import uuid
import math
from collections import deque
from contextlib import asynccontextmanager, contextmanager
from contextlib import closing
from datetime import datetime
from fractions import Fraction
from typing import Any, Literal, Deque, Dict, List, Optional, Set, Tuple, TypedDict, Union
from urllib.parse import unquote, urlparse

import aiohttp
import cv2
import numpy as np
import pg8000.dbapi
from PIL import Image
from pydantic import BaseModel, Field, ValidationError
import uvicorn
from aiortc import MediaStreamTrack, RTCPeerConnection, RTCSessionDescription
from aiortc.contrib.media import MediaRelay
from av import VideoFrame
from fastapi import FastAPI, HTTPException, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from scipy.optimize import minimize
if __package__:
    from src.auth import (
        AuthenticationConfigurationError,
        OPERATOR,
        PUBLIC_HTTP_PATHS,
        authenticate_token,
        is_loopback_host,
        required_role,
        role_allows,
    )
    from src.detection_overlay import detection_color, draw_detection_overlay
    from src.yolo_detector import YOLO26Detector
else:
    from auth import (
        AuthenticationConfigurationError,
        OPERATOR,
        PUBLIC_HTTP_PATHS,
        authenticate_token,
        is_loopback_host,
        required_role,
        role_allows,
    )
    from detection_overlay import detection_color, draw_detection_overlay
    from yolo_detector import YOLO26Detector


if __package__:
    from src.config import (
        PROJECT_ROOT, DATA_DIR, UPLOADS_DIR, VIDEO_UPLOAD_DIR, CITIZEN_UPLOAD_DIR,
        EVIDENCE_DIR, CSV_LOG_FILE, DEFAULT_MODEL_PATH, DATABASE_URL,
        SQLITE_DATABASE_DIR, DASHBOARD_API_URL, DASHBOARD_UI_URL,
        DASHBOARD_API_INTERFACE_URL, DASHBOARD_ORIGINS, MODEL_PATH,
        _project_path, _load_local_environment, _connect_database,
        _database_backend, _start_auxiliary_server,
    )
    from src.services.traffic import (
        AP_STATUTORY_PENALTIES, OFFICIAL_AP_RTO_MATRIX, FIRST_NAMES, LAST_NAMES,
        FLEET_SPECS, SimVehicle, SimCrossing, SimSurrounding, BlockchainBlock,
        CitizenSafetyReport, EnvironmentalAdaptivityEngine, DynamicROIMasker,
        ChallanBlockchainLedger, PredictiveAccidentPreventionEngine,
        SmartAdaptiveTrafficLightEngine, CitizenSafetyPortalEngine,
        APCCTNSHotlistDatabase, APRTOIntegrationGateway, APVehicleRegistryEngine,
        TimeSeriesMetricsLogger, AcousticAnalysisEngine, IngestionStreamWatchdog,
        DynamicTrafficGrabber, VelocityCollisionIncidentDetector,
        HSRPPlateComplianceEngine, EmergencyVehiclePreemptionEngine,
        EnvironmentalWeatherAnalyzer, FleetCarbonEmissionAuditor,
        APPoliceRadarSafetyEngine, WebRTCVideoStreamTrack, blockchain_ledger,
        predictive_engine, smart_signal, citizen_portal, ap_cctns_radar,
        ap_rto_gateway, vahan_db, timeseries_logger, acoustic_radar, hsrp_engine,
        evpp_engine, weather_engine, emission_auditor,
    )
    from src.services.advanced_features import advanced_features
    from src.services.operator_api import register
    from src.services import pilot_assistant
    from src.services.india_vehicle_codes import validate_driver_name
    from src.web.pages import (
        DASHBOARD_STATIC_DIR,
        build_api_interface_page,
        build_dashboard_page,
    )
else:
    from config import (
        PROJECT_ROOT, DATA_DIR, UPLOADS_DIR, VIDEO_UPLOAD_DIR, CITIZEN_UPLOAD_DIR,
        EVIDENCE_DIR, CSV_LOG_FILE, DEFAULT_MODEL_PATH, DATABASE_URL,
        SQLITE_DATABASE_DIR, DASHBOARD_API_URL, DASHBOARD_UI_URL,
        DASHBOARD_API_INTERFACE_URL, DASHBOARD_ORIGINS, MODEL_PATH,
        _project_path, _load_local_environment, _connect_database,
        _database_backend, _start_auxiliary_server,
    )
    from services.traffic import (
        AP_STATUTORY_PENALTIES, OFFICIAL_AP_RTO_MATRIX, FIRST_NAMES, LAST_NAMES,
        FLEET_SPECS, SimVehicle, SimCrossing, SimSurrounding, BlockchainBlock,
        CitizenSafetyReport, EnvironmentalAdaptivityEngine, DynamicROIMasker,
        ChallanBlockchainLedger, PredictiveAccidentPreventionEngine,
        SmartAdaptiveTrafficLightEngine, CitizenSafetyPortalEngine,
        APCCTNSHotlistDatabase, APRTOIntegrationGateway, APVehicleRegistryEngine,
        TimeSeriesMetricsLogger, AcousticAnalysisEngine, IngestionStreamWatchdog,
        DynamicTrafficGrabber, VelocityCollisionIncidentDetector,
        HSRPPlateComplianceEngine, EmergencyVehiclePreemptionEngine,
        EnvironmentalWeatherAnalyzer, FleetCarbonEmissionAuditor,
        APPoliceRadarSafetyEngine, WebRTCVideoStreamTrack, blockchain_ledger,
        predictive_engine, smart_signal, citizen_portal, ap_cctns_radar,
        ap_rto_gateway, vahan_db, timeseries_logger, acoustic_radar, hsrp_engine,
        evpp_engine, weather_engine, emission_auditor,
    )
    from services.advanced_features import advanced_features
    from services.operator_api import register
    from services import pilot_assistant
    from services.india_vehicle_codes import validate_driver_name
    from web.pages import (
        DASHBOARD_STATIC_DIR,
        build_api_interface_page,
        build_dashboard_page,
    )


# ===========================================================================
# 18. FastAPI App Lifecycle, WebSockets & Dashboard Interface
# ===========================================================================

pipeline_grabber: Optional[DynamicTrafficGrabber] = None
pipeline_engine: Optional[APPoliceRadarSafetyEngine] = None
relay = MediaRelay()
peer_connections: Set[RTCPeerConnection] = set()
active_websocket_clients: Set[WebSocket] = set()
master_track: Optional[WebRTCVideoStreamTrack] = None
VIDEO_SRC: Union[int, str] = 0

os.makedirs(VIDEO_UPLOAD_DIR, exist_ok=True)
os.makedirs(CITIZEN_UPLOAD_DIR, exist_ok=True)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global pipeline_grabber, pipeline_engine, master_track
    grabber = DynamicTrafficGrabber(src=VIDEO_SRC, width=1280, height=720)
    engine = APPoliceRadarSafetyEngine(grabber=grabber, model_path=MODEL_PATH)
    pipeline_grabber = grabber
    pipeline_engine = engine

    grabber.start()
    engine.start()
    acoustic_radar.start()
    ap_rto_gateway.start()

    master_track = WebRTCVideoStreamTrack(engine, fps=30)

    async def send_telemetry(client: WebSocket, message: str) -> bool:
        try:
            await asyncio.wait_for(client.send_text(message), timeout=0.5)
            return True
        except (WebSocketDisconnect, ConnectionResetError, RuntimeError, asyncio.TimeoutError):
            return False

    async def ws_broadcast_loop():
        while True:
            if active_websocket_clients and pipeline_engine is not None:
                with pipeline_engine.lock:
                    meta = dict(pipeline_engine.telemetry)
                msg = json.dumps(meta)
                clients = list(active_websocket_clients)
                results = await asyncio.gather(
                    *(send_telemetry(client, msg) for client in clients)
                )
                active_websocket_clients.difference_update(
                    client for client, sent in zip(clients, results) if not sent
                )
            await asyncio.sleep(0.1)

    async def generate_reports():
        while True:
            try:
                await asyncio.to_thread(engine.operations.scheduled_reports)
                if os.getenv("TRAFFIC_DAILY_BACKUP") == "1":
                    from scripts.maintenance import backup_if_due
                    await asyncio.to_thread(backup_if_due)
            except Exception:
                import logging
                logging.exception("Period report generation failed")
            await asyncio.sleep(1800)

    reports_task = asyncio.create_task(generate_reports())
    broadcast_task = asyncio.create_task(ws_broadcast_loop())
    try:
        yield
    finally:
        reports_task.cancel()
        broadcast_task.cancel()
        await asyncio.gather(broadcast_task, reports_task, return_exceptions=True)
        if pipeline_grabber is not None:
            pipeline_grabber.stop()
        if pipeline_engine is not None:
            pipeline_engine.stop()
        acoustic_radar.stop()
        ap_rto_gateway.stop()
        await asyncio.gather(*[pc.close() for pc in peer_connections], return_exceptions=True)
        peer_connections.clear()
        active_websocket_clients.clear()
        pipeline_grabber = pipeline_engine = master_track = None


app = FastAPI(
    title="Real-Time Multi-Hazard Traffic Surveillance and Automated e-Challan System using Edge YOLO and WebRTC",
    lifespan=lifespan)
dashboard_app = FastAPI(title="Traffic Safety Dashboard", docs_url=None, openapi_url=None)
dashboard_app.mount(
    "/static",
    StaticFiles(directory=str(DASHBOARD_STATIC_DIR)),
    name="dashboard-static",
)
api_interface_app = FastAPI(title="Traffic Safety API Explorer", docs_url=None, openapi_url=None)
MAX_VIDEO_UPLOAD_BYTES = 500 * 1024 * 1024
MAX_APPEAL_EVIDENCE_BYTES = 20 * 1024 * 1024
ALLOWED_VIDEO_EXTENSIONS = {".avi", ".mkv", ".mov", ".mp4"}
LOCAL_DEMO_NO_AUTH = False
ALLOWED_VIDEO_CONTENT_TYPES = {
    "application/octet-stream",
    "video/mp4",
    "video/quicktime",
    "video/x-matroska",
    "video/x-msvideo",
}
ALLOWED_IMAGE_CONTENT_TYPES = {
    ".jpg": {"image/jpeg"},
    ".jpeg": {"image/jpeg"},
    ".png": {"image/png"},
}


@app.get("/")
async def api_root():
    return {
        "service": "traffic-safety-api",
        "status": "ok",
        "docs": "/docs",
        "health": "/api/health",
        "dashboard": DASHBOARD_UI_URL,
    }


@app.middleware("http")
async def request_context_middleware(request: Request, call_next):
    request_id = uuid.uuid4().hex
    request.state.request_id = request_id
    started_at = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        logging.exception("Request failed %s", request_id)
        response = JSONResponse({"detail": "Internal error", "request_id": request_id}, status_code=500)
    route = getattr(request.scope.get("route"), "path", "unknown")
    actor = getattr(request.state, "actor", "anonymous")
    elapsed = round(1000 * (time.perf_counter() - started_at), 2)
    timings.append(elapsed)
    logging.getLogger("uvicorn.error").info(json.dumps(dict(request_id=request_id, route=route,
        method=request.method, status=response.status_code, ms=elapsed)))
    if request.method != "GET" or "evidence" in route or "snapshot" in route:
        try:
            await asyncio.to_thread(accounts.record, actor, request.method + " " + route, response.status_code)
        except sqlite3.Error:
            logging.exception("Audit write failed %s", request_id)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Process-Time-Ms"] = f"{(time.perf_counter() - started_at) * 1000:.2f}"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if request.url.path.startswith("/api/") or request.url.path == "/offer":
        response.headers["Cache-Control"] = "no-store"
    return response


@app.middleware("http")
async def api_authentication_middleware(request: Request, call_next):
    path = request.url.path
    if request.method == "OPTIONS" or path in PUBLIC_HTTP_PATHS:
        return await call_next(request)
    if path != "/offer" and not path.startswith("/api/"):
        return await call_next(request)
    if path in {"/api/auth/login","/api/auth/logout"} and LOCAL_DEMO_NO_AUTH:
        return JSONResponse({"detail":"Account endpoints are disabled in open demo mode"},403)
    if path == "/api/auth/login":
        return await call_next(request)
    if LOCAL_DEMO_NO_AUTH:
        request.state.actor = "local-demo"
        request.state.authenticated_role = OPERATOR
        return await call_next(request)

    authorization = request.headers.get("authorization", "")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        return JSONResponse(
            {"detail": "A bearer access token is required."},
            status_code=401,
            headers={
                "WWW-Authenticate": "Bearer",
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
            },
        )
    try:
        user = await asyncio.to_thread(accounts.identity, token.strip()) if token.strip().startswith("ts.") else None
        role = user[1] if user else authenticate_token(token.strip())
        request.state.actor = user[0] if user else "shared:" + (role or "invalid")
        request.state.session = token.strip() if user else None
    except AuthenticationConfigurationError as error:
        return JSONResponse(
            {"detail": str(error)},
            status_code=503,
            headers={"Cache-Control": "no-store"},
        )
    needed_role = required_role(request.method)
    if role is None:
        return JSONResponse(
            {"detail": "The bearer access token is invalid."},
            status_code=401,
            headers={
                "WWW-Authenticate": "Bearer",
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
            },
        )
    if role != "admin" and path != "/api/auth/logout" and not role_allows(role, needed_role):
        return JSONResponse(
            {"detail": f"The {needed_role} role is required for this operation."},
            status_code=403,
            headers={"Cache-Control": "no-store"},
        )
    request.state.authenticated_role = role
    return await call_next(request)


timings = deque(maxlen=500)
limits = OrderedDict()
app.post("/api/auth/login")(accounts.login)
app.post("/api/auth/logout")(accounts.logout)
app.get("/api/admin/audit")(accounts.history)


@app.middleware("http")
async def version_and_limits(request: Request, call_next):
    path = request.scope["path"]
    if path.startswith("/api/v1/"):
        path = request.scope["path"] = "/api/" + path[8:]
        request.scope["raw_path"] = path.encode()
    if path.startswith("/api/") and request.method != "OPTIONS":
        login = path == "/api/auth/login"
        key = (request.client.host if request.client else "local", login)
        now = time.monotonic()
        bucket = limits.setdefault(key, deque())
        limits.move_to_end(key)
        if len(limits) > 4096:
            limits.popitem(last=False)
        while bucket and bucket[0] <= now - 60:
            bucket.popleft()
        if len(bucket) >= (10 if login else 900):
            return JSONResponse({"detail": "Try again later"}, 429, headers={"Retry-After": "60"})
        bucket.append(now)
    response = await call_next(request)
    if path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/api/challans/delivery")
def delivery_status():
    return ap_rto_gateway.outbox.counts(ap_rto_gateway.destination)


@app.get("/api/performance")
def performance():
    values = sorted(timings)
    engine = pipeline_engine
    return dict(cpu=psutil.cpu_percent(), memory_mb=round(psutil.Process().memory_info().rss / 1048576),
                p95_ms=values[int(.95 * len(values))] if values else None,
                fps=engine.telemetry.get("fps") if engine else None,
                device=engine.model.device if engine else None,
                model=engine.model_path.name if engine else None)


app.add_middleware(
    CORSMiddleware,
    allow_origins=DASHBOARD_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)


class TelemetrySettings(BaseModel):
    speed_limit: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    distance_m: float | None = Field(default=None, gt=0, le=10000, allow_inf_nan=False)
    conf: float | None = Field(default=None, allow_inf_nan=False)
    line1_y: int | None = None
    line2_y: int | None = None
    calibrated: bool | None = None
    direction: Literal["either", "up", "down", "left_up", "left_down"] | None = None
    divider_x: int | None = None
    driver_side: Literal["off", "left", "right"] | None = None


def apply_settings(data):
    settings = TelemetrySettings.model_validate(data)
    if settings.calibrated:
        if None in (settings.line1_y, settings.line2_y, settings.distance_m):
            raise ValueError("Specify both lines and the measured distance")
        if not 50 <= settings.line1_y <= 650 or not settings.line1_y + 30 <= settings.line2_y <= 700:
            raise ValueError("Invalid calibration lines")
    if pipeline_engine is not None:
        pipeline_engine.update_params(**settings.model_dump(exclude_none=True))


@app.websocket("/ws/telemetry")
async def websocket_telemetry(websocket: WebSocket):
    origin = websocket.headers.get("origin")
    if origin and origin.rstrip("/") not in DASHBOARD_ORIGINS:
        await websocket.close(code=4403, reason="WebSocket origin is not allowed.")
        return
    await websocket.accept()
    session_token = None
    if LOCAL_DEMO_NO_AUTH:
        role = OPERATOR
    else:
        role = None
    try:
        if role is None:
            try:
                auth_message = await asyncio.wait_for(websocket.receive_text(), timeout=5.0)
            except asyncio.TimeoutError:
                await websocket.close(code=4401, reason="Authentication timed out.")
                return
            try:
                auth_data = json.loads(auth_message)
            except json.JSONDecodeError:
                await websocket.close(code=4401, reason="Authentication is required.")
                return
            try:
                token = auth_data.get("token") if isinstance(auth_data, dict) else None
                user = await asyncio.to_thread(accounts.identity, token)
                session_token = token if user else None
                role = (
                    (user[1] if user else authenticate_token(token))
                    if isinstance(auth_data, dict) and auth_data.get("type") == "auth"
                    else None
                )
            except AuthenticationConfigurationError:
                await websocket.close(code=1011, reason="Access control is not configured.")
                return
        if role is None:
            await websocket.close(code=4401, reason="Invalid access token.")
            return
        await websocket.send_json({"type": "authenticated", "role": role})
        active_websocket_clients.add(websocket)
        while True:
            if session_token:
                if not await asyncio.to_thread(accounts.identity, session_token):
                    await websocket.close(code=4401)
                    return
                try:
                    data_text = await asyncio.wait_for(websocket.receive_text(), 5)
                except asyncio.TimeoutError:
                    continue
                if not await asyncio.to_thread(accounts.identity, session_token):
                    await websocket.close(code=4401)
                    return
            else:
                data_text = await websocket.receive_text()
            try:
                data = json.loads(data_text)
            except json.JSONDecodeError:
                await websocket.send_json({"error": "Telemetry settings must be valid JSON."})
                continue
            if not isinstance(data, dict):
                await websocket.send_json({"error": "Telemetry settings must be a JSON object."})
                continue
            if role not in (OPERATOR, "admin"):
                await websocket.send_json({"error": "Operator access is required to change settings."})
                continue
            try:
                apply_settings(data)
            except ValueError:
                await websocket.send_json({"error": "Invalid telemetry settings."})
    except (WebSocketDisconnect, ConnectionResetError, RuntimeError):
        pass
    finally:
        active_websocket_clients.discard(websocket)


START_TIME = time.monotonic()


def _video_source_mode() -> str:
    if pipeline_grabber is None:
        return "unknown"
    if not pipeline_grabber.has_source or pipeline_grabber.src == "synthetic_sim":
        return "simulator"
    source = pipeline_grabber.src
    if isinstance(source, int) or (isinstance(source, str) and source.isdigit()):
        return "camera"
    return "uploaded_video"


def _database_health_check() -> Dict[str, str]:
    connection = _connect_database("traffic_registry.db")
    try:
        row = connection.cursor().execute("SELECT 1").fetchone()
        if row is None or tuple(row) != (1,):
            raise RuntimeError(f"Unexpected database health-check response: {row!r}")
    finally:
        connection.close()
    return {"status": "ok", "database": _database_backend()}


def _system_overview() -> Dict[str, Any]:
    base_health = _database_health_check()
    return {
        "project_name": "AI Traffic Safety Command Center",
        "status": "demo_operational",
        "deployment_class": "local_prototype",
        "database": base_health["database"],
        "uptime_seconds": round(time.monotonic() - START_TIME, 2),
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "ai_layers": [
            {"name": "Vision intelligence", "detail": "Local YOLO inference + ROI and CLAHE preprocessing", "active": True},
            {"name": "Predictive risk engine", "detail": "Local TTC, lane drift, stall and wrong-way heuristics", "active": True},
            {"name": "Signal optimization", "detail": "Local adaptive signal and emergency-preemption simulation", "active": True},
            {"name": "Safety portal", "detail": "Local citizen reports and SOS records; no dispatch integration", "active": True},
            {"name": "Evidence ledger", "detail": "Local SHA-256 linked records; not a distributed blockchain", "active": True},
        ],
        "system_summary": {
            "stream_mode": (
                "simulator"
                if pipeline_grabber is not None and not pipeline_grabber.has_source
                else "configured_source"
            ),
            "video_source": _video_source_mode(),
            "adaptive_signal": smart_signal.adaptive_mode,
            "hotlist_status": "local_demo_data",
            "weather_engine": "frame_heuristic",
        },
        "external_integrations": {
            "government_registry": "not_connected_local_demo_data",
            "e_challan_dispatch": ap_rto_gateway.dispatch_status,
            "emergency_services": "not_connected",
        },
    }


register(app, lambda: pipeline_engine, advanced_features)


@app.get("/api/health")
async def api_health():
    return JSONResponse(await asyncio.to_thread(_database_health_check))


@app.get("/api/auth/session")
async def api_auth_session(request: Request):
    role = getattr(request.state, "authenticated_role", None)
    if role is None:
        raise HTTPException(status_code=401, detail="A valid access token is required.")
    return JSONResponse({"authenticated": True, "role": role})


@app.get("/api/system/overview")
def api_system_overview():
    return JSONResponse(_system_overview())


@app.get("/api/detections")
async def api_detections():
    if pipeline_engine is None:
        raise HTTPException(status_code=503, detail="Detection pipeline is not initialized.")
    _, telemetry = pipeline_engine.get_latest_frame_and_telemetry()
    return JSONResponse({
        "model": telemetry.get("detection_model", os.path.basename(MODEL_PATH)),
        "counts": telemetry.get("object_counts", {}),
        "parking": telemetry.get("parking", {}),
        "scene_model": telemetry.get("scene_model"),
        "supported_labels": telemetry.get("supported_labels", []),
        "all_objects": telemetry.get("all_objects", True),
        "detections": telemetry.get("detections", []),
    })


@api_interface_app.get("/", response_class=HTMLResponse)
async def api_interface():
    return build_api_interface_page(
        app.openapi(), DASHBOARD_API_URL, DASHBOARD_UI_URL,
        local_demo_no_auth=LOCAL_DEMO_NO_AUTH,
    )


@app.get("/api-interface", include_in_schema=False)
async def api_interface_redirect():
    return RedirectResponse(DASHBOARD_API_INTERFACE_URL)


@dashboard_app.get("/", response_class=HTMLResponse)
async def index():
    return build_dashboard_page(
        DASHBOARD_API_URL, DASHBOARD_API_INTERFACE_URL,
        local_demo_no_auth=LOCAL_DEMO_NO_AUTH,
    )


# ===========================================================================
# 19. Endpoints, WebRTC Signaling & Integrated APIs
# ===========================================================================

class VideoOffer(BaseModel):
    sdp: str = Field(min_length=1)
    type: Literal["offer"]


@app.post("/offer")
async def offer(params: VideoOffer, request: Request):
    if master_track is None:
        raise HTTPException(status_code=503, detail="WebRTC master track not initialized")

    client_offer = RTCSessionDescription(sdp=params.sdp, type=params.type)
    pc = RTCPeerConnection()
    session = getattr(request.state, "session", None)

    @pc.on("datachannel")
    def on_datachannel(channel):
        @channel.on("message")
        def on_message(msg):
            if session and not accounts.identity(session):
                return
            try:
                apply_settings(json.loads(msg))
            except (TypeError, ValueError):
                channel.send(json.dumps({"error": "Invalid telemetry settings."}))

    @pc.on("connectionstatechange")
    async def on_connectionstatechange():
        if pc.connectionState in ["failed", "closed"]:
            peer_connections.discard(pc)
            if getattr(pc, "session_watcher", None) and pc.session_watcher is not asyncio.current_task():
                pc.session_watcher.cancel()
            if pc.connectionState != "closed":
                await pc.close()

    try:
        peer_connections.add(pc)
        pc.addTrack(relay.subscribe(master_track))
        await pc.setRemoteDescription(client_offer)
        answer = await pc.createAnswer()
        await pc.setLocalDescription(answer)
        if session:
            async def watch_session():
                while pc in peer_connections:
                    await asyncio.sleep(5)
                    if not await asyncio.to_thread(accounts.identity, session):
                        peer_connections.discard(pc)
                        await pc.close()
                        break
            pc.session_watcher = asyncio.create_task(watch_session())
        return {"sdp": pc.localDescription.sdp, "type": pc.localDescription.type}
    except BaseException as exc:
        peer_connections.discard(pc)
        await pc.close()
        if isinstance(exc, ValueError):
            raise HTTPException(status_code=400, detail="Invalid WebRTC offer.") from exc
        raise


@app.get("/api/vahan_lookup")
async def api_vahan_lookup(query: str):
    records = await asyncio.to_thread(vahan_db.search_records, query)
    return JSONResponse({"status": "found" if records else "not_found", "results": records})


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
                    raise HTTPException(413, f"{label} uploads are limited to {limit // (1024 * 1024)} MB.")
                destination.write(chunk)
            if not total:
                raise HTTPException(400, f"The uploaded {label.lower()} is empty.")
        yield
    except Exception:
        os.remove(path)
        raise


@app.post("/api/upload_video")
def api_upload_video(file: UploadFile):
    extension = os.path.splitext(file.filename or "")[1].lower()
    content_type = (file.content_type or "").lower()
    if extension not in ALLOWED_VIDEO_EXTENSIONS:
        raise HTTPException(status_code=415, detail="Upload a supported MP4, AVI, MOV, or MKV video.")
    if content_type and content_type not in ALLOWED_VIDEO_CONTENT_TYPES:
        raise HTTPException(status_code=415, detail="The uploaded file must have a supported video content type.")

    file_name = f"{uuid.uuid4().hex}{extension}"
    file_location = os.path.join(VIDEO_UPLOAD_DIR, file_name)
    with _stored_upload(file, file_location, MAX_VIDEO_UPLOAD_BYTES, "Video"):
        capture = cv2.VideoCapture(file_location)
        try:
            width = capture.get(cv2.CAP_PROP_FRAME_WIDTH)
            height = capture.get(cv2.CAP_PROP_FRAME_HEIGHT)
            if (
                not capture.isOpened()
                or not math.isfinite(width)
                or not math.isfinite(height)
                or width <= 0
                or height <= 0
                or width > 8192
                or height > 8192
            ):
                raise HTTPException(status_code=415, detail="The uploaded file is not a supported video.")
            decoded, _ = capture.read()
            if not decoded:
                raise HTTPException(status_code=415, detail="The uploaded video contains no decodable frames.")
        finally:
            capture.release()

        if pipeline_grabber is not None:
            pipeline_grabber.switch_source(file_location)
    return JSONResponse({"status": "ok", "filename": file_name, "video_source": _video_source_mode()})


@app.post("/api/switch_source")
async def api_switch_source(source: Literal["0", "sim", "synthetic_sim"]):
    if pipeline_grabber is not None:
        src = 0 if source == "0" else "synthetic_sim"
        await asyncio.to_thread(pipeline_grabber.switch_source, src)
    return JSONResponse({"status": "ok", "source": source, "video_source": _video_source_mode()})


@app.get("/api/view_snapshot")
def view_snapshot(file: str):
    clean_filename = os.path.basename(file)
    file_path = os.path.join(EVIDENCE_DIR, clean_filename)
    if os.path.exists(file_path):
        image = cv2.imread(file_path)
        if image is None:
            raise HTTPException(status_code=500, detail="Evidence image could not be decoded.")

        cv2_data = getattr(cv2, "data", None)
        cascade_directory = getattr(cv2_data, "haarcascades", None)
        cascade_constructor = getattr(cv2, "CascadeClassifier", None)
        cascade_path = (
            os.path.join(cascade_directory, "haarcascade_frontalface_default.xml")
            if cascade_directory
            else ""
        )
        if callable(cascade_constructor) and cascade_path and os.path.isfile(cascade_path):
            face_cascade = cascade_constructor(cascade_path)
            detect_faces = getattr(face_cascade, "detectMultiScale", None)
            if callable(detect_faces):
                gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
                faces: Any = detect_faces(gray, 1.1, 5, minSize=(24, 24))
                for x, y, w, h in faces:
                    region = image[y:y + h, x:x + w]
                    if region.size:
                        image[y:y + h, x:x + w] = cv2.GaussianBlur(region, (51, 51), 30)
            else:
                image = cv2.GaussianBlur(image, (51, 51), 30)
        else:
            image = cv2.GaussianBlur(image, (51, 51), 30)

        success, encoded = cv2.imencode(".jpg", image)
        if not success:
            raise HTTPException(status_code=500, detail="Evidence image could not be encoded.")
        advanced_features.log_evidence_access(clean_filename, "authenticated", "view")
        return Response(
            content=encoded.tobytes(),
            media_type="image/jpeg",
            headers={"Cache-Control": "no-store"},
        )
    return Response(content="Evidence file not found", status_code=404)


@app.get("/api/export_violations")
def export_violations():
    csv_file = CSV_LOG_FILE
    if os.path.exists(csv_file):
        return FileResponse(csv_file, media_type="text/csv", filename="Traffic_Violations_Report.csv")
    return Response(content="No violations logged yet", status_code=404)


@app.post("/api/traffic_signal/override")
async def api_signal_override(phase: str):
    phase = phase.strip().upper()
    if phase not in {"RED", "YELLOW", "GREEN"}:
        raise HTTPException(422, "Phase must be RED, YELLOW or GREEN.")
    smart_signal.set_mode(adaptive=False, manual_phase=phase)
    return JSONResponse({"status": "ok", "phase": phase, "mode": "MANUAL"})


@app.post("/api/traffic_signal/adaptive_toggle")
async def api_signal_adaptive_toggle():
    smart_signal.set_mode(adaptive=True)
    return JSONResponse({"status": "ok", "mode": "ADAPTIVE_AUTOMATIC"})


@app.get("/api/blockchain/ledger")
async def api_blockchain_ledger():
    def read_ledger():
        blocks = blockchain_ledger.get_latest_blocks(limit=25)
        valid, msg, count = blockchain_ledger.verify_chain_integrity()
        return {"verified": valid, "status": msg, "total_blocks": count, "blocks": blocks}

    return JSONResponse(await asyncio.to_thread(read_ledger))


class HazardReport(BaseModel):
    report_type: str = "HAZARD"
    location: str = "Highway Corridor"
    description: str = "Citizen Observation"
    plate_number: str | None = None
    contact_phone: str | None = None


@app.post("/api/citizen/report_hazard")
async def api_citizen_report(data: HazardReport):
    rep = await asyncio.to_thread(
        citizen_portal.create_report,
        r_type=data.report_type,
        location=data.location,
        desc=data.description,
        plate=data.plate_number,
        phone=data.contact_phone,
    )
    return JSONResponse({"status": "recorded", "report": rep})


class SosAlert(BaseModel):
    location: str = "Live Geo GPS"
    details: str = "Citizen SOS Triggered"


@app.post("/api/citizen/sos_alert")
async def api_citizen_sos(data: SosAlert):
    sos_res = await asyncio.to_thread(citizen_portal.trigger_sos, **data.model_dump())
    return JSONResponse(sos_res)


@app.get("/api/citizen/list_reports")
async def api_citizen_list_reports():
    reports = await asyncio.to_thread(citizen_portal.get_recent_reports, limit=20)
    return JSONResponse({"reports": reports})


# --- Feature Extension Endpoints ---

@app.get("/api/hsrp_check")
async def api_hsrp_check(plate: str):
    result = hsrp_engine.audit_plate_format(plate)
    return JSONResponse(result)


@app.post("/api/vehicle/validate")
async def api_vehicle_validate(request: Request):
    try:
        data = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise HTTPException(status_code=400, detail="Request body must be valid JSON.") from error
    if not isinstance(data, dict):
        raise HTTPException(status_code=400, detail="Request body must be a JSON object.")

    plate = data.get("plate")
    driver_name = data.get("driver_name")
    if not isinstance(plate, str) or not isinstance(driver_name, str):
        raise HTTPException(
            status_code=400,
            detail="Both plate and driver_name must be provided as text.",
        )

    return JSONResponse({
        "registration": hsrp_engine.audit_plate_format(plate),
        "driver_name": validate_driver_name(driver_name),
        "identity_verified": False,
    })


class CorridorRequest(BaseModel):
    emergency_type: str = "AMBULANCE"
    vehicle_id: str | None = None


@app.post("/api/green_corridor/trigger")
async def api_trigger_green_corridor(data: CorridorRequest):
    res = evpp_engine.trigger_green_corridor(**data.model_dump())
    return JSONResponse(res)


@app.post("/api/green_corridor/cancel")
async def api_cancel_green_corridor():
    res = evpp_engine.cancel_green_corridor()
    return JSONResponse(res)


@app.get("/api/green_corridor/status")
async def api_green_corridor_status():
    return JSONResponse(evpp_engine.evaluate_cycle())


@app.get("/api/weather_advisory")
async def api_weather_advisory():
    return JSONResponse({
        "visibility_pct": weather_engine.current_visibility_pct,
        "condition": weather_engine.weather_condition,
        "advisory_speed_kmh": weather_engine.advisory_speed_kmh
    })


@app.get("/api/carbon_audit")
async def api_carbon_audit():
    return JSONResponse(emission_auditor.get_corridor_emission_summary())


# --- Advanced Feature Suite ---

@app.get("/api/assistant")
async def api_voice_assistant(question: str = ""):
    return JSONResponse(advanced_features.assistant_answer(question))


@app.get("/api/violation/explanation")
async def api_violation_explanation(
    violation_type: str,
    plate: str = "",
    confidence: float = 0.0,
):
    return JSONResponse(
        advanced_features.explain_violation(
            violation_type=violation_type,
            plate=plate,
            confidence=confidence,
        )
    )


class DuplicateCheck(BaseModel):
    model_config = {"str_strip_whitespace": True}
    plate: str = Field(min_length=1)
    violation_type: str = Field(min_length=1)
    challan_no: str = ""
    window_minutes: int = Field(default=10, gt=0)


@app.post("/api/violations/duplicate_check")
def api_duplicate_violation(data: DuplicateCheck):
    return JSONResponse(advanced_features.is_duplicate(**data.model_dump()))


@app.post("/api/challans/offline_queue")
def api_queue_offline_challan(data: dict[str, Any]):
    return JSONResponse(advanced_features.enqueue_offline_challan(data))


@app.get("/api/challans/offline_queue")
def api_list_offline_challans():
    return JSONResponse({"items": advanced_features.list_offline_queue()})


@app.post("/api/challans/offline_queue/sync")
def api_sync_offline_challans():
    return JSONResponse(advanced_features.sync_offline_queue())


class Appeal(BaseModel):
    model_config = {"str_strip_whitespace": True}
    challan_no: str = Field(min_length=1)
    plate: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    evidence_path: str | None = None


@app.post("/api/appeals")
def api_submit_appeal(data: Appeal):
    return JSONResponse(advanced_features.submit_appeal(**data.model_dump()))


@app.post("/api/appeals/upload_evidence")
def api_upload_appeal_evidence(file: UploadFile):
    if not file.filename:
        raise HTTPException(status_code=400, detail="A filename is required.")
    extension = os.path.splitext(file.filename)[1].lower()
    if extension not in ALLOWED_IMAGE_CONTENT_TYPES:
        raise HTTPException(status_code=415, detail="Appeal evidence must be JPG or PNG.")
    if (file.content_type or "").lower() not in ALLOWED_IMAGE_CONTENT_TYPES[extension]:
        raise HTTPException(status_code=415, detail="The evidence content type must match its image format.")
    file_name = f"{uuid.uuid4().hex}{extension}"
    file_location = os.path.join(CITIZEN_UPLOAD_DIR, file_name)
    with _stored_upload(file, file_location, MAX_APPEAL_EVIDENCE_BYTES, "Evidence"):
        expected = "PNG" if extension == ".png" else "JPEG"
        try:
            with Image.open(file_location, formats=[expected]) as image:
                if max(image.size) > 8192:
                    raise HTTPException(415, "Evidence image dimensions must not exceed 8192 by 8192.")
                image.load()
        except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as error:
            raise HTTPException(415, f"Evidence must be a valid {expected} image.") from error
    return JSONResponse({"status": "uploaded", "evidence_path": file_location})


@app.get("/api/appeals")
def api_list_appeals():
    return JSONResponse({"appeals": advanced_features.list_appeals()})


class AppealReview(BaseModel):
    status: str
    note: str = ""


@app.post("/api/appeals/{appeal_id}/review")
def api_review_appeal(appeal_id: str, data: AppealReview):
    try:
        result = advanced_features.review_appeal(appeal_id, data.status, data.note)
    except (ValueError, KeyError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return JSONResponse(result)


@app.get("/api/risk_summary")
def api_risk_summary():
    rows = None
    try:
        if DATABASE_URL:
            with closing(_connect_database("traffic_registry.db")) as connection:
                cursor = connection.cursor()
                cursor.execute("SELECT statutory_section FROM traffic_violations")
                rows = [{"Statutory_Section": row[0]} for row in cursor.fetchall()]
        else:
            with open(CSV_LOG_FILE, newline="", encoding="utf-8-sig") as source:
                reader = csv.DictReader(source)
                if "Statutory_Section" in (reader.fieldnames or []):
                    rows = [{"Statutory_Section": row["Statutory_Section"]} for row in reader]
    except (OSError, csv.Error, UnicodeError, pg8000.dbapi.Error):
        pass  # A missing input is reported separately from a measured zero.
    engine = pipeline_engine
    vehicle_count = engine.latest_vehicle_count() if engine is not None else None
    return advanced_features.risk_summary(rows, vehicle_count)


@dashboard_app.get("/pilot/source/{source}")
def pilot_source(source: str):
    if source == "notes":
        return Response(pilot_assistant.pilot_notes(), media_type="text/plain")
    files = {"frame": "missed-autorickshaw.jpg", "metrics": "comparison.json"}
    if source not in files or not (pilot_assistant.REPORT / files[source]).is_file():
        raise HTTPException(404, "Pilot source unavailable")
    return FileResponse(pilot_assistant.REPORT / files[source])


class PilotQuestion(BaseModel):
    example_id: str = Field(min_length=1, max_length=200)
    question: str = Field(min_length=1, max_length=600)


@app.post("/api/pilot/ask")
def ask_pilot(body: PilotQuestion):
    if not body.question.strip():
        raise HTTPException(422, "Enter a question about the pilot.")
    try:
        return pilot_assistant.answer(body.example_id, body.question.strip())
    except KeyError as exc:
        if exc.args == ("Unknown pilot example",):
            raise HTTPException(404, "Unknown pilot example") from exc
        raise HTTPException(503, "Pilot results unavailable") from exc
    except (OSError, ValueError, IndexError, StopIteration) as exc:
        raise HTTPException(503, "Pilot evidence unavailable") from exc


class ModelQualityReview(BaseModel):
    actual: str
    predicted: str
    camera: str = "default"
    lighting: str = "unknown"
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)


@app.post("/api/model_quality")
def api_record_model_quality(review: ModelQualityReview):
    try:
        return advanced_features.record_model_quality(**review.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/model_quality")
def api_model_quality_summary():
    return JSONResponse(advanced_features.model_quality_summary())


@app.get("/api/privacy/evidence_access")
def api_evidence_access_log():
    return JSONResponse({"accesses": advanced_features.evidence_accesses()})


def run():
    global DASHBOARD_API_URL, DASHBOARD_UI_URL, DASHBOARD_API_INTERFACE_URL
    global VIDEO_SRC, MODEL_PATH, LOCAL_DEMO_NO_AUTH
    parser = argparse.ArgumentParser(
        description="Real-Time Multi-Hazard Traffic Surveillance and Automated e-Challan System using Edge YOLO and WebRTC",
        epilog=(
            "Set DATABASE_URL in the local .env file to use PostgreSQL. SQLite is used "
            "when it is unset. Configure DASHBOARD_API_URL, DASHBOARD_API_INTERFACE_URL, "
            "and DASHBOARD_ORIGINS when the API and web pages are accessed from different hosts."
        ))
    parser.add_argument("--source", type=str, default="0",
                        help="Video source: camera index (0), RTSP URL, or file path")
    parser.add_argument("--model", type=str, default=None, help="YOLO26 .pt checkpoint or end-to-end .onnx model path")
    parser.add_argument("--host", type=str, default="127.0.0.1", help="Host IP address")
    parser.add_argument("--port", type=int, default=8000, help="REST API port")
    parser.add_argument("--dashboard-port", type=int, default=8080, help="Dashboard web port")
    parser.add_argument("--api-interface-port", type=int, default=8081, help="API Explorer web port")
    parser.add_argument(
        "--local-demo-no-auth",
        action="store_true",
        help="Disable API tokens for a local-only demo; requires a loopback --host.",
    )
    parser.add_argument("--env", type=str, default="SANDBOX", choices=["SANDBOX", "PRODUCTION"],
                        help="RTO Server Environment")
    args = parser.parse_args()

    if not DASHBOARD_API_URL:
        DASHBOARD_API_URL = f"http://127.0.0.1:{args.port}"
    if "DASHBOARD_UI_URL" not in os.environ:
        DASHBOARD_UI_URL = f"http://127.0.0.1:{args.dashboard_port}"
    if "DASHBOARD_API_INTERFACE_URL" not in os.environ:
        DASHBOARD_API_INTERFACE_URL = f"http://127.0.0.1:{args.api_interface_port}"
    if DASHBOARD_UI_URL not in DASHBOARD_ORIGINS:
        DASHBOARD_ORIGINS.append(DASHBOARD_UI_URL)
    if DASHBOARD_API_INTERFACE_URL not in DASHBOARD_ORIGINS:
        DASHBOARD_ORIGINS.append(DASHBOARD_API_INTERFACE_URL)
    if len({args.port, args.dashboard_port, args.api_interface_port}) != 3:
        parser.error("--port, --dashboard-port, and --api-interface-port must all be different.")
    if args.local_demo_no_auth and not is_loopback_host(args.host):
        parser.error("--local-demo-no-auth requires --host to be localhost or a loopback IP.")

    VIDEO_SRC = int(args.source) if args.source.isdigit() else args.source
    if not args.model:
        from pathlib import Path
        registry = Path(PROJECT_ROOT, "data/private/model.json")
        args.model = MODEL_PATH
        if registry.exists():
            active = json.loads(registry.read_text())["active"]
            if hashlib.sha256(Path(active["path"]).read_bytes()).hexdigest() != active["sha256"]:
                parser.error("Selected model checksum mismatch. Specify --model explicitly.")
            args.model = active["path"]
    MODEL_PATH = args.model if os.path.isabs(args.model) else _project_path(args.model)
    LOCAL_DEMO_NO_AUTH = args.local_demo_no_auth
    ap_rto_gateway.env = args.env
    ap_rto_gateway.dispatch_status = (
        "sandbox_simulation" if args.env == "SANDBOX" else "configuration_required"
    )

    print("\n" + "=" * 85)
    print(" REAL-TIME MULTI-HAZARD TRAFFIC SURVEILLANCE AND AUTOMATED E-CHALLAN SYSTEM")
    print(f" Web Dashboard:     {DASHBOARD_UI_URL}")
    print(f" API Explorer:      {DASHBOARD_API_INTERFACE_URL}")
    print(f" REST API:          {DASHBOARD_API_URL} (docs: {DASHBOARD_API_URL}/docs)")
    print(
        " API access:        "
        + ("UNAUTHENTICATED LOCAL-ONLY DEMO" if LOCAL_DEMO_NO_AUTH else "bearer tokens required")
    )
    print(
        f" Environment:       {args.env} (RTO dispatch: "
        f"{ap_rto_gateway.dispatch_status.replace('_', ' ')})"
    )
    database_location = (
        "DATABASE_URL" if DATABASE_URL else os.path.abspath(SQLITE_DATABASE_DIR or ".")
    )
    print(f" Database:          {_database_backend().upper()} ({database_location})")
    print(" Hash-Linked Ledger: ACTIVE (local SHA-256 chain; not distributed blockchain)")
    print(" Smart Signals:     ADAPTIVE (Density-Based Green Timing & Preemption)")
    print(" Accident Predict:  LOCAL HEURISTIC DEMO (NOT VALIDATED)")
    print(" Citizen Portal:    LOCAL REPORT/SOS RECORDS (NO EXTERNAL DISPATCH)")
    print(" Green Corridor:    LOCAL PREEMPTION SIMULATION (NO PHYSICAL SIGNALS)")
    print(" Weather Engine:    FRAME-BASED VISIBILITY HEURISTIC")
    print(" Carbon Audit:      LOCAL EMISSION ESTIMATE")
    print(" HSRP Audit:        LOCAL PLATE-FORMAT CHECK ONLY")
    print(" Hazard Heuristic:  UNVALIDATED LOCAL DEMO (NOT FOR ENFORCEMENT)")
    print("=" * 85 + "\n")
    servers = []
    try:
        servers.append(_start_auxiliary_server(dashboard_app, "Dashboard", args.host, args.dashboard_port))
        servers.append(_start_auxiliary_server(api_interface_app, "API Explorer", args.host, args.api_interface_port))
        uvicorn.run(app, host=args.host, port=args.port)
    finally:
        for server, thread in servers:
            server.should_exit = True
            thread.join(timeout=5)


if __name__ == "__main__":
    run()
