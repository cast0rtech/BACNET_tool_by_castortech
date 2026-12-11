# Security assessment — Bacnet_CT_Tool

## Product and intended use

Bacnet_CT_Tool is a Windows desktop utility for operator-initiated BACnet/IP discovery, object browsing, and monitoring. It sends `Who-Is` broadcasts on an interface selected by the user and reads BACnet properties from discovered controllers. It does not write BACnet properties or actuate equipment. Optional online vendor research queries Brave Search using vendor and model names. It is intended for trusted building-control networks, not direct exposure to the public internet.

This is an initial engineering risk record, not an independent penetration test, conformity assessment, EU declaration of conformity, or CE marking. The product's legal classification and market-placement obligations require review against the actual distribution and commercial model, intended use, and applicable EU rules.

## Threats and controls

| Threat | Current control | Remaining action / limitation |
| --- | --- | --- |
| Unintended network discovery | No scan until the operator clicks Discover; selected local interface and optional broadcast are visible. | Deploy behind a controlled VLAN; confirm the broadcast address before scanning. |
| Controller overload | Directory property reads are serial with bounded timeouts; polling exposes interval, timeout, concurrency, and retry options. | Start with low concurrency and long intervals; large object lists can still take time. |
| Unauthenticated BACnet/IP traffic | The tool is read-only and has no write operation. | BACnet/IP itself may not provide authentication or encryption; isolate traffic and use BACnet/SC where supported. |
| Unwanted external data disclosure | Online research is opt-in and disabled by default; it sends vendor/model terms, not discovered IPs, object names, or point values. | Do not enable it for sensitive vendor/model inventories unless approved; protect the API key in the user's environment. |
| Malicious or compromised dependencies | Build from the declared Python dependencies and produce a SHA-256 checksum for the installer. | Review dependency advisories, generate/review an SBOM for each release, and sign releases with a managed code-signing certificate. |
| Tampered installer | Publish a SHA-256 checksum alongside the generated installer. | A checksum hosted with the file does not provide an independent trust anchor; Authenticode signing is not configured. |
| Vulnerability disclosure | `SECURITY.md` provides a private GitHub Security Advisory path. | Enable private vulnerability reporting in repository settings; monitor reports and establish a supported release period and response process. |
| Unsupported or dangerous configuration | User-supplied point mappings are labeled as hints; unavailable reads are reported. | Validate all field behavior against actual controller models and engineering documentation. |

## CRA readiness checklist (not a compliance claim)

- [x] Secure defaults: protocol research is off by default; no BACnet writes; per-user install; no automatic firewall opening or background service.
- [x] User-facing security instructions and reporting path: this record and `SECURITY.md`.
- [ ] Document and approve a product-specific cybersecurity risk assessment for the target market and operational lifetime.
- [ ] Establish the supported period, vulnerability triage, security-update cadence, coordinated disclosure workflow, and incident reporting ownership.
- [x] Generate an SPDX 2.3 SBOM for the packaged runtime dependency closure; review it and audit the complete dependency graph for every release.
- [ ] Configure GitHub private vulnerability reporting and verify the disclosure contact works.
- [ ] Sign the executable/installer and publish authenticated provenance/checksums through the release pipeline.
- [ ] Complete the applicable technical documentation, conformity assessment, declarations and marking before any market placement that requires them.

The EU Cyber Resilience Act (Regulation (EU) 2024/2847) requires risk-based secure design and vulnerability handling for products within scope. Its reporting obligations began applying on 11 September 2026; its main obligations apply from 11 December 2027. Free and open-source availability alone does not determine scope; the commercial activity and role in which software is supplied matter. Assess the current Commission guidance and seek qualified EU product-compliance advice before commercial distribution.

## Release checklist

1. Build on a clean, supported Windows environment from reviewed dependencies.
2. Run dependency and static/security reviews; do not publish a release with known exploitable vulnerabilities.
3. Test the installer, install/upgrade/uninstall paths, network discovery, and read-only behavior in an isolated BACnet test network.
4. Produce an SBOM, sign the executable/installer, and publish the signature/checksum with release notes.
5. Record release version, dependency versions, supported period, known limitations, and security fixes.
