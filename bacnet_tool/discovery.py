from __future__ import annotations

import asyncio
from html.parser import HTMLParser
import ipaddress
import json
import logging
import socket
from pathlib import Path

import httpx

from .models import Device

LOG = logging.getLogger(__name__)
VENDOR_URL = "https://bacnet.org/assigned-vendor-ids/"


class _VendorTableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[str]] = []
        self._row: list[str] | None = None
        self._cell: list[str] | None = None

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag == "tr": self._row = []
        elif tag in ("th", "td") and self._row is not None: self._cell = []

    def handle_data(self, data: str) -> None:
        if self._cell is not None: self._cell.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag in ("th", "td") and self._cell is not None and self._row is not None:
            self._row.append(" ".join(" ".join(self._cell).split()))
            self._cell = None
        elif tag == "tr" and self._row is not None:
            self.rows.append(self._row)
            self._row = None


class VendorRegistry:
    """ASHRAE-assigned vendor IDs as published by the BACnet Committee."""
    def __init__(self, cache_path: Path):
        self.cache_path = cache_path
        self.vendors: dict[int, str] = {}

    async def load(self, refresh: bool = False) -> None:
        if self.cache_path.exists() and not refresh:
            try:
                raw = json.loads(self.cache_path.read_text(encoding="utf-8"))
                self.vendors = {int(k): str(v) for k, v in raw["vendors"].items()}
                return
            except (OSError, ValueError, KeyError, TypeError):
                LOG.warning("Vendor cache is invalid; refreshing")
        try:
            async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
                response = await client.get(VENDOR_URL)
                response.raise_for_status()
            parser = _VendorTableParser()
            parser.feed(response.text)
            found: dict[int, str] = {}
            for cells in parser.rows:
                if len(cells) >= 2 and cells[0].strip().isdigit():
                    found[int(cells[0])] = cells[1]
            if not found:
                raise ValueError("No vendor rows found on official registry page")
            self.vendors = found
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            self.cache_path.write_text(json.dumps({"source": VENDOR_URL, "vendors": found}, indent=2), encoding="utf-8")
        except Exception as exc:
            if self.vendors:
                LOG.warning("Keeping cached vendor list: %s", exc)
            else:
                LOG.warning("Vendor registry unavailable; numeric IDs will be retained: %s", exc)

    def name(self, vendor_id: int | None) -> str | None:
        if vendor_id is None:
            return None
        return self.vendors.get(vendor_id, f"Unknown vendor ({vendor_id})")


class BacnetDiscovery:
    """BACnet/IP Who-Is discovery; supports the common unsegmented I-Am response."""
    def __init__(self, interface: str, port: int = 47808, broadcast: str | None = None,
                 timeout: float = 6.0, low_limit: int = 0, high_limit: int = 4194303):
        self.interface, self.port = interface, port
        self.broadcast, self.timeout = broadcast, timeout
        self.low_limit, self.high_limit = low_limit, high_limit

    async def scan(self) -> list[Device]:
        """Send a subnet broadcast and parse I-Am identifiers/vendor IDs.

        BACnet/IP is UDP, so bind the selected local interface and preserve the
        responder's source address and port. Standard device properties are read
        separately by BACpypes3 in the CLI.
        """
        local_ip = self.interface.split("/", 1)[0]
        try:
            # A bare IPv4 host address is /32, so there is no subnet broadcast
            # to derive. Use the limited broadcast unless CIDR was provided.
            broadcast = self.broadcast or (
                str(ipaddress.IPv4Interface(self.interface).network.broadcast_address)
                if "/" in self.interface else "255.255.255.255"
            )
        except ValueError as exc:
            raise ValueError(f"Interfaz IPv4/CIDR inválida: {self.interface}") from exc
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((local_ip, self.port))
        sock.setblocking(False)
        devices: dict[int, Device] = {}
        # BACnet/IP BVLC Original-Broadcast-NPDU, NPDU v1, unconfirmed Who-Is.
        body = bytearray((0x81, 0x0B, 0, 0, 0x01, 0x00, 0x10, 0x08))
        if self.low_limit > 0:
            body.extend((0x25, 4)); body.extend(self.low_limit.to_bytes(4, "big"))
        if self.high_limit < 4194303:
            body.extend((0x25, 4)); body.extend(self.high_limit.to_bytes(4, "big"))
        body[2:4] = len(body).to_bytes(2, "big")
        try:
            sock.sendto(body, (broadcast, self.port))
            loop = asyncio.get_running_loop()
            deadline = loop.time() + self.timeout
            while loop.time() < deadline:
                try:
                    packet, source = await asyncio.wait_for(loop.sock_recvfrom(sock, 2048), deadline - loop.time())
                except asyncio.TimeoutError:
                    break
                decoded = parse_iam(packet)
                if decoded:
                    device_id, vendor_id = decoded
                    devices[device_id] = Device(device_id=device_id, ip_address=source[0], port=source[1], vendor_id=vendor_id)
        finally:
            sock.close()
        return list(devices.values())


def parse_iam(packet: bytes) -> tuple[int, int] | None:
    """Return (device instance, vendor ID) for a BACnet/IP I-Am packet."""
    if len(packet) < 16 or packet[0] != 0x81 or packet[1] not in (0x0A, 0x0B, 0x04):
        return None
    end = min(len(packet), int.from_bytes(packet[2:4], "big"))
    pos = 10 if packet[1] == 0x04 else 4  # Forwarded-NPDU includes 6 source-address octets.
    if pos + 2 > end or packet[pos] != 1:
        return None
    control = packet[pos + 1]
    pos += 2
    if control & 0x80:
        if pos + 2 > end: return None
        pos += 2
    if control & 0x20:
        if pos + 3 > end: return None
        address_length = packet[pos + 2]
        pos += 3 + address_length + 1  # DNET, DLEN, DADR, hop count
    if control & 0x08:
        if pos + 3 > end: return None
        address_length = packet[pos + 2]
        pos += 3 + address_length  # SNET, SLEN, SADR
    # I-Am is an unconfirmed request, service choice 0x00.
    if pos + 2 > end or packet[pos] != 0x10 or packet[pos + 1] != 0x00:
        return None
    pos += 2
    device_instance = vendor_id = None
    segmentation_seen = False
    while pos < end:
        tag = packet[pos]
        pos += 1
        tag_number, context, length = tag >> 4, bool(tag & 0x08), tag & 0x07
        if tag_number == 15:
            if pos >= end: return None
            tag_number = packet[pos]; pos += 1
        if length == 5:
            if pos >= end: return None
            length = packet[pos]; pos += 1
        elif length == 6:
            if pos + 2 > end: return None
            length = int.from_bytes(packet[pos:pos + 2], "big"); pos += 2
        elif length == 7:
            return None
        if pos + length > end: return None
        value = packet[pos:pos + length]; pos += length
        # The I-Am service parameters use application tags (object ID=12,
        # unsigned=2, enumerated=9), not context tags.
        if not context and tag_number == 12 and length == 4:
            object_id = int.from_bytes(value, "big")
            if object_id >> 22 == 8: device_instance = object_id & 0x3FFFFF
        elif not context and tag_number == 9:
            segmentation_seen = True
        elif not context and tag_number == 2 and segmentation_seen and length in (1, 2, 3, 4):
            vendor_id = int.from_bytes(value, "big")
    if device_instance is None or vendor_id is None:
        return None
    return device_instance, vendor_id
