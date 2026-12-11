"""Write a compact SPDX 2.3 SBOM for the frozen app and runtime dependency closure."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from importlib import metadata
from pathlib import Path
import re
import sys
from uuid import uuid4

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name


def package_spdx_id(name: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9.-]+", "-", name)
    return f"SPDXRef-Package-{safe}"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--version", default="0.1.0")
    args = parser.parse_args()

    installed = {
        canonicalize_name(dist.metadata["Name"]): dist
        for dist in metadata.distributions()
        if dist.metadata.get("Name")
    }
    roots = ["bacpypes3", "httpx"]
    closure: dict[str, metadata.Distribution] = {}
    edges: set[tuple[str, str]] = set()
    pending = list(roots)
    while pending:
        name = canonicalize_name(pending.pop())
        if name in closure:
            continue
        dist = installed.get(name)
        if dist is None:
            raise SystemExit(f"Required runtime dependency is not installed: {name}")
        closure[name] = dist
        for raw_requirement in dist.requires or []:
            requirement = Requirement(raw_requirement)
            if requirement.marker is not None and not requirement.marker.evaluate():
                continue
            dependency = canonicalize_name(requirement.name)
            edges.add((name, dependency))
            if dependency not in closure:
                pending.append(dependency)

    app_id = "SPDXRef-Package-Bacnet-CT-Tool"
    packages = [{
        "name": "Bacnet_CT_Tool",
        "SPDXID": app_id,
        "versionInfo": args.version,
        "downloadLocation": "NOASSERTION",
        "filesAnalyzed": False,
        "licenseConcluded": "NOASSERTION",
        "licenseDeclared": "MIT",
        "copyrightText": "Copyright (c) 2026 cast0rtech",
        "primaryPackagePurpose": "APPLICATION",
    }]
    packages.extend([
        {
            "name": "CPython Runtime",
            "SPDXID": "SPDXRef-Package-CPython",
            "versionInfo": sys.version.split()[0],
            "downloadLocation": "NOASSERTION",
            "filesAnalyzed": False,
            "licenseConcluded": "NOASSERTION",
            "licenseDeclared": "Python-2.0",
            "copyrightText": "NOASSERTION",
            "primaryPackagePurpose": "RUNTIME",
        },
        {
            "name": "PyInstaller Bootloader",
            "SPDXID": "SPDXRef-Package-PyInstaller-Bootloader",
            "versionInfo": metadata.version("pyinstaller"),
            "downloadLocation": "NOASSERTION",
            "filesAnalyzed": False,
            "licenseConcluded": "NOASSERTION",
            "licenseDeclared": "NOASSERTION",
            "copyrightText": "NOASSERTION",
            "primaryPackagePurpose": "RUNTIME",
        },
    ])
    relationships = []
    for name in sorted(closure):
        dist = closure[name]
        package_id = package_spdx_id(name)
        packages.append({
            "name": dist.metadata["Name"],
            "SPDXID": package_id,
            "versionInfo": dist.version,
            "downloadLocation": "NOASSERTION",
            "filesAnalyzed": False,
            "licenseConcluded": "NOASSERTION",
            "licenseDeclared": "NOASSERTION",
            "copyrightText": "NOASSERTION",
            "externalRefs": [{
                "referenceCategory": "PACKAGE-MANAGER",
                "referenceType": "purl",
                "referenceLocator": f"pkg:pypi/{canonicalize_name(dist.metadata['Name'])}@{dist.version}",
            }],
        })
    for root in roots:
        relationships.append({"spdxElementId": app_id, "relationshipType": "DEPENDS_ON",
                              "relatedSpdxElement": package_spdx_id(canonicalize_name(root))})
    relationships.extend([
        {"spdxElementId": app_id, "relationshipType": "DEPENDS_ON", "relatedSpdxElement": "SPDXRef-Package-CPython"},
        {"spdxElementId": app_id, "relationshipType": "DEPENDS_ON", "relatedSpdxElement": "SPDXRef-Package-PyInstaller-Bootloader"},
    ])
    for source, target in sorted(edges):
        relationships.append({"spdxElementId": package_spdx_id(source), "relationshipType": "DEPENDS_ON",
                              "relatedSpdxElement": package_spdx_id(target)})

    document = {
        "spdxVersion": "SPDX-2.3",
        "dataLicense": "CC0-1.0",
        "SPDXID": "SPDXRef-DOCUMENT",
        "name": "Bacnet_CT_Tool",
        "documentNamespace": f"https://github.com/cast0rtech/BACNET_tool_by_castortech/spdx/{uuid4()}",
        "creationInfo": {
            "creators": ["Tool: Bacnet_CT_Tool SBOM generator"],
            "created": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        },
        "packages": packages,
        "relationships": relationships,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote SBOM with {len(packages) - 1} runtime dependencies: {args.output}")


if __name__ == "__main__":
    main()
