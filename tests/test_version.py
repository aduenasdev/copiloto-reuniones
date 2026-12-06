"""La versión del paquete coincide con la de pyproject.toml (Commitizen sube las dos)."""

from __future__ import annotations

import tomllib
from pathlib import Path

import meeting_copilot

ROOT = Path(__file__).resolve().parents[1]


def test_version_igual_en_paquete_y_pyproject() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert meeting_copilot.__version__ == project["version"]
