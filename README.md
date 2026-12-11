# BACnet Local Tool

A Python tool for discovering BACnet/IP devices, browsing BACnet objects, reading live values, and optionally researching vendor integration protocols.

## Features

- BACnet/IP `Who-Is` / `I-Am` discovery with configurable local interface, broadcast, UDP port, and timeout.
- ASHRAE vendor ID name lookup with a local cache.
- GUI object directory with `objectName`, `presentValue`, status flags, and vendor point hints.
- Selected-object inspection for properties such as `units`, `reliability`, `outOfService`, state text, and event state when supported.
- Configurable BACnet point polling that emits JSON Lines.
- Optional vendor protocol research through Brave Search (`BRAVE_SEARCH_API_KEY`).
- Windows launchers that create or repair the virtual environment and install required packages.

## Quick start (Windows)

1. Install Python 3.11 or newer.
2. Double-click [`run-bacnet-gui.cmd`](run-bacnet-gui.cmd) to launch the graphical interface. The first start prepares `.venv` and installs dependencies.
3. Enter the IPv4 address/CIDR of the network adapter connected to the BACnet network, then click **Discover devices**.
4. Select a device to load its object directory. The list reads object names and present values serially with bounded timeouts; use **Refresh object list** to update them.

For command-line use, run `run-bacnet.cmd --help` or see [GUIA.md](GUIA.md) for setup, discovery, polling, troubleshooting, and network notes.

## Build the Windows installer

Install the pinned build tools, then run the build script:

```powershell
.\.venv\Scripts\python.exe -m pip install -r packaging\requirements-build.txt
.\packaging\build_windows.ps1
```

The installer is a self-contained Windows executable at `dist/Bacnet_CT_Tool_Setup.exe`; a SHA-256 file and SPDX 2.3 runtime SBOM are generated alongside/in the packaged app. It installs per user under Local AppData and does not require administrator rights. The output is currently unsigned; see [SECURITY.md](SECURITY.md) and [SECURITY_ASSESSMENT.md](SECURITY_ASSESSMENT.md) for the security design, limitations, and release checklist.

## Install from source

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
```

The package provides `bacnet-tool` and `bacnet-gui` entry points. Tkinter is included with most standard Windows Python installations.

## Network requirements

Allow BACnet/IP UDP traffic on port `47808` (`0xBAC0`) or the configured port. Select the adapter attached to the control network. Local broadcasts do not cross IP subnets; routed discovery requires a configured BBMD/Foreign Device arrangement or network routing support. See [GUIA.md](GUIA.md) for firewall and controller-load guidance.

## Vendor mapping notes

The GUI contains user-supplied point mapping hints for CAREL, Saia PCD, Riello UPS, and WAGO. Instance conventions can vary by firmware and project configuration. Treat a displayed reference as a candidate and verify it in the controller's engineering tool and product documentation. A BACnet object name or present value is read from the device; the vendor hint is not.

## Optional protocol research

Vendor protocol research requires a Brave Search API key. Set `BRAVE_SEARCH_API_KEY` and use `--vendor-intel`. Search results are leads to vendor documents, not proof that a specific model and firmware support a protocol. BACnet discovery and reads do not require this key.

## Security

The app is read-only on BACnet, uses no automatic firewall changes, and keeps online vendor research off until the operator opts in. That feature sends vendor and model search terms to Brave Search. BACnet/IP traffic should stay inside a trusted, segmented control network. Report vulnerabilities privately as described in [SECURITY.md](SECURITY.md).

## License

This project is distributed under the [MIT License](LICENSE). GitHub recognizes the standard root-level `LICENSE` file and displays the detected license on the repository page.
