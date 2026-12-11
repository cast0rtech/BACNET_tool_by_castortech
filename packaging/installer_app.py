from __future__ import annotations

import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import uuid
import winreg
import zipfile


PRODUCT = "Bacnet_CT_Tool"
VERSION = "0.1.0"
UNINSTALL_KEY = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{PRODUCT}"


def payload_path() -> Path:
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return root / "payload" / f"{PRODUCT}.zip"


def create_shortcuts(app_dir: Path, desktop_shortcut: bool) -> None:
    env = os.environ.copy()
    env["BACNET_APP_DIR"] = str(app_dir)
    env["BACNET_DESKTOP_SHORTCUT"] = "1" if desktop_shortcut else "0"
    command = (
        "$ErrorActionPreference='Stop'; "
        "$shell=New-Object -ComObject WScript.Shell; "
        "$menu=Join-Path $shell.SpecialFolders('Programs') 'Bacnet_CT_Tool'; "
        "New-Item -ItemType Directory -Force -Path $menu | Out-Null; "
        "$link=$shell.CreateShortcut((Join-Path $menu 'Bacnet_CT_Tool.lnk')); "
        "$link.TargetPath=(Join-Path $env:BACNET_APP_DIR 'Bacnet_CT_Tool.exe'); "
        "$link.WorkingDirectory=$env:BACNET_APP_DIR; $link.Save(); "
        "$link=$shell.CreateShortcut((Join-Path $menu 'Uninstall Bacnet_CT_Tool.lnk')); "
        "$link.TargetPath='wscript.exe'; "
        "$link.Arguments=([char]34 + (Join-Path $env:BACNET_APP_DIR 'uninstall.vbs') + [char]34); "
        "$link.WorkingDirectory=$env:BACNET_APP_DIR; $link.Save(); "
        "if ($env:BACNET_DESKTOP_SHORTCUT -eq '1') { "
        "$link=$shell.CreateShortcut((Join-Path $shell.SpecialFolders('Desktop') 'Bacnet_CT_Tool.lnk')); "
        "$link.TargetPath=(Join-Path $env:BACNET_APP_DIR 'Bacnet_CT_Tool.exe'); "
        "$link.WorkingDirectory=$env:BACNET_APP_DIR; $link.Save() }"
    )
    subprocess.run(
        ["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", command],
        check=True, capture_output=True, text=True, timeout=30, env=env,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def register_uninstaller(app_dir: Path) -> None:
    uninstall_command = f'wscript.exe "{app_dir / "uninstall.vbs"}"'
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as key:
        values = {
            "DisplayName": PRODUCT,
            "DisplayVersion": VERSION,
            "Publisher": "cast0rtech",
            "InstallLocation": str(app_dir),
            "DisplayIcon": str(app_dir / "Bacnet_CT_Tool.exe"),
            "UninstallString": uninstall_command,
        }
        for name, value in values.items():
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
        winreg.SetValueEx(key, "NoModify", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(key, "NoRepair", 0, winreg.REG_DWORD, 1)


def extract_payload(archive: Path, target: Path) -> None:
    root = target.resolve()
    with zipfile.ZipFile(archive) as package:
        items = package.infolist()
        if len(items) > 50000 or sum(item.file_size for item in items) > 500 * 1024 * 1024:
            raise ValueError("Installer archive exceeds the supported size limits.")
        for item in items:
            if stat.S_ISLNK(item.external_attr >> 16):
                raise ValueError(f"Installer archive contains a symbolic link: {item.filename}")
            member = (root / item.filename).resolve()
            if member != root and root not in member.parents:
                raise ValueError(f"Installer archive contains an unsafe path: {item.filename}")
        package.extractall(root)


def install(app_dir: Path, desktop_shortcut: bool) -> str | None:
    archive = payload_path()
    if not archive.is_file():
        raise FileNotFoundError("The application payload is missing from the setup package.")
    user_programs = (Path(os.environ["LOCALAPPDATA"]) / "Programs").resolve()
    app_dir = app_dir.resolve()
    if app_dir == user_programs or user_programs not in app_dir.parents:
        raise ValueError("For safety, install only inside your per-user Local AppData\\Programs folder.")

    app_dir.parent.mkdir(parents=True, exist_ok=True)
    suffix = uuid.uuid4().hex
    stage = app_dir.with_name(f"{app_dir.name}.installing-{suffix}")
    backup = app_dir.with_name(f"{app_dir.name}.backup-{suffix}")
    stage.mkdir()
    try:
        extract_payload(archive, stage)
        if app_dir.exists():
            app_dir.rename(backup)
        try:
            stage.rename(app_dir)
        except Exception:
            if backup.exists() and not app_dir.exists():
                backup.rename(app_dir)
            raise
        if backup.exists():
            try:
                shutil.rmtree(backup)
            except OSError:
                pass
        register_uninstaller(app_dir)
        try:
            create_shortcuts(app_dir, desktop_shortcut)
        except Exception as exc:
            return f"Installed, but Windows could not create shortcuts: {exc}"
        return None
    finally:
        if stage.exists():
            shutil.rmtree(stage, ignore_errors=True)


class Installer:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        root.title(f"{PRODUCT} Setup")
        root.geometry("570x290")
        root.resizable(False, False)
        root.configure(background="#edf2f8")
        self.destination = tk.StringVar(value=str(Path(os.environ["LOCALAPPDATA"]) / "Programs" / PRODUCT))
        self.desktop_shortcut = tk.BooleanVar(value=True)
        self.launch_after = tk.BooleanVar(value=True)
        self.status = tk.StringVar(value="Install for the current Windows user. Administrator rights are not required.")

        frame = ttk.Frame(root, padding=22)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Bacnet_CT_Tool", font=("Segoe UI Semibold", 20)).pack(anchor="w")
        ttk.Label(frame, text="BACnet/IP discovery and monitoring", foreground="#68778e").pack(anchor="w", pady=(2, 18))
        ttk.Label(frame, text="Install location").pack(anchor="w")
        row = ttk.Frame(frame)
        row.pack(fill="x", pady=(5, 14))
        ttk.Entry(row, textvariable=self.destination).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Browse…", command=self.browse).pack(side="left", padx=(8, 0))
        ttk.Checkbutton(frame, text="Create a desktop shortcut", variable=self.desktop_shortcut).pack(anchor="w")
        ttk.Checkbutton(frame, text="Launch Bacnet_CT_Tool after installation", variable=self.launch_after).pack(anchor="w", pady=(4, 12))
        ttk.Label(frame, textvariable=self.status, foreground="#68778e", wraplength=520).pack(anchor="w", pady=(2, 8))
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x")
        ttk.Button(buttons, text="Cancel", command=root.destroy).pack(side="right")
        self.install_button = ttk.Button(buttons, text="Install", command=self.run_install)
        self.install_button.pack(side="right", padx=(0, 8))

    def browse(self) -> None:
        selected = filedialog.askdirectory(parent=self.root, title="Select install folder",
                                           initialdir=self.destination.get(), mustexist=False)
        if selected:
            self.destination.set(str(Path(selected) / PRODUCT))

    def run_install(self) -> None:
        try:
            app_dir = Path(self.destination.get().strip()).expanduser()
            self.install_button.configure(state="disabled")
            self.status.set("Installing application files…")
            self.root.update_idletasks()
            warning = install(app_dir, self.desktop_shortcut.get())
        except Exception as exc:
            self.install_button.configure(state="normal")
            self.status.set("Installation did not complete.")
            messagebox.showerror(f"{PRODUCT} Setup", str(exc), parent=self.root)
            return
        if self.launch_after.get():
            try:
                subprocess.Popen([str(app_dir / "Bacnet_CT_Tool.exe")], cwd=app_dir)
            except OSError as exc:
                messagebox.showwarning(f"{PRODUCT} Setup", f"Installed, but could not launch the app:\n{exc}", parent=self.root)
        if warning:
            messagebox.showwarning(f"{PRODUCT} Setup", warning, parent=self.root)
        else:
            messagebox.showinfo(f"{PRODUCT} Setup", f"Installed for this user at:\n{app_dir}", parent=self.root)
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    Installer(root)
    root.mainloop()


if __name__ == "__main__":
    main()
