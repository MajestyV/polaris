"""Custom setuptools build hook to bundle POLARIS plugin/skill payload into non-editable wheels."""

from __future__ import annotations

import shutil
from pathlib import Path

from setuptools import setup
from setuptools.command.build_py import build_py as _build_py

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

_IGNORE = shutil.ignore_patterns(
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


class build_py(_build_py):
    """Copy plugin/skill payload into `polaris_cli/_bundle` during non-editable builds."""

    def initialize_options(self) -> None:
        super().initialize_options()
        self._bundled_outputs: list[str] = []

    def run(self) -> None:
        super().run()
        if getattr(self, "editable_mode", False):
            return
        repo_root = Path(__file__).resolve().parent
        bundle_root = Path(self.build_lib) / "polaris_cli" / "_bundle"
        if bundle_root.exists():
            shutil.rmtree(bundle_root)
        bundle_root.mkdir(parents=True, exist_ok=True)
        self._bundled_outputs = []
        for item in _PLUGIN_ITEMS:
            src = repo_root / item
            if not src.exists():
                continue
            dst = bundle_root / item
            if src.is_dir():
                shutil.copytree(src, dst, ignore=_IGNORE)
                for fpath in sorted(dst.rglob("*")):
                    if fpath.is_file():
                        self._bundled_outputs.append(str(fpath))
            else:
                shutil.copy2(src, dst)
                self._bundled_outputs.append(str(dst))

    def get_outputs(self, include_bytecode: bool = True) -> list[str]:
        return list(super().get_outputs(include_bytecode=include_bytecode)) + list(self._bundled_outputs)


setup(cmdclass={"build_py": build_py})
