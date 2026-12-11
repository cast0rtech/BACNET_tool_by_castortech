# Security policy

## Supported version

The latest published release is the supported version. Install updates only from the official repository or a release channel linked from it. Security updates are distributed as new releases; the application does not silently auto-update.

## Report a vulnerability

Please report suspected vulnerabilities privately through [GitHub Security Advisories](https://github.com/cast0rtech/BACNET_tool_by_castortech/security/advisories/new). Do not publish credentials, packet captures containing sensitive information, or a working exploit in a public issue. If private reporting is unavailable, contact the maintainer through the GitHub profile before disclosing technical details publicly.

Include the affected release, Windows version, impact, and steps to reproduce. The maintainer will acknowledge and assess reports as soon as reasonably possible; no fixed response-time SLA is currently offered.

## Security design and operational assumptions

- The application performs BACnet discovery and reads; it does not issue BACnet writes or change controller configuration.
- Discovery is initiated by the user and sends UDP broadcast traffic only on the selected interface/port.
- Vendor protocol web research is optional and disabled by default. When enabled, vendor/model search terms are sent to Brave Search. The API key is read from `BRAVE_SEARCH_API_KEY` and must not be committed or embedded in a build.
- BACnet/IP commonly lacks transport authentication and encryption. Operate only on trusted, segmented control networks and use vendor-supported secure transports and network controls where available.
- The installer is per-user and does not create firewall rules, services, scheduled tasks, or elevation requirements.
- Downloads should be verified with the SHA-256 checksum published alongside the installer. The current project does not have an Authenticode signing certificate; Windows may show an unknown-publisher warning until releases are signed.

## Vulnerability handling

Review dependency advisories and security reports for each release. Remediate affected dependencies, publish a fixed release, and notify users through the GitHub release notes. The project currently has no automated update mechanism; users need to install security releases themselves.
