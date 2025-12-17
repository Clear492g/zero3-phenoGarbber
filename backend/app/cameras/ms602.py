import platform
import subprocess
import threading
import time
from typing import Dict, Optional

import cv2

CHANNELS = ["480", "550", "660", "720", "840", "rgb"]
NAME_TO_CHANNEL = {
    "YeRui-MS602-1": "480",
    "YeRui-MS602-2": "550",
    "YeRui-MS602-3": "660",
    "YeRui-MS602-4": "720",
    "YeRui-MS602-5": "840",
    "YeRui-MS602-6": "rgb",
}


def detect_ms602_indices() -> Dict[str, Optional[int]]:
    """Map device name -> single index (first /dev/video* entry)."""
    indices: Dict[str, Optional[int]] = {ch: None for ch in CHANNELS}
    if platform.system() != "Linux":
        return indices
    try:
        output = subprocess.check_output(
            ["v4l2-ctl", "--list-devices"], universal_newlines=True
        )
    except Exception:
        return indices

    current_name = None
    for line in output.splitlines():
        if not line.startswith("\t") and line.strip():
            current_name = line.strip().split(":")[0].strip()
        elif line.startswith("\t") and current_name:
            path = line.strip()
            if not path.startswith("/dev/video"):
                continue
            channel = NAME_TO_CHANNEL.get(current_name)
            if channel and indices[channel] is None:
                try:
                    indices[channel] = int(path.replace("/dev/video", ""))
                except ValueError:
                    pass
    return indices


def release_all_uvc(indices: Dict[str, Optional[int]]) -> None:
    for idx in {v for v in indices.values() if v is not None}:
        cap = cv2.VideoCapture(idx, cv2.CAP_V4L2)
        cap.release()


class _CameraThread(threading.Thread):
    def __init__(self, idx: int, channel: str, os_type: str):
        super().__init__(daemon=True)
        self.idx = idx
        self.channel = channel
        self.os_type = os_type
        self.capture: Optional[cv2.VideoCapture] = None
        self.last_frame_jpeg: Optional[bytes] = None
        self.last_frame_raw = None
        self.running = False

    def run(self) -> None:
        api = cv2.CAP_V4L2 if self.os_type == "Linux" else cv2.CAP_ANY
        self.capture = cv2.VideoCapture(self.idx, api)
        self.capture.set(cv2.CAP_PROP_BACKLIGHT, 0)
        self.capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        self.capture.set(cv2.CAP_PROP_GAIN, 32)
        # enforce full resolution; preview will downscale copies
        full_w, full_h = ((1920, 1080) if self.channel == "rgb" else (1280, 800))
        self.capture.set(cv2.CAP_PROP_FRAME_WIDTH, full_w)
        self.capture.set(cv2.CAP_PROP_FRAME_HEIGHT, full_h)
        self.running = True
        while self.running and self.capture:
            self.capture.read()  # warmup
            ok, frame = self.capture.read()
            if not ok:
                time.sleep(0.03)
                continue
            if self.channel != "rgb":
                frame = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            self.last_frame_raw = frame
            # downscale for preview only
            h, w = frame.shape[:2]
            target_w = 800 if self.channel == "rgb" else 640
            scale = target_w / float(w)
            target_h = max(1, int(h * scale))
            preview = cv2.resize(frame, (target_w, target_h), interpolation=cv2.INTER_AREA)
            ok, encoded = cv2.imencode(".jpg", preview, [int(cv2.IMWRITE_JPEG_QUALITY), 60])
            if ok:
                self.last_frame_jpeg = encoded.tobytes()
            time.sleep(0.08)

    def stop(self) -> None:
        self.running = False
        if self.capture:
            self.capture.release()
            self.capture = None


class MultiSpectralManager:
    """Manage 6-channel MS602 capture threads."""

    def __init__(self) -> None:
        self.os_type = platform.system()
        self.indices = detect_ms602_indices()
        self.threads: Dict[str, _CameraThread] = {}

    def start(self) -> None:
        release_all_uvc(self.indices)
        for ch in CHANNELS:
            idx = self.indices.get(ch)
            if idx is None:
                continue
            cam_thread = _CameraThread(idx, ch, self.os_type)
            cam_thread.start()
            self.threads[ch] = cam_thread

    def stop(self) -> None:
        for thread in self.threads.values():
            thread.stop()
            thread.join(timeout=1)
        self.threads = {}

    def status(self) -> str:
        active = [ch for ch, th in self.threads.items() if th.running]
        return f"active_channels={active}"

    def get_latest_frames(self) -> Dict[str, Optional[bytes]]:
        frames: Dict[str, Optional[bytes]] = {ch: None for ch in CHANNELS}
        for ch, th in self.threads.items():
            frames[ch] = th.last_frame_jpeg
        return frames

    def get_raw_frames(self) -> Dict[str, Optional[object]]:
        frames: Dict[str, Optional[object]] = {ch: None for ch in CHANNELS}
        for ch, th in self.threads.items():
            frames[ch] = None if th.last_frame_raw is None else th.last_frame_raw.copy()
        return frames

    def capture_fullres(self, channel: str):
        cached = self.get_raw_frames().get(channel)
        if cached is not None:
            return cached
        idx = self.indices.get(channel)
        if idx is None:
            return None
        api = cv2.CAP_V4L2 if self.os_type == "Linux" else cv2.CAP_ANY
        cap = cv2.VideoCapture(idx, api)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1920 if channel == "rgb" else 1280)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 1080 if channel == "rgb" else 800)
        cap.read()
        ok, frame = cap.read()
        cap.release()
        if not ok:
            return None
        if channel != "rgb":
            frame = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        return frame

