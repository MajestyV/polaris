#!/usr/bin/env python3
"""Thin wrapper that forwards arguments to `amc.py lint`."""

from __future__ import annotations

import sys
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from amc import main  # noqa: E402


def run(argv: list[str] | None = None) -> int:
    forwarded = sys.argv[1:] if argv is None else argv
    return main(["lint", *forwarded])


if __name__ == "__main__":
    raise SystemExit(run())
