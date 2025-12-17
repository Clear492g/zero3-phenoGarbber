import os
import time
from pathlib import Path
from typing import Dict, Optional

import cv2
import numpy as np

from .cameras.ms602 import MultiSpectralManager
from .cameras.thermal import ThermalCamera


def _ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def _save_png(path: Path, img: np.ndarray) -> None:
    cv2.imwrite(str(path), img)


def _save_tif(path: Path, img: np.ndarray) -> None:
    cv2.imwrite(str(path), img, [cv2.IMWRITE_TIFF_COMPRESSION, 1])


def _save_csv(path: Path, matrix: np.ndarray) -> None:
    np.savetxt(path, matrix, delimiter=",", fmt="%.3f")


def _save_weather(path: Path, weather: Dict[str, float]) -> None:
    lines = [f"{k}={v}" for k, v in weather.items()]
    path.write_text("\n".join(lines))


def save_all(base_dir: Path, thermal: ThermalCamera, ms: MultiSpectralManager, weather: Optional[Dict[str, float]] = None) -> Dict[str, Optional[str]]:
    ts = time.strftime("%Y%m%d-%H%M%S")
    out_dir = base_dir / ts
    _ensure_dir(out_dir)

    saved: Dict[str, Optional[str]] = {"thermal_color": None, "thermal_gray": None, "thermal_csv": None}

    t_art = thermal.get_artifacts()
    if t_art["color"] is not None:
        color_path = out_dir / "thermal_color.png"
        _save_png(color_path, t_art["color"])
        saved["thermal_color"] = str(color_path)
    if t_art["gray"] is not None:
        gray_path = out_dir / "thermal_gray.png"
        _save_png(gray_path, t_art["gray"])
        saved["thermal_gray"] = str(gray_path)
    if t_art["matrix"] is not None:
        csv_path = out_dir / "thermal_matrix.csv"
        _save_csv(csv_path, t_art["matrix"])
        saved["thermal_csv"] = str(csv_path)

    for ch in ["480", "550", "660", "720", "840", "rgb"]:
        frame = ms.capture_fullres(ch)
        if frame is None:
            frame = ms.get_raw_frames().get(ch)
        if frame is None:
            continue
        if ch == "rgb":
            jpg_path = out_dir / "ms602_rgb.jpg"
            cv2.imwrite(str(jpg_path), frame, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
            saved["ms602_rgb"] = str(jpg_path)
        else:
            tif_path = out_dir / f"ms602_{ch}.tif"
            _save_tif(tif_path, frame)
            saved[f"ms602_{ch}"] = str(tif_path)

    if weather:
        weather_path = out_dir / "weather.txt"
        _save_weather(weather_path, weather)
        saved["weather"] = str(weather_path)

    return saved
