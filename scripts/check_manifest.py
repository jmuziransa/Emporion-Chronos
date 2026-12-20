#!/usr/bin/env python3
"""check_manifest.py — the build-manifest rule (Plan §47.4).

The dependency inventory lives in THIRD-PARTY-NOTICES.md. This script parses
every requirements file / package.json the repo declares, and fails if any
dependency is not named in the inventory. A new dependency's PR must name its
license row and justification — CI enforces it.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NOTICES = ROOT / "THIRD-PARTY-NOTICES.md"

# Requirements files whose packages must appear in the inventory. The dev file
# is included on purpose: pytest and ruff execute inside CI, so they are part of
# the build even though they never ship in the image.
REQUIREMENTS = [ROOT / "backend" / "requirements.txt",
                ROOT / "backend" / "requirements-dev.txt"]
# package.json files (sidecar / frontend) whose deps must appear
PACKAGE_JSONS = [p for p in (ROOT / "sidecar", ROOT / "frontend") if (p / "package.json").is_file()]

# Extra names accepted in the inventory per package (backticks in the notices file)
KNOWN_ALIASES = {
    "python-multipart": "multipart",
    "sse-starlette": "sse-starlette",
    "pyjwt": "pyjwt",
}


def inventory_names() -> set[str]:
    text = NOTICES.read_text(encoding="utf-8").lower()
    # scoped npm names (`@types/node`) are inventory entries too
    return set(re.findall(r"`([a-z0-9_.@/\-]+)`", text))


def check() -> list[str]:
    problems: list[str] = []
    inv = inventory_names()

    for req in REQUIREMENTS:
        if not req.is_file():
            continue
        for line in req.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or line.startswith("-"):
                continue
            name = re.split(r"[<>=!~\[; ]", line)[0].lower()
            if name and name not in inv and KNOWN_ALIASES.get(name, name) not in inv:
                problems.append(f"{req.relative_to(ROOT)}: '{name}' not named in THIRD-PARTY-NOTICES.md")

    for pkg in PACKAGE_JSONS:
        import json
        data = json.loads((pkg / "package.json").read_text(encoding="utf-8"))
        for section in ("dependencies", "devDependencies"):
            for name in (data.get(section) or {}):
                if name.lower() not in inv:
                    problems.append(
                        f"{(pkg / 'package.json').relative_to(ROOT)}: '{name}' "
                        f"({section}) not named in THIRD-PARTY-NOTICES.md"
                    )
    return problems


if __name__ == "__main__":
    issues = check()
    if issues:
        print("BUILD MANIFEST CHECK FAILED (Plan §47.4 — nothing enters the runtime")
        print("without a row that names its license and its reason):")
        for i in issues:
            print(f"  - {i}")
        sys.exit(1)
    print("build manifest check passed — every declared dependency is inventoried.")
