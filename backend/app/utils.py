import base64
from typing import Optional


def frame_to_base64(frame_bytes: Optional[bytes]) -> str:
    """Encode raw JPEG bytes to base64 string."""
    if frame_bytes is None:
        return ""
    return base64.b64encode(frame_bytes).decode("ascii")
