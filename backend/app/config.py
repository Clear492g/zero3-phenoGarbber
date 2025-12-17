import json
from pathlib import Path
from typing import Dict, Union

CONFIG_PATH = Path(__file__).resolve().parents[2] / "auto_save_config.json"
DEFAULT_CONFIG = {"interval_ms": 0, "enabled": False}


def load_config() -> Dict[str, Union[int, bool]]:
    if CONFIG_PATH.exists():
        try:
            data = json.loads(CONFIG_PATH.read_text())
            interval = int(data.get("interval_ms", 0))
            enabled = bool(data.get("enabled", False))
            return {"interval_ms": max(0, interval), "enabled": enabled}
        except Exception:
            return DEFAULT_CONFIG.copy()
    return DEFAULT_CONFIG.copy()


def save_config(config: Dict[str, Union[int, bool]]) -> None:
    CONFIG_PATH.write_text(json.dumps(config, indent=2))
