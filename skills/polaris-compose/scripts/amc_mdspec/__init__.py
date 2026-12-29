"""Academic Markdown Composer QA linter (`amc_mdspec`).

Zero-dependency Python 3.10+ stdlib package implementing a single-pass Markdown
lexer and modular checkers: KaTeX/CommonMark, clickable citations, `amc-spec`
code contracts, pluggable project invariants, document hygiene, and optional
writing advisories.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal, Sequence

Severity = Literal["error", "warning"]


@dataclass(frozen=True)
class Finding:
    file: str
    line: int
    severity: Severity
    rule_id: str
    message: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class FileReport:
    file: str
    tier: str | None
    tier_source: str
    findings: list[Finding] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    citation_stats: dict[str, Any] = field(default_factory=dict)
    citation_metadata_status: str = "none"
    derivation_status: str = "undeclared"
    derivation_stats: dict[str, Any] = field(default_factory=dict)

    @property
    def error_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == "error")

    @property
    def warning_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == "warning")

    def to_dict(self) -> dict[str, Any]:
        return {
            "file": self.file,
            "tier": self.tier,
            "tier_source": self.tier_source,
            "errors": self.error_count,
            "warnings": self.warning_count,
            "tags": list(self.tags),
            "citation_stats": dict(self.citation_stats),
            "citation_metadata_status": self.citation_metadata_status,
            "derivation_status": self.derivation_status,
            "derivation_stats": dict(self.derivation_stats),
            "findings": [f.to_dict() for f in self.findings],
        }


from .citations import check_citations, load_citation_ledger, load_research_evidence  # noqa: E402
from .contract import check_contract  # noqa: E402
from .derivation import check_derivation, load_derivation_ledger  # noqa: E402
from .hygiene import check_hygiene, collect_secret_values, redact_findings  # noqa: E402
from .invariants import check_invariants, load_project_config  # noqa: E402
from .katex import check_katex  # noqa: E402
from .lex import lex_markdown  # noqa: E402
from .writing import check_writing  # noqa: E402

DEFAULT_EXCLUDES: tuple[str, ...] = (
    "docs/references",
    ".git",
    "__pycache__",
    "node_modules",
    ".venv",
    "venv",
    "build",
    "dist",
)


def _rel_display(path: Path, repo_root: Path) -> str:
    try:
        return path.resolve().relative_to(repo_root.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def audit_file(
    path: str | Path,
    *,
    repo_root: str | Path | None = None,
    tier_override: str | None = None,
    config_path: str | Path | None = None,
    skip_invariants: bool = False,
    advisory: bool = False,
    require_docs_tier: bool = False,
    citations_path: str | Path | None = None,
    require_verified_citations: bool = False,
    require_claim_audit: bool = False,
    derivations_path: str | Path | None = None,
    require_derivation_chain: bool = False,
    require_verified_derivations: bool = False,
) -> FileReport:
    """Run all Markdown specification checkers on a single file."""
    doc_path = Path(path).resolve()
    root = Path(repo_root).resolve() if repo_root is not None else doc_path.parent
    rel_path = _rel_display(doc_path, root)

    raw_bytes = doc_path.read_bytes()
    try:
        raw_text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        override_active = bool(tier_override and tier_override != "auto")
        return FileReport(
            file=rel_path,
            tier=tier_override if override_active else None,
            tier_source="cli_override" if override_active else "undeclared",
            findings=[
                Finding(
                    file=rel_path,
                    line=1,
                    severity="error",
                    rule_id="INVALID_UTF8",
                    message=f"File is not valid UTF-8 ({exc.reason} at byte {exc.start}).",
                )
            ],
        )

    cfg, config_findings = load_project_config(root, config_path)
    req_docs = bool(require_docs_tier or cfg.get("require_docs_tier", False))
    lexed = lex_markdown(raw_text)

    findings: list[Finding] = list(config_findings)
    findings.extend(check_hygiene(lexed, doc_path=doc_path, rel_path=rel_path))

    tier, tier_source, contract_findings, contract_obj = check_contract(
        lexed,
        rel_path=rel_path,
        repo_root=root,
        tier_override=tier_override,
        require_docs_tier=req_docs,
    )
    findings.extend(contract_findings)

    katex_findings, tags = check_katex(lexed, rel_path=rel_path)
    findings.extend(katex_findings)

    ledger, ledger_findings = load_citation_ledger(root, citations_path)
    findings.extend(ledger_findings)
    evidence_entries, evidence_findings = load_research_evidence(root)
    req_verified = bool(require_verified_citations or cfg.get("require_verified_citations", False))
    req_claim = bool(require_claim_audit or cfg.get("require_claim_audit", False))
    ttl_days = int(cfg.get("citation_cache_ttl_days", 180))
    cit_findings, cit_stats = check_citations(
        lexed,
        rel_path=rel_path,
        tier=tier,
        contract_obj=contract_obj,
        ledger=ledger,
        evidence_entries=evidence_entries,
        evidence_findings=evidence_findings,
        require_verified_citations=req_verified,
        require_claim_audit=req_claim,
        cache_ttl_days=ttl_days,
    )
    findings.extend(cit_findings)

    deriv_ledger, deriv_ledger_findings = load_derivation_ledger(root, derivations_path)
    findings.extend(deriv_ledger_findings)
    req_chain = bool(require_derivation_chain or cfg.get("require_derivation_chain", False))
    req_deriv_ver = bool(require_verified_derivations or cfg.get("require_verified_derivations", False))
    deriv_findings, deriv_stats = check_derivation(
        lexed,
        rel_path=rel_path,
        tier=tier,
        contract_obj=contract_obj,
        repo_root=root,
        ledger=deriv_ledger,
        require_derivation_chain=req_chain,
        require_verified_derivations=req_deriv_ver,
    )
    findings.extend(deriv_findings)

    if not skip_invariants:
        findings.extend(check_invariants(lexed, rel_path=rel_path, config=cfg))

    if advisory:
        findings.extend(check_writing(lexed, rel_path=rel_path, tier=tier, contract_obj=contract_obj))

    secret_values = collect_secret_values(lexed)
    if secret_values:
        findings = redact_findings(findings, secret_values)

    findings.sort(key=lambda item: (item.line, 0 if item.severity == "error" else 1, item.rule_id))

    return FileReport(
        file=rel_path,
        tier=tier,
        tier_source=tier_source,
        findings=findings,
        tags=tags,
        citation_stats=cit_stats,
        citation_metadata_status=str(cit_stats.get("citation_metadata_status", "none")),
        derivation_status=str(deriv_stats.get("status", "undeclared")),
        derivation_stats=deriv_stats,
    )


def _is_excluded(md_path: Path, target_dir: Path, excludes: Sequence[str]) -> bool:
    try:
        rel_parts = md_path.relative_to(target_dir).parts
    except ValueError:
        rel_parts = md_path.parts
    resolved_posix = md_path.resolve().as_posix()
    raw_posix = md_path.as_posix().lstrip("./")
    for ex in excludes:
        ex_norm = str(ex).replace("\\", "/").strip("/")
        if not ex_norm:
            continue
        if "/" in ex_norm:
            if (
                f"/{ex_norm}/" in resolved_posix
                or raw_posix.startswith(f"{ex_norm}/")
                or f"/{ex_norm}/" in f"/{raw_posix}"
            ):
                return True
        elif ex_norm in rel_parts:
            return True
    return False


def discover_markdown_files(
    paths: Sequence[str | Path],
    *,
    excludes: Sequence[str] = DEFAULT_EXCLUDES,
) -> list[Path]:
    """Expand file/directory targets into a deterministic sorted list of `.md` files."""
    discovered: list[Path] = []
    seen: set[Path] = set()

    for raw in paths:
        target = Path(raw)
        if not target.exists():
            raise FileNotFoundError(f"Path does not exist: {raw}")
        if target.is_file():
            resolved = target.resolve()
            if resolved not in seen:
                seen.add(resolved)
                discovered.append(resolved)
        elif target.is_dir():
            for md in sorted(target.rglob("*.md")):
                if _is_excluded(md, target, excludes):
                    continue
                resolved = md.resolve()
                if resolved not in seen:
                    seen.add(resolved)
                    discovered.append(resolved)

    return discovered


def audit_paths(
    paths: Sequence[str | Path],
    *,
    repo_root: str | Path | None = None,
    tier_override: str | None = None,
    excludes: Sequence[str] = DEFAULT_EXCLUDES,
    config_path: str | Path | None = None,
    skip_invariants: bool = False,
    advisory: bool = False,
    require_docs_tier: bool = False,
    citations_path: str | Path | None = None,
    require_verified_citations: bool = False,
    require_claim_audit: bool = False,
    derivations_path: str | Path | None = None,
    require_derivation_chain: bool = False,
    require_verified_derivations: bool = False,
) -> list[FileReport]:
    """Audit all `.md` files under the given paths."""
    merged_excludes = list(excludes)
    if repo_root is not None:
        cfg, _cfg_findings = load_project_config(Path(repo_root).resolve(), config_path)
        extra = cfg.get("excludes", [])
        if isinstance(extra, list):
            merged_excludes.extend(str(item) for item in extra if str(item).strip())
    excludes_tuple = tuple(dict.fromkeys(merged_excludes))
    files = discover_markdown_files(paths, excludes=excludes_tuple)
    return [
        audit_file(
            md,
            repo_root=repo_root,
            tier_override=tier_override,
            config_path=config_path,
            skip_invariants=skip_invariants,
            advisory=advisory,
            require_docs_tier=require_docs_tier,
            citations_path=citations_path,
            require_verified_citations=require_verified_citations,
            require_claim_audit=require_claim_audit,
            derivations_path=derivations_path,
            require_derivation_chain=require_derivation_chain,
            require_verified_derivations=require_verified_derivations,
        )
        for md in files
    ]


__all__ = [
    "DEFAULT_EXCLUDES",
    "FileReport",
    "Finding",
    "Severity",
    "audit_file",
    "audit_paths",
    "discover_markdown_files",
]
