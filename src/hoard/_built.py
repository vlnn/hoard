from __future__ import annotations

import json
import os

FILE = "version.json"
KERNEL = "hoard"


def package() -> str:
    return os.path.dirname(os.path.realpath(__file__))


def beside_the_package() -> str:
    return os.path.join(os.path.dirname(package()), FILE)


def versions(path: str | None = None) -> dict:
    try:
        with open(path or beside_the_package(), encoding="utf-8") as handle:
            found = json.load(handle)
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


# hoard.build names two versions in the file, the kernel's and the workflow's; a checkout has no such file
def workflow_version(path: str | None = None) -> str:
    return next((str(version) for name, version in versions(path).items() if name != KERNEL), "")
