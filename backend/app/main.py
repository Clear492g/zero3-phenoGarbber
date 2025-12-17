import asyncio
import json
import os
from pathlib import Path
from typing import Dict, Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from .cameras.ms602 import MultiSpectralManager
from .cameras.thermal import ThermalCamera
from .config import load_config, save_config
from .save import save_all
from .utils import frame_to_base64
from .weather import WeatherStation

# Resolve frontend path (../frontend relative to this file)
ROOT_DIR = Path(__file__).resolve().parents[2]
FRONTEND_DIR = ROOT_DIR / "frontend"

app = FastAPI(title="OrangePi H618 Thermal + MS602 WebStreamer")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

thermal_cam = ThermalCamera()
ms_manager = MultiSpectralManager()
weather = WeatherStation()
auto_save_interval_ms: int = 0
auto_save_enabled: bool = False
auto_save_task: Optional[asyncio.Task] = None


def _base_capture_dir() -> Path:
    base_dir = ROOT_DIR / "captures"
    os.makedirs(base_dir, exist_ok=True)
    return base_dir


async def _auto_save_loop(interval_ms: int) -> None:
    while True:
        await asyncio.sleep(interval_ms / 1000.0)
        try:
            save_all(_base_capture_dir(), thermal_cam, ms_manager, weather.get_latest())
        except Exception:
            continue


def _restart_auto_save(interval_ms: int, enabled: bool) -> None:
    global auto_save_task, auto_save_interval_ms, auto_save_enabled
    if auto_save_task and not auto_save_task.done():
        auto_save_task.cancel()
    auto_save_task = None
    auto_save_interval_ms = interval_ms
    auto_save_enabled = enabled and interval_ms > 0
    if auto_save_enabled:
        auto_save_task = asyncio.create_task(_auto_save_loop(interval_ms))


@app.on_event("startup")
async def on_startup() -> None:
    cfg = load_config()
    interval_ms = max(0, int(cfg.get("interval_ms", 0)))
    enabled = bool(cfg.get("enabled", False))
    thermal_cam.start()
    ms_manager.start()
    weather.start()
    _restart_auto_save(interval_ms, enabled)


@app.on_event("shutdown")
async def on_shutdown() -> None:
    if auto_save_task and not auto_save_task.done():
        auto_save_task.cancel()
    thermal_cam.stop()
    ms_manager.stop()
    weather.stop()


@app.get("/api/status")
async def status() -> Dict[str, str]:
    return {
        "thermal": thermal_cam.status(),
        "multispec": ms_manager.status(),
    }


@app.get("/api/auto_save")
async def get_auto_save() -> Dict[str, int | bool]:
    return {"interval_ms": auto_save_interval_ms, "enabled": auto_save_enabled}


@app.post("/api/auto_save")
async def set_auto_save(request: Request) -> Dict[str, int | bool]:
    body = await request.json()
    if "interval_ms" not in body:
        raise HTTPException(status_code=400, detail="interval_ms required")
    try:
        interval_ms = int(body.get("interval_ms", 0))
    except ValueError:
        raise HTTPException(status_code=400, detail="interval_ms must be int")
    interval_ms = max(0, interval_ms)
    save_config({"interval_ms": interval_ms, "enabled": auto_save_enabled})
    _restart_auto_save(interval_ms, auto_save_enabled)
    return {"interval_ms": interval_ms, "enabled": auto_save_enabled}


@app.post("/api/auto_save/start")
async def start_auto_save() -> Dict[str, int | bool]:
    if auto_save_interval_ms <= 0:
        raise HTTPException(status_code=400, detail="Set interval_ms > 0 first")
    save_config({"interval_ms": auto_save_interval_ms, "enabled": True})
    _restart_auto_save(auto_save_interval_ms, True)
    return {"interval_ms": auto_save_interval_ms, "enabled": True}


@app.post("/api/auto_save/stop")
async def stop_auto_save() -> Dict[str, int | bool]:
    save_config({"interval_ms": auto_save_interval_ms, "enabled": False})
    _restart_auto_save(auto_save_interval_ms, False)
    return {"interval_ms": auto_save_interval_ms, "enabled": False}


@app.get("/api/weather")
async def get_weather() -> Dict[str, object]:
    data = weather.get_latest()
    return {"connected": data is not None, "data": data or {}}


@app.post("/api/save")
async def save_snapshot() -> Dict[str, str]:
    saved = save_all(_base_capture_dir(), thermal_cam, ms_manager, weather.get_latest())
    return {k: v or "" for k, v in saved.items()}


@app.websocket("/ws/thermal")
async def ws_thermal(websocket: WebSocket) -> None:
    await websocket.accept()
    try:
        while True:
            frame = thermal_cam.get_latest_frame()
            if frame is not None:
                payload = {
                    "channel": "thermal",
                    "mime": "image/jpeg",
                    "data": frame_to_base64(frame),
                }
                await websocket.send_text(json.dumps(payload))
            await asyncio.sleep(0.10)
    except WebSocketDisconnect:
        return
    except Exception as exc:
        await websocket.close(code=1011, reason=str(exc))


@app.websocket("/ws/multispec")
async def ws_multispec(websocket: WebSocket) -> None:
    await websocket.accept()
    try:
        while True:
            frames = ms_manager.get_latest_frames()
            for channel, frame in frames.items():
                if frame is None:
                    continue
                payload = {
                    "channel": channel,
                    "mime": "image/jpeg",
                    "data": frame_to_base64(frame),
                }
                await websocket.send_text(json.dumps(payload))
            await asyncio.sleep(0.10)
    except WebSocketDisconnect:
        return
    except Exception as exc:
        await websocket.close(code=1011, reason=str(exc))


@app.websocket("/ws/weather")
async def ws_weather(websocket: WebSocket) -> None:
    await websocket.accept()
    try:
        while True:
            data = weather.get_latest()
            payload = {"connected": data is not None, "data": data or {}}
            await websocket.send_text(json.dumps(payload))
            await asyncio.sleep(1.0)
    except WebSocketDisconnect:
        return
    except Exception as exc:
        await websocket.close(code=1011, reason=str(exc))


if FRONTEND_DIR.exists():
    app.mount(
        "/",
        StaticFiles(directory=str(FRONTEND_DIR), html=True),
        name="frontend",
    )
else:
    @app.get("/")
    async def missing_frontend() -> HTMLResponse:
        msg = (
            "<h3>Frontend directory not found.</h3>"
            "<p>Please place the frontend build in ./frontend</p>"
        )
        return HTMLResponse(content=msg)


