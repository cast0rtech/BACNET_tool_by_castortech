from __future__ import annotations

import asyncio
import logging
import threading
from typing import Any, Protocol

from .models import Device, PointState

LOG = logging.getLogger(__name__)


class ProtocolReader(Protocol):
    async def read(self, device: Device, object_type: str, instance: int) -> PointState: ...


class BacnetReader:
    def __init__(self, app: Any, timeout: float = 3.0):
        self.app, self.timeout = app, timeout

    async def read(self, device: Device, object_type: str, instance: int) -> PointState:
        state = PointState(device.device_id, object_type, instance)
        address = f"{device.ip_address}:{device.port}"
        try:
            value = await asyncio.wait_for(self.app.read_property(address, f"{object_type},{instance}", "presentValue"), self.timeout)
            state.present_value, state.online, state.quality = value, True, "good"
            try:
                reliability = await asyncio.wait_for(self.app.read_property(address, f"{object_type},{instance}", "reliability"), self.timeout)
                state.reliability = str(reliability)
            except Exception: pass
        except asyncio.TimeoutError:
            state.error, state.quality = "timeout", "stale"
        except Exception as exc:
            state.error, state.quality = str(exc), "bad"
        return state


async def poll(devices: list[Device], reader: ProtocolReader, interval: float = 10.0,
               concurrency: int = 4, retries: int = 1,
               stop_event: threading.Event | None = None):
    """Poll known objects without doing an expensive full object-list walk by default.

    Supply an explicit point inventory as (object_type, instance) pairs to avoid
    hammering legacy controllers. This generator accepts such inventories below.
    """
    semaphore = asyncio.Semaphore(max(1, concurrency))
    while True:
        cycle_started = asyncio.get_running_loop().time()
        async def one(device: Device, typ: str, inst: int) -> PointState:
            async with semaphore:
                result = await reader.read(device, typ, inst)
                for _ in range(retries):
                    if result.online: break
                    await asyncio.sleep(0.25)
                    result = await reader.read(device, typ, inst)
                return result
        pending = [one(d, t, i) for d in devices for t, i in d.points]
        for result in await asyncio.gather(*pending):
            yield result
        if stop_event and stop_event.is_set():
            return
        delay = max(0, interval - (asyncio.get_running_loop().time() - cycle_started))
        if stop_event:
            await asyncio.to_thread(stop_event.wait, delay)
        else:
            await asyncio.sleep(delay)
