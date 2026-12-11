from __future__ import annotations

import asyncio
import re
from collections.abc import Callable
from typing import Any

from .models import Device


OBJECT_MEANINGS = {
    "device": "BACnet controller identity and communication capabilities.",
    "analogInput": "Physical analog measurement, such as temperature, pressure, or flow.",
    "analogOutput": "Analog command or setpoint sent to a physical output.",
    "analogValue": "Software or calculated analog value exposed by the controller.",
    "binaryInput": "Physical two-state input, such as a contact or equipment status.",
    "binaryOutput": "Two-state command sent to a physical output.",
    "binaryValue": "Software or calculated two-state point.",
    "multiStateInput": "Physical input with one of several numbered states.",
    "multiStateOutput": "Commandable output with one of several numbered states.",
    "multiStateValue": "Software or calculated point with one of several numbered states.",
    "schedule": "Calendar-based schedule that drives referenced points.",
    "trendLog": "Historical samples or events recorded by the controller.",
    "calendar": "Dates used by schedules or other controller logic.",
    "loop": "Control loop and its process variable, setpoint, and output.",
    "accumulator": "Accumulated count or total, often from a pulse input.",
    "pulseConverter": "Pulse input converted into a measured quantity or rate.",
    "notificationClass": "Alarm and event notification routing and priorities.",
    "eventEnrollment": "Alarm or event conditions monitored by the controller.",
    "file": "File data exposed by the BACnet device.",
    "program": "Controller program state and execution information.",
    "group": "A grouped read view of properties from other BACnet objects.",
    "structuredView": "A hierarchy of related objects, such as a system or building tree.",
    "lightingOutput": "Lighting command with level, color, or transition properties.",
}

PRESENT_VALUE_MEANINGS = {
    "device": "Device objects expose identity and capability properties instead of a generic presentValue.",
    "analogInput": "Current measured value; check Units for its engineering scale.",
    "analogOutput": "Current commanded analog output value; check Units.",
    "analogValue": "Current software analog value; check Units.",
    "binaryInput": "Current active/inactive state of the physical input.",
    "binaryOutput": "Current active/inactive output command or feedback.",
    "binaryValue": "Current active/inactive software state.",
    "multiStateInput": "Current state number; state 1 is the first state in State Text, when provided.",
    "multiStateOutput": "Current commanded state number; State Text may provide its label.",
    "multiStateValue": "Current software state number; State Text may provide its label.",
}

RELIABILITY_MEANINGS = {
    "no-fault-detected": "The controller reports no known fault for this object.",
    "no-sensor": "The expected sensor is not connected or detected.",
    "over-range": "The sensed value is above the supported range.",
    "under-range": "The sensed value is below the supported range.",
    "open-loop": "An open input circuit has been detected.",
    "shorted-loop": "A shorted input circuit has been detected.",
    "no-output": "The expected physical output is not available.",
    "unreliable-other": "The controller reports an unspecified reliability problem.",
    "process-error": "The associated process or program reports an error.",
    "multi-state-fault": "A multi-state value is outside its expected states or has a state fault.",
    "configuration-error": "The object configuration prevents reliable operation.",
    "communication-failure": "Communication with a required remote sensor or device was lost.",
    "member-fault": "One or more member objects report a fault.",
    "monitored-object-fault": "The monitored object reports a fault.",
    "tripped": "A trip condition is active.",
    "lamp-failure": "A lamp failure is reported.",
    "activation-failure": "An activation attempt failed.",
    "renew-dhcp-failure": "The controller could not renew its DHCP lease.",
    "renew-fd-registration-failure": "The controller could not renew its Foreign Device registration.",
    "restart-auto-negotiation-failure": "An automatic network negotiation restart failed.",
    "restart-failure": "A restart operation failed.",
    "proprietary-command-failure": "A vendor-specific command failed.",
    "faults-listed": "One or more faults are reported in the object's fault list.",
    "referenced-object-fault": "An object referenced by this object reports a fault.",
    "multi-state-out-of-range": "The multi-state value is outside its configured state range.",
}

STATUS_FLAG_MEANINGS = {
    "inAlarm": "Event state is not normal.",
    "fault": "Reliability reports a fault.",
    "overridden": "A local mechanism overrides normal value tracking or control.",
    "outOfService": "The object is marked out of service.",
}

EVENT_STATE_MEANINGS = {
    "normal": "No active event condition.",
    "fault": "The object reports a fault condition.",
    "offnormal": "The object is outside its configured normal state.",
    "high-limit": "The monitored value exceeded its high limit.",
    "low-limit": "The monitored value fell below its low limit.",
    "life-safety-alarm": "A life-safety alarm state is active.",
}


def vendor_point_mapping(vendor_name: str | None, model_name: str | None,
                         object_type: str, instance: int) -> dict[str, str] | None:
    """Apply vendor-specific index hints from the tables supplied by the user."""
    vendor = (vendor_name or "").lower()
    model = (model_name or "").lower()
    mapping: dict[str, str] | None = None
    if "carel" in vendor:
        if object_type == "binaryValue" and 1 <= instance <= 207:
            n = instance
            mapping = {"category": "Digital (D)", "reference": f"D{n:03d}",
                       "typical_use": "Individual alarm flag, such as high temperature or probe fault.",
                       "how_to_read": "Read presentValue as the configured digital alarm flag."}
        elif object_type in ("analogValue", "multiStateValue") and 1001 <= instance <= 1207:
            n = instance - 1000
            mapping = {"category": "Integer (I)", "reference": f"I{n:03d}",
                       "typical_use": "General alarm code or unit alarm state.",
                       "how_to_read": "Use presentValue and stateText, if available; decode alarm codes with the CAREL model documentation."}
        elif object_type == "analogValue" and 1 <= instance <= 207:
            n = instance
            mapping = {"category": "Analog (A)", "reference": f"A{n:03d}",
                       "typical_use": "Actual temperature or another analog reading.",
                       "how_to_read": "Read presentValue and units; check statusFlags.inAlarm for alarm indication."}
        if mapping:
            mapping["vendor"] = "CAREL"
            mapping["source"] = "User-supplied CAREL supervisor table; verify the index in the installed controller configuration."
    elif "saia" in vendor:
        if object_type in ("binaryValue", "binaryInput"):
            mapping = {"category": "Alarm Flag (F)", "reference": f"F{instance} (candidate)",
                       "typical_use": "Digital alarm/status flag.",
                       "how_to_read": "presentValue 1 = active and 0 = inactive in the supplied mapping; verify whether the instance follows the PG5 F address."}
        elif object_type in ("analogInput", "analogValue"):
            mapping = {"category": "Temperature register (R)", "reference": f"R{instance} (candidate)",
                       "typical_use": "Temperature sensor or analog reading.",
                       "how_to_read": "Read presentValue and units. For analogInput/analogValue, inspect eventState when intrinsic reporting is enabled and statusFlags.inAlarm when limits are configured."}
        elif object_type in ("multiStateValue", "multiStateInput"):
            mapping = {"category": "Combined unit/alarm state", "reference": f"MSV/MSI instance {instance}",
                       "typical_use": "Controller-defined unit or alarm state.",
                       "how_to_read": "Read presentValue; use stateText if available. Example 1=Normal, 2=Warning, 3=Alarm is controller-specific."}
        elif object_type in ("eventEnrollment", "notificationClass"):
            mapping = {"category": "Dedicated alarm block", "reference": "PG5 BACnet Configurator",
                       "typical_use": "Configured alarm/event logic and notification routing.",
                       "how_to_read": "Inspect the PG5 BACnet Configurator for the event algorithm, limits, priorities, and destinations."}
        if mapping:
            mapping["vendor"] = "Saia PCD"
            mapping["source"] = "User-supplied Saia PCD table; F/R references are candidates because PG5 may use sequential or explicitly linked instances."
    elif "rps" in vendor or "riello" in vendor:
        if object_type == "binaryInput" and instance == 7:
            mapping = {"category": "Temperature Alarm", "reference": "BI:7",
                       "typical_use": "UPS overtemperature alarm.",
                       "how_to_read": "presentValue 1 = overtemperature active; 0 = normal."}
        elif object_type == "analogInput" and instance == 30:
            mapping = {"category": "Internal UPS Temperature", "reference": "AI:30",
                       "typical_use": "Internal UPS temperature in degrees Celsius.",
                       "how_to_read": "Read presentValue; the supplied table specifies °C."}
        elif object_type == "analogInput" and instance == 33:
            mapping = {"category": "System Status Group 1 (optional)", "reference": "AI:33",
                       "typical_use": "UPS status bitmask.",
                       "how_to_read": "The supplied table assigns temperature alarm to Bit 1; preserve vendor bit numbering when decoding."}
        if mapping:
            mapping["vendor"] = "RPS / Riello UPS"
            netman_model = next((card for card in ("netman 204", "netman 208c", "netman 208") if card in model), None)
            card_note = (f"BACnet Model_Name mentions {netman_model}." if netman_model
                         else "BACnet Model_Name does not confirm which NetMan card is installed.")
            mapping["source"] = ("User-supplied mapping; applies to units fitted with NetMan 204, 208, or 208C. "
                                  f"{card_note} Verify the interface card and firmware documentation.")
    elif "wago" in vendor:
        if object_type in ("binaryInput", "analogInput"):
            kind = "Digital Input" if object_type == "binaryInput" else "Analog Input / RTD / thermocouple"
            mapping = {"category": "Native physical I/O", "reference": f"I/O #{instance} (candidate)",
                       "typical_use": f"{kind}; instance may follow left-to-right terminal order starting at 0.",
                       "how_to_read": "Binary Input: presentValue 1 indicates alarm when configured as an alarm point. Analog Input: inspect statusFlags.fault for sensor wiring faults and statusFlags.inAlarm when intrinsic limits are enabled."}
        elif object_type in ("binaryValue", "multiStateValue"):
            kind = "Binary Value" if object_type == "binaryValue" else "Multi-State Value"
            mapping = {"category": "PLC application variable", "reference": "User-defined in CODESYS / e!COCKPIT",
                       "typical_use": f"{kind} linked in the WAGO BACnet Configurator.",
                       "how_to_read": "Binary Value: presentValue 1 = alarm and 0 = normal when configured that way. Multi-State Value: read presentValue and stateText if available."}
        if mapping:
            mapping["vendor"] = "WAGO"
            mapping["source"] = "User-supplied WAGO mapping; physical I/O order and application-variable links must be confirmed in the project/configurator."
    if not mapping:
        return None
    return mapping


def _enum_name(value: Any) -> str:
    name = getattr(value, "attr", None) or str(value)
    name = re.sub(r"(?<!^)(?=[A-Z])", "-", name).lower().replace("_", "-")
    return name


def _status_flag_values(value: Any) -> dict[str, Any]:
    names = ("inAlarm", "fault", "overridden", "outOfService")
    try:
        return {name: bool(value[index]) for index, name in enumerate(names)}
    except (TypeError, IndexError, KeyError):
        return {"raw": str(value)}


def _require_value(value: Any, property_name: str) -> Any:
    """BACpypes3 returns BACnet Error/Reject/Abort APDUs as values."""
    from bacpypes3.apdu import ErrorRejectAbortNack

    if isinstance(value, ErrorRejectAbortNack):
        fields = []
        for name in ("errorClass", "errorCode", "apduAbortRejectReason"):
            field_value = getattr(value, name, None)
            if field_value is not None:
                fields.append(f"{name}={field_value}")
        detail = ", ".join(fields) or repr(value)
        raise RuntimeError(f"BACnet rejected the read of {property_name}: {type(value).__name__} ({detail})")
    if value is None:
        raise RuntimeError(f"The device returned no response for {property_name}.")
    return value


async def _read_with_timeout(app: Any, address: str, object_id: str, property_name: str,
                             timeout: float, array_index: int | None = None) -> Any:
    try:
        return await asyncio.wait_for(
            app.read_property(address, object_id, property_name, array_index=array_index), timeout
        )
    except asyncio.TimeoutError as exc:
        index_text = f"[{array_index}]" if array_index is not None else ""
        raise TimeoutError(
            f"Timed out after {timeout:g}s reading {object_id}.{property_name}{index_text} from {address}. "
            "Check the return route, firewall/ACL rules, and whether the controller supports this property."
        ) from exc


def create_app(local_address: str) -> Any:
    """Create a BACpypes3 client app for the selected local BACnet/IP interface."""
    from bacpypes3.app import Application
    from bacpypes3.argparse import SimpleArgumentParser

    args = SimpleArgumentParser().parse_args(["--address", local_address])
    return Application.from_args(args)


async def load_object_directory(app: Any, device: Device, timeout: float = 3.0,
                                on_progress: Callable[[int, int], None] | None = None) -> list[dict[str, Any]]:
    """Prefer indexed reads; retry as one array read if the controller times out."""
    address = f"{device.ip_address}:{device.port}"
    device_obj = f"device,{device.device_id}"
    try:
        count_value = await _read_with_timeout(app, address, device_obj, "objectList", timeout, array_index=0)
        count_value = _require_value(count_value, "Device.objectList[0]")
        count = int(count_value)
        if count < 0 or count > 100_000:
            raise ValueError(f"objectList returned an invalid size: {count}")
        identifiers = None
    except TimeoutError as indexed_error:
        try:
            full_array = await _read_with_timeout(
                app, address, device_obj, "objectList", timeout * 2
            )
            full_array = _require_value(full_array, "Device.objectList")
            identifiers = list(full_array)
            count = len(identifiers)
            if count > 100_000:
                raise ValueError(f"objectList returned an invalid size: {count}")
        except Exception as fallback_error:
            raise RuntimeError(
                f"Indexed objectList read timed out ({indexed_error}). Full-array fallback also failed: {fallback_error}"
            ) from fallback_error
    objects: list[dict[str, Any]] = []
    for index in range(1, count + 1):
        if identifiers is not None:
            identifier = identifiers[index - 1]
        else:
            identifier = await _read_with_timeout(app, address, device_obj, "objectList", timeout, array_index=index)
            identifier = _require_value(identifier, f"Device.objectList[{index}]")
        if not hasattr(identifier, "_value") or len(identifier._value) != 2:
            raise RuntimeError(f"Invalid value in Device.objectList[{index}]: {identifier!r}")
        kind, instance = identifier._value
        object_type = kind.attr
        vendor_mapping = vendor_point_mapping(device.vendor_name, device.model_name, object_type, int(instance))
        object_id = f"{object_type},{int(instance)}"
        summary: dict[str, Any] = {}
        # Keep summary reads serial and bounded: many legacy controllers do not
        # handle bursts of concurrent ReadProperty requests well.
        for property_name in ("objectName", "presentValue"):
            try:
                value = await _read_with_timeout(app, address, object_id, property_name, min(timeout, 2.0))
                value = _require_value(value, f"{object_id}.{property_name}")
                summary[property_name] = str(value)
            except Exception as exc:
                summary[property_name] = f"Unavailable ({exc})"
        objects.append({"type": object_type, "type_label": str(kind), "instance": int(instance),
                        "instance_meaning": "The instance number, paired with the object type, identifies this object inside the device.",
                        "meaning": OBJECT_MEANINGS.get(object_type, "BACnet object; meaning depends on its properties and vendor configuration."),
                        "object_name": summary.get("objectName", "Unavailable"),
                        "present_value": summary.get("presentValue", "Unavailable"),
                        "vendor_reference": vendor_mapping["reference"] if vendor_mapping else "—"})
        if on_progress:
            on_progress(index, count)
    return objects


async def read_object_state(app: Any, device: Device, object_type: str, instance: int,
                            timeout: float = 3.0) -> dict[str, Any]:
    address = f"{device.ip_address}:{device.port}"
    obj = f"{object_type},{instance}"
    result: dict[str, Any] = {"object_type": object_type, "object_instance": instance}
    properties = ["objectName"]
    if object_type != "device":
        properties.extend(("presentValue", "statusFlags", "reliability", "outOfService"))
        if object_type.startswith("analog"):
            properties.append("units")
        if object_type.startswith("multiState"):
            properties.extend(("numberOfStates", "stateText"))
        if object_type in ("binaryInput", "binaryOutput", "binaryValue"):
            properties.extend(("activeText", "inactiveText"))
        if device.vendor_name and "saia" in device.vendor_name.lower() and object_type in ("analogInput", "analogValue"):
            properties.append("eventState")
    for prop in properties:
        try:
            array_index = None
            if prop == "stateText" and "presentValue" in result:
                array_index = int(result["presentValue"])
            value = await _read_with_timeout(app, address, obj, prop, timeout, array_index=array_index)
            value = _require_value(value, f"{object_type},{instance}.{prop}")
            if prop == "statusFlags":
                result[prop] = _status_flag_values(value)
            elif prop == "reliability":
                reliability = _enum_name(value)
                result[prop] = {"value": str(value), "meaning": RELIABILITY_MEANINGS.get(reliability, "Vendor- or object-specific reliability state.")}
            elif prop == "eventState":
                event_state = _enum_name(value)
                result[prop] = {"value": str(value), "meaning": EVENT_STATE_MEANINGS.get(event_state, "Controller-defined event state.")}
            else:
                result[prop] = str(value) if prop in ("objectName", "activeText", "inactiveText") else value
        except TimeoutError as exc:
            result[f"{prop}_error"] = str(exc)
            break
        except Exception as exc:
            result[f"{prop}_error"] = str(exc)
    status_flags = result.get("statusFlags")
    if isinstance(status_flags, dict) and all(name in status_flags for name in STATUS_FLAG_MEANINGS):
        result["statusFlagMeanings"] = {
            name: (f"TRUE — {meaning}" if status_flags.get(name) else f"FALSE — {meaning} condition is not indicated")
            for name, meaning in STATUS_FLAG_MEANINGS.items()
        }
    result["objectTypeMeaning"] = OBJECT_MEANINGS.get(object_type, "BACnet object; meaning depends on its properties and vendor configuration.")
    result["presentValueMeaning"] = PRESENT_VALUE_MEANINGS.get(object_type, "Current value/state reported by this object; interpretation depends on object type and configuration.")
    if "outOfService" in result:
        result["outOfServiceMeaning"] = "TRUE means the object is taken out of service; FALSE means it is in service."
    if object_type in ("binaryInput", "binaryOutput", "binaryValue") and "presentValue" in result:
        label_prop = "activeText" if str(result["presentValue"]).lower() in ("active", "true", "1") else "inactiveText"
        if result.get(label_prop): result["presentValueLabel"] = result[label_prop]
    if object_type.startswith("multiState") and "presentValue" in result and result.get("stateText"):
        result["presentValueLabel"] = result["stateText"]
    result["references"] = {
        "object_types": "https://reference.opcfoundation.org/specs/OPC-30030/10.4.21",
        "status_flags": "https://bacnet.org/wp-content/uploads/sites/4/2022/06/BAC-09-08.pdf#page=32",
        "reliability_values": "https://reference.opcfoundation.org/specs/OPC-30030/10.4",
    }
    result["vendorPointMapping"] = vendor_point_mapping(device.vendor_name, device.model_name, object_type, instance)
    return result
