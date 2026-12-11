from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass
class Device:
    device_id: int
    ip_address: str
    port: int = 47808
    vendor_id: int | None = None
    vendor_name: str | None = None
    model_name: str | None = None
    object_name: str | None = None
    firmware_version: str | None = None
    description: str | None = None
    points: list[tuple[str, int]] = field(default_factory=list, repr=False)


@dataclass
class ProtocolInfo:
    name: str
    realtime_read: str
    transports_ports: list[str] = field(default_factory=list)
    requirements: list[str] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)


@dataclass
class PointState:
    device_id: int
    object_type: str
    object_instance: int
    present_value: Any = None
    online: bool = False
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    quality: str = "unknown"
    reliability: str | None = None
    error: str | None = None


def device_dict(device: Device) -> dict[str, Any]:
    result = asdict(device)
    result.pop("points", None)
    return result
