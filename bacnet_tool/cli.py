from __future__ import annotations

import argparse
import asyncio
import json
import logging
from pathlib import Path

from .discovery import BacnetDiscovery, VendorRegistry
from .models import device_dict
from .vendor_intel import BraveSearch, VendorIntel
from .realtime_reader import BacnetReader, poll


async def run(args: argparse.Namespace) -> dict:
    cache_dir = Path(args.cache_dir).expanduser()
    registry = VendorRegistry(cache_dir / "vendor_ids.json")
    await registry.load(refresh=args.refresh_vendors)
    devices = await BacnetDiscovery(args.interface, args.port, args.broadcast, args.timeout,
                                    args.low_limit, args.high_limit).scan()
    for device in devices:
        device.vendor_name = registry.name(device.vendor_id)
    if devices:
        from bacpypes3.app import Application
        from bacpypes3.argparse import SimpleArgumentParser
        app = Application.from_args(SimpleArgumentParser().parse_args(["--address", f"{args.interface}:{args.port}"]))
        try:
            for device in devices:
                address = f"{device.ip_address}:{device.port}"
                for prop, attr in (("objectName", "object_name"), ("modelName", "model_name"),
                                   ("firmwareRevision", "firmware_version"), ("description", "description")):
                    try:
                        value = await asyncio.wait_for(app.read_property(address, f"device,{device.device_id}", prop), args.read_timeout)
                        setattr(device, attr, str(value))
                    except Exception as exc:
                        logging.debug("%s read failed for device %s: %s", prop, device.device_id, exc)
        finally:
            app.close()
    if args.watch and devices:
        from bacpypes3.app import Application
        from bacpypes3.argparse import SimpleArgumentParser
        if not args.points:
            raise ValueError("--watch requires --points points.json with device IDs mapped to object type/instance pairs")
        inventory = json.loads(Path(args.points).read_text(encoding="utf-8"))
        for device in devices:
            device.points = [(str(p["type"]), int(p["instance"])) for p in inventory.get(str(device.device_id), [])]
        app = Application.from_args(SimpleArgumentParser().parse_args(["--address", f"{args.interface}:{args.port}"]))
        reader = BacnetReader(app, timeout=args.read_timeout)
        try:
            async for state in poll(devices, reader, args.interval, args.concurrency, args.retries):
                print(json.dumps({"type": "state", **state.__dict__}, ensure_ascii=False, default=str), flush=True)
        finally:
            app.close()
        return {}
    try:
        search = BraveSearch() if args.vendor_intel else None
    except ValueError as exc:
        logging.warning("Vendor research skipped: %s", exc)
        search = None
    intel = VendorIntel(cache_dir / "vendor_intel.json", search)
    enriched = []
    for device in devices:
        item = device_dict(device)
        item["vendor_intel"] = await intel.investigate(device) if args.vendor_intel else None
        enriched.append(item)
    return {"generated_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
            "transport": {"name": "BACnet/IP", "port": args.port}, "device_count": len(enriched), "devices": enriched,
            "notes": ["Protocol search results are leads; verify exact model support in vendor documentation.",
                      "State polling requires a configured point inventory; use --watch in an integration that supplies points."]}


def main() -> None:
    parser = argparse.ArgumentParser(description="Discover BACnet/IP devices and research vendor protocols")
    parser.add_argument("--interface", required=True, help="Local IPv4 address or CIDR, e.g. 192.168.1.20/24")
    parser.add_argument("--broadcast", help="Override broadcast address, e.g. 192.168.1.255")
    parser.add_argument("--port", type=int, default=47808)
    parser.add_argument("--timeout", type=float, default=6.0)
    parser.add_argument("--low-limit", type=int, default=0)
    parser.add_argument("--high-limit", type=int, default=4194303)
    parser.add_argument("--cache-dir", default="~/.cache/bacnet-tool")
    parser.add_argument("--refresh-vendors", action="store_true")
    parser.add_argument("--vendor-intel", action="store_true", help="Search vendor/model protocols (requires BRAVE_SEARCH_API_KEY)")
    parser.add_argument("--watch", action="store_true", help="Continuously poll configured points and emit JSON Lines")
    parser.add_argument("--points", help="Point inventory JSON: {\"1234\":[{\"type\":\"analogInput\",\"instance\":0}]}")
    parser.add_argument("--interval", type=float, default=10.0)
    parser.add_argument("--read-timeout", type=float, default=3.0)
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--retries", type=int, default=1)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        print(json.dumps(asyncio.run(run(args)), indent=2, ensure_ascii=False, default=str))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
