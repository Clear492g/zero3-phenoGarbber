# Orange Pi H618 Thermal + MS602 Web Streamer

FastAPI backend to stream a thermal camera (M3Lite style, UYVY) and 6-channel MS602 cameras over WebSocket for a web frontend.

## Setup (Ubuntu 20, Python 3)
```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

## Notes
- Thermal detection via pyudev with VID/PID (0x3474:0x750e fallback 0x0424:0x6000).
- MS602 detection via `v4l2-ctl --list-devices` searching names `YeRui-MS602-1..6`; maps to channels `480, 550, 660, 720, 840, rgb`.
- WebSockets: `/ws/thermal` and `/ws/multispec` push JPEG base64 frames; `/api/status` provides simple status.
- Frontend served from `../frontend` if present.
