#!/usr/bin/env python3
"""Standalone zero-dependency POLARIS Compose CLI entry point."""

from __future__ import annotations

import sys
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from amc_mdspec.cli import build_parser, detect_repo_root, main, run_lint_argv  # noqa: E402,F401

if __name__ == "__main__":
    raise SystemExit(main())
