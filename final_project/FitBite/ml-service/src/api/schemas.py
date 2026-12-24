from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field


class CameraConfig(BaseModel):
    source: str = "webcam"                 # webcam | phone
    width: Optional[int] = None
    height: Optional[int] = None
    fps: Optional[float] = None
    view: str = "side"


class CreateSessionRequest(BaseModel):
    exercise: str = "biceps_curl"
    camera: CameraConfig = Field(default_factory=CameraConfig)


class FrameMessage(BaseModel):
    """Client -> server. timestamp is a monotonic client clock in MILLISECONDS."""
    type: str = "frame"
    frame_id: int
    timestamp: float
    image: Optional[str] = None            # base64 JPEG/PNG (normal path; pose runs on the server)
    landmarks: Optional[list[list[float]]] = None   # 33 x [x, y, visibility]; only if api.allow_client_landmarks
    aspect: Optional[float] = None


class StartMessage(BaseModel):
    type: str = "start"
    protocol_version: str = "1.0"
    exercise: str = "biceps_curl"
    camera: CameraConfig = Field(default_factory=CameraConfig)


def error_message(code: str, detail: str, **extra: Any) -> dict:
    return {"type": "error", "code": code, "detail": detail, **extra}
