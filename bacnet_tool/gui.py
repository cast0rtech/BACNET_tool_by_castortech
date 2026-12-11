from __future__ import annotations

import asyncio
import json
import queue
import re
import threading
import tkinter as tk
from argparse import Namespace
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .cli import run
from .models import Device
from .object_browser import create_app, load_object_directory, read_object_state
from .realtime_reader import BacnetReader, poll


class BacnetGui:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("Bacnet CT Tool")
        root.geometry("1360x900")
        root.minsize(1050, 700)
        root.configure(background="#edf2f8")
        try: root.state("zoomed")
        except tk.TclError: pass
        self.messages: queue.Queue = queue.Queue()
        self.devices: list[dict] = []
        self.directory_generation = 0
        self.object_read_generation = 0
        self.points_path = tk.StringVar()
        self.status = tk.StringVar(value="Ready")
        self.watch_stop: threading.Event | None = None
        self.build()
        self.root.after(150, self.drain_messages)

    def build(self) -> None:
        style = ttk.Style()
        try: style.theme_use("clam")
        except tk.TclError: pass
        bg = "#edf2f8"
        panel = "#f7f9fc"
        surface = "#ffffff"
        ink = "#17243a"
        muted = "#68778e"
        accent = "#3978c5"
        accent_hover = "#2d66ab"
        line = "#dce5ef"
        style.configure(".", font=("Segoe UI", 10), background=bg, foreground=ink)
        style.configure("TFrame", background=bg)
        style.configure("Card.TLabelframe", background=panel, bordercolor=line, relief="solid", borderwidth=1)
        style.configure("Card.TLabelframe.Label", background=panel, foreground=muted, font=("Segoe UI", 9, "bold"))
        style.configure("TLabel", background=bg, foreground=ink)
        style.configure("Muted.TLabel", background=bg, foreground=muted, font=("Segoe UI", 9))
        style.configure("Panel.TLabel", background=panel, foreground=muted, font=("Segoe UI", 9))
        style.configure("Hero.TLabel", background=bg, foreground=ink, font=("Segoe UI Semibold", 24))
        style.configure("Eyebrow.TLabel", background=bg, foreground=accent, font=("Segoe UI", 9, "bold"))
        style.configure("TButton", padding=(14, 9), background=surface, foreground=ink, bordercolor=line, relief="flat")
        style.map("TButton", background=[("active", "#eaf1fa"), ("disabled", "#e8edf3")], foreground=[("disabled", "#98a5b5")])
        style.configure("Accent.TButton", padding=(16, 10), background=accent, foreground="#ffffff", bordercolor=accent, font=("Segoe UI Semibold", 10))
        style.map("Accent.TButton", background=[("active", accent_hover), ("disabled", "#aebfd3")], foreground=[("disabled", "#f2f5f8")])
        style.configure("TEntry", padding=8, fieldbackground=surface, foreground=ink, bordercolor=line, insertcolor=ink)
        style.configure("TCheckbutton", background=panel, foreground=ink)
        style.map("TCheckbutton", background=[("active", panel)])
        style.configure("TNotebook", background=bg, borderwidth=0, tabmargins=(0, 0, 0, 0))
        style.configure("TNotebook.Tab", padding=(18, 10), background="#e5ebf3", foreground=muted)
        style.map("TNotebook.Tab", background=[("selected", surface), ("active", "#f1f5fa")], foreground=[("selected", accent)])
        style.configure("Treeview", background=surface, fieldbackground=surface, foreground=ink,
                        rowheight=30, borderwidth=0, font=("Segoe UI", 9))
        style.configure("Treeview.Heading", background="#f2f6fa", foreground=muted,
                        font=("Segoe UI", 9, "bold"), padding=(8, 9), relief="flat")
        style.map("Treeview", background=[("selected", "#dbeafe")], foreground=[("selected", ink)])

        hero = ttk.Frame(self.root)
        hero.pack(fill="x", padx=20, pady=(17, 8))
        ttk.Label(hero, text="BUILDING SYSTEMS  /  BACNET/IP", style="Eyebrow.TLabel").pack(anchor="w")
        ttk.Label(hero, text="Network discovery", style="Hero.TLabel").pack(anchor="w", pady=(2, 1))
        ttk.Label(hero, text="Browse BACnet devices and objects, inspect values, and monitor live points.", style="Muted.TLabel").pack(anchor="w")

        config = ttk.LabelFrame(self.root, text="  LOCAL CONNECTION  ", padding=(14, 12), style="Card.TLabelframe")
        config.pack(fill="x", padx=20, pady=(8, 9))
        self.interface = tk.StringVar(value="")
        self.broadcast = tk.StringVar()
        self.port = tk.StringVar(value="47808")
        self.timeout = tk.StringVar(value="6")
        ttk.Label(config, text="Local interface (IPv4/CIDR)", style="Panel.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Entry(config, textvariable=self.interface, width=25).grid(row=1, column=0, padx=(0, 10), sticky="ew")
        ttk.Label(config, text="Broadcast address (optional)", style="Panel.TLabel").grid(row=0, column=1, sticky="w")
        ttk.Entry(config, textvariable=self.broadcast, width=22).grid(row=1, column=1, padx=(0, 10), sticky="ew")
        ttk.Label(config, text="UDP port", style="Panel.TLabel").grid(row=0, column=2, sticky="w")
        ttk.Entry(config, textvariable=self.port, width=9).grid(row=1, column=2, padx=(0, 10), sticky="ew")
        ttk.Label(config, text="Discovery wait (s)", style="Panel.TLabel").grid(row=0, column=3, sticky="w")
        ttk.Entry(config, textvariable=self.timeout, width=8).grid(row=1, column=3, padx=(0, 10), sticky="ew")
        self.vendor_intel = tk.BooleanVar(value=False)
        ttk.Checkbutton(config, text="Online research (vendor/model sent)", variable=self.vendor_intel).grid(row=1, column=4, padx=8)
        self.scan_button = ttk.Button(config, text="Discover devices", style="Accent.TButton", command=self.start_scan)
        self.scan_button.grid(row=1, column=5, padx=(8, 0))
        for col in range(6): config.columnconfigure(col, weight=1 if col < 2 else 0)

        notebook = ttk.Notebook(self.root)
        notebook.pack(fill="both", expand=True, padx=20, pady=(4, 12))
        devices_tab = ttk.Frame(notebook, padding=12)
        live_tab = ttk.Frame(notebook, padding=12)
        notebook.add(devices_tab, text="Devices")
        notebook.add(live_tab, text="Live state")

        columns = ("id", "ip", "vendor", "model", "name")
        device_list_frame = ttk.Frame(devices_tab)
        device_list_frame.pack(fill="x", expand=False)
        self.tree = ttk.Treeview(device_list_frame, columns=columns, show="headings", height=4)
        for col, title, width in (("id", "Device ID", 100), ("ip", "IP:Port", 150), ("vendor", "Vendor", 230), ("model", "Model", 200), ("name", "Object name", 220)):
            self.tree.heading(col, text=title)
            self.tree.column(col, width=width, minwidth=70, stretch=True)
        device_scroll = ttk.Scrollbar(device_list_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=device_scroll.set)
        self.tree.pack(side="left", fill="x", expand=True)
        device_scroll.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self.show_device)
        self.device_views = ttk.Notebook(devices_tab)
        self.device_views.pack(fill="both", expand=True, pady=(10, 0))
        device_info_tab = ttk.Frame(self.device_views, padding=8)
        objects_tab = ttk.Frame(self.device_views, padding=8)
        self.device_views.add(device_info_tab, text="Device details & research")
        self.device_views.add(objects_tab, text="Object directory")
        ttk.Label(device_info_tab, text="DEVICE PROPERTIES AND RESEARCH SOURCES", style="Eyebrow.TLabel").pack(anchor="w", pady=(2, 5))
        self.details = tk.Text(device_info_tab, height=8, wrap="word", state="disabled", bg="#f8fafc",
                               fg=ink, insertbackground=ink, relief="flat", padx=12, pady=10,
                               font=("Cascadia Code", 9), highlightthickness=1, highlightbackground=line)
        details_scroll = ttk.Scrollbar(device_info_tab, orient="vertical", command=self.details.yview)
        self.details.configure(yscrollcommand=details_scroll.set)
        self.details.pack(side="left", fill="both", expand=True)
        details_scroll.pack(side="right", fill="y")

        object_toolbar = ttk.Frame(objects_tab)
        object_toolbar.pack(fill="x", pady=(0, 7))
        self.directory_status = tk.StringVar(value="Select a device to load its objectList.")
        ttk.Label(object_toolbar, textvariable=self.directory_status, style="Muted.TLabel").pack(side="left", fill="x", expand=True)
        self.refresh_objects_button = ttk.Button(object_toolbar, text="Refresh object list", command=self.load_selected_directory)
        self.refresh_objects_button.pack(side="right")
        ttk.Label(objects_tab, text="Each row shows the latest objectName and presentValue read while loading the directory. Refresh to update them. Vendor point references are hints; select a row for status flags and more properties.", style="Muted.TLabel").pack(anchor="w", pady=(0, 6))
        directory_panes = ttk.Panedwindow(objects_tab, orient="horizontal")
        directory_panes.pack(fill="both", expand=True)
        directory_list_frame = ttk.Frame(directory_panes)
        directory_state_frame = ttk.Frame(directory_panes, padding=(10, 0, 0, 0))
        directory_panes.add(directory_list_frame, weight=3)
        directory_panes.add(directory_state_frame, weight=2)
        object_columns = ("type", "instance", "object_name", "present_value", "flags", "vendor_ref")
        self.object_tree = ttk.Treeview(directory_list_frame, columns=object_columns, show="headings", height=12)
        self.object_tree.heading("type", text="Object type")
        self.object_tree.heading("instance", text="Instance")
        self.object_tree.heading("object_name", text="Object name")
        self.object_tree.heading("present_value", text="Present value")
        self.object_tree.heading("flags", text="Status flags")
        self.object_tree.heading("vendor_ref", text="Vendor point reference")
        self.object_tree.column("type", width=150, minwidth=110, anchor="w")
        self.object_tree.column("instance", width=90, anchor="center")
        self.object_tree.column("object_name", width=180, minwidth=120, anchor="w")
        self.object_tree.column("present_value", width=130, minwidth=90, anchor="w")
        self.object_tree.column("flags", width=150, minwidth=110, anchor="w")
        self.object_tree.column("vendor_ref", width=170, minwidth=120, anchor="center")
        object_scroll = ttk.Scrollbar(directory_list_frame, orient="vertical", command=self.object_tree.yview)
        object_hscroll = ttk.Scrollbar(directory_list_frame, orient="horizontal", command=self.object_tree.xview)
        self.object_tree.configure(yscrollcommand=object_scroll.set, xscrollcommand=object_hscroll.set)
        self.object_tree.pack(side="top", fill="both", expand=True)
        object_hscroll.pack(side="bottom", fill="x")
        object_scroll.pack(side="right", fill="y")
        self.object_tree.bind("<<TreeviewSelect>>", self.read_selected_object)
        ttk.Label(directory_state_frame, text="SELECTED OBJECT — LIVE PROPERTIES AND MEANINGS", style="Eyebrow.TLabel").pack(anchor="w", pady=(0, 5))
        self.object_details = tk.Text(directory_state_frame, height=18, wrap="word", state="disabled", bg="#f8fafc",
                                      fg=ink, insertbackground=ink, relief="flat", padx=12, pady=8,
                                      font=("Cascadia Code", 9), highlightthickness=1, highlightbackground=line)
        state_scroll = ttk.Scrollbar(directory_state_frame, orient="vertical", command=self.object_details.yview)
        self.object_details.configure(yscrollcommand=state_scroll.set)
        self.object_details.pack(side="left", fill="both", expand=True)
        state_scroll.pack(side="right", fill="y")

        controls = ttk.Frame(live_tab)
        controls.pack(fill="x")
        ttk.Label(controls, text="Point inventory JSON:", style="Muted.TLabel").pack(side="left")
        ttk.Entry(controls, textvariable=self.points_path).pack(side="left", fill="x", expand=True, padx=6)
        ttk.Button(controls, text="Browse…", command=self.choose_points).pack(side="left")
        self.watch_button = ttk.Button(controls, text="Start polling", style="Accent.TButton", command=self.start_polling)
        self.watch_button.pack(side="left", padx=(8, 0))
        self.stop_button = ttk.Button(controls, text="Stop", command=self.stop_polling, state="disabled")
        self.stop_button.pack(side="left", padx=(5, 0))

        live_cols = ("device", "object", "value", "online", "time", "quality", "reliability")
        self.live_tree = ttk.Treeview(live_tab, columns=live_cols, show="headings")
        for col, title, width in (("device", "Device ID", 85), ("object", "Objeto", 170), ("value", "Present value", 170), ("online", "Online", 75), ("time", "Timestamp UTC", 210), ("quality", "Calidad", 90), ("reliability", "Reliability", 130)):
            self.live_tree.heading(col, text=title); self.live_tree.column(col, width=width, minwidth=60)
        self.live_tree.pack(fill="both", expand=True, pady=(8, 0))
        ttk.Label(self.root, textvariable=self.status, anchor="w", padding=(20, 8), style="Muted.TLabel").pack(fill="x", side="bottom")

    def args(self) -> Namespace:
        interface = self.interface.get().strip()
        if not interface: raise ValueError("Enter the local interface, for example 192.168.1.20/24.")
        return Namespace(interface=interface, broadcast=self.broadcast.get().strip() or None,
                         port=int(self.port.get()), timeout=float(self.timeout.get()),
                         low_limit=0, high_limit=4194303, cache_dir="~/.cache/bacnet-tool",
                         refresh_vendors=False, vendor_intel=self.vendor_intel.get(), watch=False,
                         points=None, read_timeout=3.0, interval=10.0, concurrency=2, retries=1)

    def start_scan(self) -> None:
        try: args = self.args()
        except (ValueError, TypeError) as exc:
            messagebox.showerror("Invalid configuration", str(exc)); return
        self.scan_button.configure(state="disabled")
        self.status.set("Discovering BACnet devices…")
        threading.Thread(target=self.scan_worker, args=(args,), daemon=True).start()

    def scan_worker(self, args: Namespace) -> None:
        try: self.messages.put(("scan", asyncio.run(run(args))))
        except Exception as exc: self.messages.put(("error", f"Device discovery failed: {exc}"))

    def show_device(self, _event=None) -> None:
        selection = self.tree.selection()
        if not selection: return
        device_id = int(selection[0])
        device = next((d for d in self.devices if d["device_id"] == device_id), None)
        if device is None: return
        self.details.configure(state="normal")
        self.details.delete("1.0", "end")
        self.details.insert("1.0", json.dumps(device, indent=2, ensure_ascii=False))
        self.details.configure(state="disabled")
        self.device_views.select(1)
        self.load_selected_directory()

    def selected_device(self) -> dict | None:
        selection = self.tree.selection()
        if not selection: return None
        device_id = int(selection[0])
        return next((d for d in self.devices if d["device_id"] == device_id), None)

    def load_selected_directory(self) -> None:
        row = self.selected_device()
        if row is None: return
        self.directory_generation += 1
        generation = self.directory_generation
        self.object_read_generation += 1
        device = Device(device_id=row["device_id"], ip_address=row["ip_address"], port=row["port"],
                        vendor_name=row.get("vendor_name"), model_name=row.get("model_name"))
        local_address = f"{self.interface.get().strip()}:{int(self.port.get())}"
        for item in self.object_tree.get_children(): self.object_tree.delete(item)
        self._set_text(self.object_details, "Select an object to read its current properties and explanations.")
        self.directory_status.set(f"Reading Device {device.device_id} objectList…")
        self.refresh_objects_button.configure(state="disabled")
        threading.Thread(target=self.directory_worker, args=(device, local_address, generation), daemon=True).start()

    def directory_worker(self, device: Device, local_address: str, generation: int) -> None:
        async def load() -> list[dict]:
            app = create_app(local_address)
            try:
                return await load_object_directory(
                    app, device, timeout=8.0,
                    on_progress=lambda current, total: self.messages.put(("objects_progress", generation, device.device_id, current, total)),
                )
            finally:
                app.close()
        try:
            objects = asyncio.run(load())
            self.messages.put(("objects_done", generation, device.device_id, objects))
        except Exception as exc:
            message = str(exc).strip() or f"{type(exc).__name__}: no additional error details were provided."
            self.messages.put(("objects_error", generation, device.device_id,
                               f"Device {device.device_id} at {device.ip_address}:{device.port}: {message}"))

    def read_selected_object(self, _event=None) -> None:
        selection = self.object_tree.selection()
        row = self.selected_device()
        if not selection or row is None: return
        object_type, instance_text = selection[0].rsplit(":", 1)
        self.object_read_generation += 1
        generation = self.object_read_generation
        device = Device(device_id=row["device_id"], ip_address=row["ip_address"], port=row["port"],
                        vendor_name=row.get("vendor_name"), model_name=row.get("model_name"))
        local_address = f"{self.interface.get().strip()}:{int(self.port.get())}"
        self._set_text(self.object_details, "Reading object properties…")
        threading.Thread(target=self.object_state_worker,
                         args=(device, local_address, object_type, int(instance_text), generation), daemon=True).start()

    def object_state_worker(self, device: Device, local_address: str, object_type: str,
                            instance: int, generation: int) -> None:
        async def read() -> dict:
            app = create_app(local_address)
            try: return await read_object_state(app, device, object_type, instance, timeout=5.0)
            finally: app.close()
        try: self.messages.put(("object_state", generation, asyncio.run(read())))
        except Exception as exc:
            message = str(exc).strip() or f"{type(exc).__name__}: no additional error details were provided."
            self.messages.put(("object_state_error", generation, message))

    @staticmethod
    def _set_text(widget: tk.Text, value: str) -> None:
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", value)
        widget.configure(state="disabled")

    @staticmethod
    def _format_object_state(state: dict) -> str:
        lines = [f'Object type: {state.get("object_type")}',
                 f'Instance: {state.get("object_instance")}',
                 f'Purpose: {state.get("objectTypeMeaning", "")}', ""]
        if "objectName" in state: lines.append(f'Object name: {state["objectName"]}')
        if "presentValue" in state:
            lines.append(f'Present value: {state["presentValue"]}')
            lines.append(f'  Meaning: {state.get("presentValueMeaning", "")}'.rstrip())
        if "presentValueLabel" in state: lines.append(f'  State label: {state["presentValueLabel"]}')
        mapping = state.get("vendorPointMapping")
        if mapping:
            lines.extend(("", f'{mapping["vendor"]} point mapping:',
                          f'  Category: {mapping["category"]}',
                          f'  Vendor reference: {mapping["reference"]}',
                          f'  Typical use: {mapping["typical_use"]}',
                          f'  How to read: {mapping["how_to_read"]}',
                          f'  Source: {mapping["source"]}'))
        if "units" in state: lines.append(f'Units: {state["units"]} (engineering scale reported by the device)')
        if "numberOfStates" in state: lines.append(f'Number of states: {state["numberOfStates"]}')
        if "stateText" in state: lines.append(f'State text: {state["stateText"]}')
        if "activeText" in state: lines.append(f'Active text: {state["activeText"]}')
        if "inactiveText" in state: lines.append(f'Inactive text: {state["inactiveText"]}')
        flags = state.get("statusFlags")
        if isinstance(flags, dict):
            lines.extend(("", "Status flags (TRUE means the condition is indicated):"))
            meanings = state.get("statusFlagMeanings", {})
            for flag, value in flags.items():
                title = re.sub(r"(?<!^)(?=[A-Z])", " ", flag).replace("_", " ").title()
                lines.append(f'  {title}: {value} — {meanings.get(flag, "BACnet object health flag.")}')
        elif "statusFlags_error" in state:
            lines.append(f'Status flags: Unavailable — {state["statusFlags_error"]}')
        else:
            lines.append("Status flags: Not read")
        reliability = state.get("reliability")
        if isinstance(reliability, dict):
            lines.append(f'Reliability: {reliability.get("value")} — {reliability.get("meaning")}')
        elif reliability is not None:
            lines.append(f'Reliability: {reliability}')
        if "outOfService" in state:
            lines.append(f'Out of service: {state["outOfService"]} — {state.get("outOfServiceMeaning", "")}'.rstrip())
        if isinstance(state.get("eventState"), dict):
            event_state = state["eventState"]
            lines.append(f'Event state: {event_state.get("value")} — {event_state.get("meaning")}')
        errors = [(key.removesuffix("_error"), value) for key, value in state.items() if key.endswith("_error")]
        if errors:
            lines.extend(("", "Property read notes:"))
            lines.extend(f"  {name}: {error}" for name, error in errors)
        references = state.get("references")
        if references:
            lines.extend(("", "References:"))
            lines.extend(f"  {name.replace('_', ' ').title()}: {url}" for name, url in references.items())
        return "\n".join(lines)

    @staticmethod
    def _status_flag_summary(state: dict) -> str:
        flags = state.get("statusFlags")
        if isinstance(flags, dict) and all(key in flags for key in ("inAlarm", "fault", "overridden", "outOfService")):
            labels = {"inAlarm": "In alarm", "fault": "Fault", "overridden": "Overridden", "outOfService": "Out of service"}
            active = [labels[name] for name, value in flags.items() if value and name in labels]
            return ", ".join(active) if active else "Normal"
        if "statusFlags_error" in state: return "Unavailable"
        if isinstance(flags, dict) and "raw" in flags: return "Unparsed"
        return "Not read"

    def choose_points(self) -> None:
        path = filedialog.askopenfilename(title="Select point inventory", filetypes=[("JSON", "*.json"), ("All files", "*.*")])
        if path: self.points_path.set(path)

    def start_polling(self) -> None:
        try:
            path = Path(self.points_path.get())
            inventory = json.loads(path.read_text(encoding="utf-8"))
            devices = []
            for row in self.devices:
                points = [(str(point["type"]), int(point["instance"])) for point in inventory.get(str(row["device_id"]), [])]
                devices.append(Device(device_id=row["device_id"], ip_address=row["ip_address"], port=row["port"], points=points))
            if not devices or not any(d.points for d in devices):
                raise ValueError("Discover devices first and configure points for their Device IDs.")
        except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
            messagebox.showerror("Invalid inventory", str(exc)); return
        self.watch_stop = threading.Event()
        self.watch_button.configure(state="disabled")
        self.stop_button.configure(state="normal")
        self.status.set("Polling active…")
        local_address = f"{self.interface.get().strip()}:{int(self.port.get())}"
        threading.Thread(target=self.poll_worker, args=(devices, self.watch_stop, local_address), daemon=True).start()

    def poll_worker(self, devices: list[Device], stop: threading.Event, local_address: str) -> None:
        async def monitor() -> None:
            from bacpypes3.app import Application
            from bacpypes3.argparse import SimpleArgumentParser
            app = Application.from_args(SimpleArgumentParser().parse_args(["--address", local_address]))
            reader = BacnetReader(app, timeout=3.0)
            try:
                iterator = poll(devices, reader, interval=10, concurrency=2, retries=1, stop_event=stop)
                async for state in iterator:
                    self.messages.put(("state", state.__dict__))
            finally:
                await iterator.aclose()
                app.close()
        try: asyncio.run(monitor())
        except Exception as exc: self.messages.put(("error", f"Polling stopped with an error: {exc}"))
        self.messages.put(("poll_stopped", None))

    def stop_polling(self) -> None:
        if self.watch_stop: self.watch_stop.set()
        self.stop_button.configure(state="disabled")
        self.status.set("Stopping polling…")

    def drain_messages(self) -> None:
        try:
            while True:
                message = self.messages.get_nowait()
                kind = message[0]
                payload = message[1] if len(message) == 2 else message[1:]
                if kind == "scan":
                    self.devices = payload.get("devices", [])
                    for item in self.tree.get_children(): self.tree.delete(item)
                    for device in self.devices:
                        self.tree.insert("", "end", iid=str(device["device_id"]), values=(
                            device["device_id"], f'{device["ip_address"]}:{device["port"]}',
                            device.get("vendor_name") or "", device.get("model_name") or "", device.get("object_name") or ""))
                    if self.devices:
                        self.status.set(f"Discovery complete: {len(self.devices)} device(s)")
                    else:
                        self.status.set("No devices found. Check interface/CIDR, broadcast, UDP firewall rules, and BACnet VLAN access.")
                    self.scan_button.configure(state="normal")
                elif kind == "state":
                    key = f'{payload["device_id"]}:{payload["object_type"]}:{payload["object_instance"]}'
                    values = (payload["device_id"], f'{payload["object_type"]}:{payload["object_instance"]}',
                              str(payload.get("present_value")), payload["online"], payload["timestamp"],
                              payload["quality"], payload.get("reliability") or payload.get("error") or "")
                    if self.live_tree.exists(key): self.live_tree.item(key, values=values)
                    else: self.live_tree.insert("", "end", iid=key, values=values)
                elif kind == "objects_progress":
                    generation, device_id, current, total = payload
                    if generation == self.directory_generation:
                        self.directory_status.set(f"Device {device_id}: loading object {current}/{total}…")
                elif kind == "objects_done":
                    generation, device_id, objects = payload
                    if generation == self.directory_generation:
                        for item in self.object_tree.get_children(): self.object_tree.delete(item)
                        for obj in objects:
                            iid = f'{obj["type"]}:{obj["instance"]}'
                            self.object_tree.insert("", "end", iid=iid, values=(
                                obj["type_label"], obj["instance"], obj["object_name"], obj["present_value"],
                                "Not read", obj["vendor_reference"]))
                        self.directory_status.set(f"Device {device_id}: {len(objects)} object(s) in directory")
                        self.refresh_objects_button.configure(state="normal")
                elif kind == "objects_error":
                    generation, device_id, error = payload
                    if generation == self.directory_generation:
                        self.directory_status.set(f"Could not read objectList from Device {device_id}")
                        self.refresh_objects_button.configure(state="normal")
                        messagebox.showerror("BACnet object directory", error)
                elif kind == "object_state":
                    generation, state = payload
                    if generation == self.object_read_generation:
                        self._set_text(self.object_details, self._format_object_state(state))
                        key = f'{state["object_type"]}:{state["object_instance"]}'
                        if self.object_tree.exists(key):
                            values = list(self.object_tree.item(key, "values"))
                            values[4] = self._status_flag_summary(state)
                            if "objectName" in state:
                                values[2] = state["objectName"]
                            if "presentValue" in state:
                                values[3] = str(state["presentValue"])
                            self.object_tree.item(key, values=values)
                elif kind == "object_state_error":
                    generation, error = payload
                    if generation == self.object_read_generation:
                        self._set_text(self.object_details, f"Could not read object properties:\n{error}")
                        selection = self.object_tree.selection()
                        if selection:
                            values = list(self.object_tree.item(selection[0], "values"))
                            values[2] = "Unavailable"
                            self.object_tree.item(selection[0], values=values)
                elif kind == "error":
                    self.status.set("Error")
                    messagebox.showerror("BACnet Local Tool", payload)
                    self.scan_button.configure(state="normal")
                elif kind == "poll_stopped":
                    self.watch_button.configure(state="normal")
                    self.stop_button.configure(state="disabled")
                    if self.watch_stop and self.watch_stop.is_set(): self.status.set("Polling stopped")
                    elif self.status.get() == "Polling active…": self.status.set("Polling finished")
        except queue.Empty:
            pass
        self.root.after(150, self.drain_messages)


def main() -> None:
    root = tk.Tk()
    BacnetGui(root)
    root.mainloop()


if __name__ == "__main__":
    main()
