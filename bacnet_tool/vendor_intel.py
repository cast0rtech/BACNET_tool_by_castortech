from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Protocol

import httpx

from .models import Device, ProtocolInfo


class SearchProvider(Protocol):
    async def search(self, query: str) -> list[dict[str, str]]: ...


class BraveSearch:
    """Uses Brave Search API; key from BRAVE_SEARCH_API_KEY."""
    def __init__(self, api_key: str | None = None):
        self.api_key = api_key or os.getenv("BRAVE_SEARCH_API_KEY")
        if not self.api_key:
            raise ValueError("Set BRAVE_SEARCH_API_KEY to enable vendor web research")

    async def search(self, query: str) -> list[dict[str, str]]:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.get("https://api.search.brave.com/res/v1/web/search",
                params={"q": query, "count": 8}, headers={"X-Subscription-Token": self.api_key, "Accept": "application/json"})
            response.raise_for_status()
            data = response.json()
        return [{"title": x.get("title", ""), "url": x.get("url", ""), "snippet": x.get("description", "")}
                for x in data.get("web", {}).get("results", [])]


class VendorIntel:
    def __init__(self, cache_path: Path, search: SearchProvider | None):
        self.cache_path, self.search = cache_path, search
        self.cache: dict[str, list[dict]] = {}
        if cache_path.exists():
            try: self.cache = json.loads(cache_path.read_text(encoding="utf-8"))
            except (OSError, ValueError): pass

    async def investigate(self, device: Device) -> dict:
        vendor = device.vendor_name or f"Vendor ID {device.vendor_id}"
        key = f"{vendor.lower()}|{(device.model_name or '').lower()}"
        if key in self.cache:
            results = self.cache[key]
        elif self.search:
            query = f'"{vendor}" {device.model_name or "building automation controller"} supported protocols BACnet Modbus SNMP MQTT OPC UA API'
            results = await self.search.search(query)
            self.cache[key] = results
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            self.cache_path.write_text(json.dumps(self.cache, indent=2), encoding="utf-8")
        else:
            results = []
        # Candidate protocols are explicitly tagged for verification against sources;
        # mention in search snippets is evidence, not a compatibility guarantee.
        catalog = {
            "BACnet/IP": ("Yes, if exposed by this device", ["UDP 47808 (default BAC0)"], ["Confirm device BACnet/IP option and network settings"]),
            "BACnet MS/TP": ("Yes, if exposed by this device", ["EIA-485; 9.6–115.2 kbit/s, vendor/config dependent"], ["Requires RS-485 trunk, baud/MAC configuration and usually a BACnet router"]),
            "BACnet/SC": ("Yes, if supported and commissioned", ["WebSocket over TLS, commonly TCP 443"], ["Requires certificates, hub/client configuration and secure commissioning"]),
            "Modbus TCP": ("Yes, if enabled and registers are mapped", ["TCP 502"], ["Enable service; obtain register map and unit ID; secure network access"]),
            "Modbus RTU": ("Yes, if enabled and registers are mapped", ["RS-485 serial"], ["Requires serial settings, slave ID and register map"]),
            "SNMP": ("Usually polling; traps are event notifications", ["UDP 161 polling; UDP 162 traps"], ["Requires SNMP version/community or credentials and MIB/OIDs"]),
            "MQTT": ("Streaming if device publishes telemetry", ["TCP 1883; TLS 8883"], ["Requires broker, topics, credentials and device-side enablement"]),
            "REST/HTTP API": ("Polling; vendor dependent", ["TCP 80/443"], ["Requires API enablement, endpoint documentation and credentials"]),
            "OPC UA": ("Subscriptions or polling", ["TCP 4840 (common default)"], ["Requires endpoint, certificates/trust and user credentials"]),
        }
        corpus = " ".join((r.get("title", "") + " " + r.get("snippet", "")) for r in results).lower()
        supported = []
        for protocol, (realtime, ports, reqs) in catalog.items():
            token = protocol.lower().replace("/", " ").replace("-", " ")
            terms = token.split()
            if (protocol.lower() in corpus or (len(terms) > 1 and all(part in corpus for part in terms))):
                supported.append({"name": protocol, "realtime_read": realtime, "transports_ports": ports,
                                  "requirements": reqs, "evidence": "Mentioned in search results; verify model-specific documentation"})
        return {"protocols": supported, "research_status": "searched" if results else "not_configured",
                "sources": [{"title": r.get("title"), "url": r.get("url"), "snippet": r.get("snippet")} for r in results]}
