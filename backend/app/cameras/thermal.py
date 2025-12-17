import threading
import time
from typing import Dict, Optional

import cv2
import numpy as np
import pyudev


class ThermalCamera:
    """Capture thermal camera, provide preview and artifacts for saving."""

    def __init__(self) -> None:
        self.target_vid_pid = [(0x3474, 0x750e), (0x0424, 0x6000)]
        self.device_path: Optional[str] = None
        self.capture: Optional[cv2.VideoCapture] = None
        self.last_frame_jpeg: Optional[bytes] = None
        self.last_color_bgr: Optional[np.ndarray] = None
        self.last_gray: Optional[np.ndarray] = None
        self.last_matrix: Optional[np.ndarray] = None
        self.running = False
        self.thread: Optional[threading.Thread] = None

    def status(self) -> str:
        if self.capture is None:
            return "not_initialized"
        return "running" if self.running else "stopped"

    def start(self) -> None:
        if self.running:
            return
        self.device_path = self._find_device()
        if not self.device_path:
            self.running = False
            return
        self.capture = cv2.VideoCapture(self.device_path, cv2.CAP_V4L2)
        self.capture.set(cv2.CAP_PROP_CONVERT_RGB, 0)
        self.running = True
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.running = False
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=1)
        if self.capture:
            self.capture.release()
            self.capture = None

    def _find_device(self) -> Optional[str]:
        context = pyudev.Context()
        devices = context.list_devices(subsystem="video4linux")
        for device in devices:
            try:
                vid = int(device.get("ID_VENDOR_ID"), 16)
                pid = int(device.get("ID_MODEL_ID"), 16)
            except (TypeError, ValueError):
                continue
            for target_vid, target_pid in self.target_vid_pid:
                if vid == target_vid and pid == target_pid:
                    return device.device_node
        return None

    def _uyvy_to_rgb(self, uyvy: np.ndarray) -> np.ndarray:
        y = uyvy[:, 1::2]
        u = uyvy[:, ::4]
        v = uyvy[:, 2::4]
        u = np.repeat(u, 2, axis=1)
        v = np.repeat(v, 2, axis=1)
        r = y + 1.402 * (v - 128)
        g = y - 0.344136 * (u - 128) - 0.714136 * (v - 128)
        b = y + 1.772 * (u - 128)
        return np.stack((r, g, b), axis=2).astype(np.uint8)

    def _calculate_temperature_matrix(self, temp_data: np.ndarray) -> np.ndarray:
        height, raw_width = temp_data.shape
        width = raw_width // 2
        temp_bytes = temp_data.reshape((-1, 2))
        t_integers = temp_bytes[:, 0] + (temp_bytes[:, 1] * 256)
        temperature_matrix = (t_integers / 10 - 273.2).reshape((height, width))
        return temperature_matrix

    def _loop(self) -> None:
        while self.running and self.capture:
            ok, frame = self.capture.read()
            if not ok:
                time.sleep(0.02)
                continue
            try:
                data = np.reshape(frame, (512, -1))
                uyvy_data = data[:, 0:1280]
                rgb_image_raw = self._uyvy_to_rgb(uyvy_data)
                rgb_image = cv2.applyColorMap(rgb_image_raw, cv2.COLORMAP_JET)
                temperature_matrix = self._calculate_temperature_matrix(data[:, 1280:2560])

                # cache artifacts
                self.last_color_bgr = rgb_image
                self.last_gray = rgb_image_raw
                self.last_matrix = temperature_matrix

                ok, encoded = cv2.imencode(".jpg", rgb_image, [int(cv2.IMWRITE_JPEG_QUALITY), 60])
                if ok:
                    self.last_frame_jpeg = encoded.tobytes()
            except Exception:
                continue
            time.sleep(0.07)

    def get_latest_frame(self) -> Optional[bytes]:
        return self.last_frame_jpeg

    def get_artifacts(self) -> Dict[str, Optional[np.ndarray]]:
        return {
            "color": None if self.last_color_bgr is None else self.last_color_bgr.copy(),
            "gray": None if self.last_gray is None else self.last_gray.copy(),
            "matrix": None if self.last_matrix is None else self.last_matrix.copy(),
        }


