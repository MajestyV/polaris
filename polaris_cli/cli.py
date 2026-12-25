#!/usr/bin/env python3
"""Top-level `polaris` console entry point (pure Python standard library)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

try:
    from polaris_cli._mdspec.cli import _ensure_utf8_stdio, main as compose_main
except ModuleNotFoundError as exc:  # Direct invocation from a git clone without pip install
    if exc.name not in ("polaris_cli._mdspec", "polaris_cli._mdspec.cli"):
        raise
    _SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "skills" / "polaris-compose" / "scripts"
    if _SCRIPTS_DIR.is_dir() and str(_SCRIPTS_DIR) not in sys.path:
        sys.path.insert(0, str(_SCRIPTS_DIR))
    from amc_mdspec.cli import _ensure_utf8_stdio, main as compose_main

from .installer import install_polaris


def _cmd_install(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="polaris install",
        description="Install POLARIS as an Antigravity plugin or as portable standalone skills.",
    )
    parser.add_argument(
        "--mode",
        choices=("plugin", "skills", "project"),
        default="plugin",
        help="Install as Antigravity plugin (default), global standalone skills, or project .agents/skills.",
    )
    parser.add_argument(
        "--platform",
        choices=("antigravity", "claude", "codex", "agents"),
        default="antigravity",
        help="Target host layout when --mode skills is selected.",
    )
    parser.add_argument("--target", default=None, help="Explicit destination directory override.")
    parser.add_argument("--source", default=None, help="Explicit POLARIS clone root override.")
    parser.add_argument("--force", action="store_true", help="Overwrite an existing installation.")
    parser.add_argument("--dry-run", action="store_true", help="Report planned copy operations without writing.")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON.")
    args = parser.parse_args(argv)

    try:
        result = install_polaris(
            mode=args.mode,
            platform_name=args.platform,
            target=Path(args.target) if args.target else None,
            source=Path(args.source) if args.source else None,
            force=args.force,
            dry_run=args.dry_run,
        )
    except (FileExistsError, FileNotFoundError, OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.json:
        sys.stdout.write(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    else:
        print(f"mode: {result['mode']}")
        print(f"source: {result['source']}")
        print(f"target: {result['target']}")
        if result.get("status") == "already-in-place":
            print("status: already installed in-place")
        else:
            for act in result.get("actions", []):
                print(f"  {act['status']}: {act['item']} -> {act['target']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    _ensure_utf8_stdio()
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] == "install":
        return _cmd_install(args[1:])
    return int(compose_main(args))


if __name__ == "__main__":
    raise SystemExit(main())
