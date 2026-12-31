"""Cross-platform one-command installer for POLARIS plugin and standalone skills."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any

_IGNORE_PATTERNS = shutil.ignore_patterns(
    "__pycache__",
    "*.pyc",
    "*.pyo",
    ".git",
    ".pytest_cache",
    "*.egg-info",
    "dist",
    "build",
    ".DS_Store",
    "Thumbs.db",
)

_PLUGIN_ITEMS: tuple[str, ...] = (
    "plugin.json",
    "README.md",
    "LICENSE",
    "NOTICE.md",
    ".gitattributes",
    "assets",
    "skills",
    "agents",
    "rules",
    "evals",
)

_SKILL_NAMES: tuple[str, ...] = ("polaris", "polaris-ideate", "polaris-compose", "polaris-audit")


def _bundled_payload_root() -> Path | None:
    """Return the wheel-bundled plugin/skill payload root when installed via `pip install .`."""
    candidate = Path(__file__).resolve().parent / "_bundle"
    if (candidate / "plugin.json").is_file() and (candidate / "skills").is_dir():
        return candidate
    return None


def detect_source_root(explicit: Path | None = None) -> Path:
    """Locate the POLARIS payload root containing `plugin.json` and `skills/`."""
    if explicit is not None:
        root = explicit.resolve()
        if (root / "plugin.json").is_file() and (root / "skills").is_dir():
            return root
        raise FileNotFoundError(f"POLARIS source root missing plugin.json or skills/: {root}")

    env_home = os.environ.get("POLARIS_HOME", "").strip()
    if env_home:
        env_root = Path(env_home).expanduser().resolve()
        if (env_root / "plugin.json").is_file() and (env_root / "skills").is_dir():
            return env_root

    candidate = Path(__file__).resolve().parents[1]
    if (candidate / "plugin.json").is_file() and (candidate / "skills").is_dir():
        return candidate

    cwd = Path.cwd().resolve()
    if (cwd / "plugin.json").is_file() and (cwd / "skills").is_dir():
        return cwd

    bundled = _bundled_payload_root()
    if bundled is not None:
        return bundled

    raise FileNotFoundError(
        "Could not locate POLARIS repository root or bundled wheel payload (plugin.json + skills/). "
        "Run from a POLARIS git clone, set POLARIS_HOME, or pass --source <path>."
    )


def default_target_dir(*, mode: str, platform_name: str = "antigravity", cwd: Path | None = None) -> Path:
    """Compute cross-platform install destination without POSIX symlink assumptions."""
    home = Path.home()
    if mode == "plugin":
        return home / ".gemini" / "config" / "plugins" / "polaris"
    if mode == "project":
        base = (cwd or Path.cwd()).resolve()
        return base / ".agents" / "skills"
    if mode == "skills":
        if platform_name == "claude":
            return home / ".claude" / "skills"
        if platform_name == "codex":
            return home / ".codex" / "skills"
        if platform_name == "agents":
            return home / ".agents" / "skills"
        return home / ".gemini" / "config" / "skills"
    raise ValueError(f"Unsupported install mode: {mode}")


def _copy_entry(src: Path, dst: Path, *, force: bool, dry_run: bool) -> str:
    if src.resolve() == dst.resolve():
        return "in-place"
    if dst.exists() and not force:
        raise FileExistsError(f"Destination already exists: {dst} (pass --force to overwrite)")
    if dry_run:
        return "would-copy"
    if dst.exists():
        if dst.is_dir() and not dst.is_symlink():
            shutil.rmtree(dst)
        else:
            dst.unlink()
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        shutil.copytree(src, dst, ignore=_IGNORE_PATTERNS)
    else:
        shutil.copy2(src, dst)
    return "copied"


def install_polaris(
    *,
    mode: str = "plugin",
    platform_name: str = "antigravity",
    target: Path | None = None,
    source: Path | None = None,
    force: bool = False,
    dry_run: bool = False,
    cwd: Path | None = None,
) -> dict[str, Any]:
    """Install POLARIS as an Antigravity plugin or as standalone portable skills."""
    src_root = detect_source_root(source)
    dest_root = (target.resolve() if target is not None else default_target_dir(mode=mode, platform_name=platform_name, cwd=cwd))
    actions: list[dict[str, str]] = []

    if mode == "plugin":
        if src_root.resolve() == dest_root.resolve():
            return {
                "ok": True,
                "mode": mode,
                "source": src_root.as_posix(),
                "target": dest_root.as_posix(),
                "status": "already-in-place",
                "actions": [],
            }
        if not dry_run:
            dest_root.mkdir(parents=True, exist_ok=True)
        for item in _PLUGIN_ITEMS:
            s_item = src_root / item
            if not s_item.exists():
                continue
            d_item = dest_root / item
            status = _copy_entry(s_item, d_item, force=force, dry_run=dry_run)
            actions.append({"item": item, "target": d_item.as_posix(), "status": status})
    elif mode in ("skills", "project"):
        if not dry_run:
            dest_root.mkdir(parents=True, exist_ok=True)
        for skill in _SKILL_NAMES:
            s_dir = src_root / "skills" / skill
            if not s_dir.is_dir():
                continue
            d_dir = dest_root / skill
            status = _copy_entry(s_dir, d_dir, force=force, dry_run=dry_run)
            actions.append({"item": f"skills/{skill}", "target": d_dir.as_posix(), "status": status})
    else:
        raise ValueError(f"Unsupported install mode: {mode}")

    return {
        "ok": True,
        "mode": mode,
        "platform": platform_name,
        "source": src_root.as_posix(),
        "target": dest_root.as_posix(),
        "dry_run": dry_run,
        "actions": actions,
    }
