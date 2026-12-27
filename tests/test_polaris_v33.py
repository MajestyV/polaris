"""POLARIS v3.3 provenance, citation, work-type, and advisory-writing tests."""

from __future__ import annotations

import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILL_ROOT = REPO_ROOT / "skills" / "polaris-compose"
SCRIPTS_DIR = SKILL_ROOT / "scripts"
DEMO_ROOT = REPO_ROOT / "examples" / "fused-ring-organic-semiconductors"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import amc  # noqa: E402
from amc_mdspec import audit_file  # noqa: E402
from amc_mdspec.citations import load_citation_ledger  # noqa: E402
from amc_mdspec.verify_citations import (  # noqa: E402
    export_bibtex,
    format_citation_from_record,
    verify_document_citations,
)

P3_RULES = frozenset(
    {
        "WRITING_EMPTY_IMAGE_ALT",
        "WRITING_CONSENSUS_WITHOUT_CITE",
        "WRITING_FIGURE_REF_MISMATCH",
        "WRITING_UNRESOLVED_TODO",
        "WRITING_TABLE_PRECISION_DRIFT",
        "WRITING_APPENDIX_REF_UNRESOLVED",
    }
)

FORBIDDEN_COPIED_STRINGS = (
    "cvpr.sty",
    r"\tablestyle",
    r"\shline",
    "#483e8c",
    "#1b76d2",
    "#dc8969",
    "60+ references",
    "Delete the page/volume",
    "Dropbox",
    "Overleaf",
    "Typefully",
)

SONG_LEDGER_RECORD = {
    "id": "arxiv:2011.13456",
    "doi": None,
    "arxiv": "2011.13456",
    "url": "https://arxiv.org/abs/2011.13456",
    "title": "Score-Based Generative Modeling through Stochastic Differential Equations",
    "first_author": "Song",
    "authors": ["Song, Y."],
    "year": 2021,
    "venue": "ICLR",
    "retracted": False,
    "published_doi": None,
    "source": "manual",
    "aliases": [],
    "claims": [],
}


def _lf(text: str) -> str:
    body = text.replace("\r\n", "\n").replace("\r", "\n")
    if not body.endswith("\n"):
        body += "\n"
    return body


def _rule_ids(report) -> set[str]:
    return {finding.rule_id for finding in report.findings}


def _findings_for(report, rule_id: str):
    return [finding for finding in report.findings if finding.rule_id == rule_id]


def _p3_ids(report) -> set[str]:
    return {finding.rule_id for finding in report.findings if finding.rule_id in P3_RULES}


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _fence(contract: dict) -> str:
    return "```amc-spec\n" + json.dumps(contract, indent=2) + "\n```\n"


def _ledger_payload(*records: dict) -> str:
    stamped = []
    for record in records:
        item = dict(record)
        item.setdefault("verified_at", _utc_now())
        stamped.append(item)
    return json.dumps({"schema": "amc.citations/v1", "records": stamped}, indent=2) + "\n"


def _manuscript_doc(body: str, extra: dict | None = None) -> str:
    contract = {"schema": "amc.spec/v1", "tier": "manuscript", "authority": "manuscript"}
    if extra:
        contract.update(extra)
    return _lf("# Manuscript\n\n" + body + "\n" + _fence(contract))


def _spec_contract(*, module_path: str, callables: list[str], extra: dict | None = None) -> dict:
    contract = {
        "schema": "amc.spec/v1",
        "tier": "spec",
        "authority": "executable",
        "modules": [{"path": module_path, "callables": callables}],
        "symbols": [{"name": "dt", "value": "0.001", "unit": "1", "code": "DT"}],
        "signs": [{"name": "forward_time", "convention": "t increases along the update."}],
        "acceptance": [{"id": "callable-bound", "criterion": "The callable exists."}],
    }
    if extra:
        contract.update(extra)
    return contract


def _spec_doc(contract: dict, body: str) -> str:
    return _lf("# Spec Page\n\n" + body + "\n" + _fence(contract))


def _doi_ref(num: int, *, doi: str, url: str, author: str = "Author", year: int = 2021, title: str = "Title of the work") -> str:
    return (
        f'<a id="ref-{num}"></a>[{num}] [{author}, A. {title}, *Journal* **1**, 1-2 ({year}), '
        f"doi:{doi}]({url})\n"
    )


def _arxiv_ref(num: int, *, arxiv: str, author: str = "Song", year: int = 2021, title: str = "Score-Based Generative Modeling") -> str:
    return (
        f'<a id="ref-{num}"></a>[{num}] [{author} et al., {title}, *ICLR* ({year}), '
        f"arXiv:{arxiv}](https://arxiv.org/abs/{arxiv})\n"
    )


class AmcMarkdownTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def write(self, rel: str, text: str) -> Path:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(_lf(text) if isinstance(text, str) else text, encoding="utf-8", newline="\n")
        return path

    def write_ledger(self, *records: dict) -> Path:
        return self.write(".amc/citations.json", _ledger_payload(*records))

    def audit(self, rel: str, text: str | None = None, **kwargs):
        path = self.root / rel
        if text is not None:
            self.write(rel, text)
        kwargs.setdefault("repo_root", self.root)
        return audit_file(path, **kwargs)

    def run_cli(self, argv: list[str]) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        from contextlib import redirect_stderr, redirect_stdout

        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = amc.main(argv)
        return code, stdout.getvalue(), stderr.getvalue()

    def write_dt_module(self, rel: str, body: str) -> Path:
        return self.write(rel, f"DT = 0.001\n{body}")


class V33ProvenanceAndDocsTests(AmcMarkdownTestCase):
    def test_notice_and_absorption_map_cite_guides_with_cc_by_provenance(self) -> None:
        notice = (REPO_ROOT / "NOTICE.md").read_text(encoding="utf-8")
        absorption = (SKILL_ROOT / "references" / "absorption-map.md").read_text(encoding="utf-8")
        for blob in (notice, absorption):
            self.assertIn("figure-guide", blob)
            self.assertIn("writing-guide", blob)
            self.assertIn("CC-BY 4.0", blob)
            self.assertIn("conceptual inspiration only", blob)

    def test_authoring_figures_routed_venue_neutral_and_no_escaping_links(self) -> None:
        figures = SKILL_ROOT / "references" / "authoring-figures.md"
        self.assertTrue(figures.is_file())
        skill = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("authoring-figures.md", skill)
        text = figures.read_text(encoding="utf-8")
        self.assertIn("domain-fluency.md", text)
        self.assertIn("Nature", text)
        self.assertIn("IEEE", text)
        self.assertIn("APS", text)
        self.assertRegex(text, r"ML|CV")
        self.assertNotRegex(text, r"(?i)always use Arial|must use Arial|Arial is required")
        self.assertIn("Never assume that", text)
        self.assertIn("table captions go below", text)

        escaping: list[str] = []
        for path in SKILL_ROOT.rglob("*"):
            if not path.is_file() or path.suffix.lower() not in {".md", ".py"}:
                continue
            body = path.read_text(encoding="utf-8")
            if "../../" in body:
                escaping.append(path.relative_to(SKILL_ROOT).as_posix())
        self.assertEqual(escaping, [])

    def test_license_contamination_grep_falsifier(self) -> None:
        roots = [
            REPO_ROOT / "NOTICE.md",
            REPO_ROOT / "skills",
            REPO_ROOT / "agents",
            REPO_ROOT / "rules",
            REPO_ROOT / "polaris_cli",
        ]
        hits: list[str] = []
        files: list[Path] = []
        for root in roots:
            if root.is_file():
                files.append(root)
            elif root.is_dir():
                files.extend(
                    path
                    for path in root.rglob("*")
                    if path.is_file() and path.suffix.lower() in {".md", ".py"}
                )
        for path in files:
            body = path.read_text(encoding="utf-8")
            for token in FORBIDDEN_COPIED_STRINGS:
                if token in body:
                    hits.append(f"{path.relative_to(REPO_ROOT).as_posix()}: {token}")
        self.assertEqual(hits, [])

    def test_isolated_compose_tree_strict_self_lint(self) -> None:
        isolated = self.root / "isolated_compose"
        shutil.copytree(SKILL_ROOT, isolated, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        proc = subprocess.run(
            [
                sys.executable,
                str(isolated / "scripts" / "polaris.py"),
                "lint",
                str(isolated),
                "--tier",
                "index",
                "--strict",
                "--skip-invariants",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("0 error(s), 0 warning(s)", proc.stdout)


class V33DeterministicCitationAndContractTests(AmcMarkdownTestCase):
    def test_duplicate_doi_normalized_including_case_and_resolver_prefix(self) -> None:
        body = (
            "See ([Author, 2021](#ref-1)) and ([Author, 2021](#ref-2)).\n\n"
            "## References\n\n"
            + _doi_ref(1, doi="10.1000/XYZ", url="https://doi.org/10.1000/XYZ")
            + _doi_ref(2, doi="10.1000/xyz", url="https://doi.org/10.1000/xyz")
        )
        report = self.audit("dup_doi.md", _manuscript_doc(body))
        findings = _findings_for(report, "DUPLICATE_REF_IDENTIFIER")
        self.assertTrue(findings, report.findings)
        self.assertTrue(all(item.severity == "error" for item in findings))

        mixed = (
            "See ([Author, 2021](#ref-1)) and ([Author, 2021](#ref-2)).\n\n"
            "## References\n\n"
            '<a id="ref-1"></a>[1] [Author, A. Title of the work, *Journal* **1**, 1-2 (2021), '
            "doi:10.1000/xyz](https://doi.org/10.1000/xyz)\n"
            '<a id="ref-2"></a>[2] [Author, A. Title of the work, *Journal* **1**, 1-2 (2021)]'
            "(https://doi.org/10.1000/xyz)\n"
        )
        mixed_report = self.audit("dup_doi_url.md", _manuscript_doc(mixed))
        self.assertIn("DUPLICATE_REF_IDENTIFIER", _rule_ids(mixed_report))

    def test_duplicate_arxiv_normalized_across_versions(self) -> None:
        body = (
            "See ([Song, et al. 2021](#ref-1)) and ([Song, et al. 2021](#ref-2)).\n\n"
            "## References\n\n"
            + _arxiv_ref(1, arxiv="2011.13456v1")
            + _arxiv_ref(2, arxiv="2011.13456v2")
        )
        report = self.audit("dup_arxiv.md", _manuscript_doc(body))
        findings = _findings_for(report, "DUPLICATE_REF_IDENTIFIER")
        self.assertTrue(findings, report.findings)
        self.assertTrue(all(item.severity == "error" for item in findings))

    def test_distinct_dois_are_clean(self) -> None:
        body = (
            "See ([Author, 2021](#ref-1)) and ([Author, 2021](#ref-2)).\n\n"
            "## References\n\n"
            + _doi_ref(1, doi="10.1000/aaa", url="https://doi.org/10.1000/aaa")
            + _doi_ref(2, doi="10.1000/bbb", url="https://doi.org/10.1000/bbb", title="Other title of the work")
        )
        report = self.audit("distinct.md", _manuscript_doc(body))
        self.assertNotIn("DUPLICATE_REF_IDENTIFIER", _rule_ids(report))

    def test_fused_ring_demo_has_no_duplicate_identifier_or_work(self) -> None:
        for name in ("theory.md", "spec.md", "review.md"):
            report = audit_file(DEMO_ROOT / "docs" / name, repo_root=DEMO_ROOT)
            ids = _rule_ids(report)
            self.assertNotIn("DUPLICATE_REF_IDENTIFIER", ids, report.findings)
            self.assertNotIn("DUPLICATE_WORK", ids, report.findings)

    def test_duplicate_work_arxiv_plus_published_doi(self) -> None:
        arxiv_record = dict(SONG_LEDGER_RECORD)
        arxiv_record["published_doi"] = "10.1000/xyz"
        doi_record = {
            "id": "doi:10.1000/xyz",
            "doi": "10.1000/xyz",
            "arxiv": None,
            "url": "https://doi.org/10.1000/xyz",
            "title": "Title of the work",
            "first_author": "Author",
            "authors": ["Author, A."],
            "year": 2021,
            "venue": "Journal",
            "retracted": False,
            "published_doi": None,
            "source": "manual",
            "aliases": [],
            "claims": [],
        }
        self.write_ledger(arxiv_record, doi_record)
        body = (
            "See ([Song, et al. 2021](#ref-1)) and ([Author, 2021](#ref-2)).\n\n"
            "## References\n\n"
            + _arxiv_ref(1, arxiv="2011.13456", title="Score-Based Generative Modeling through Stochastic Differential Equations")
            + _doi_ref(2, doi="10.1000/xyz", url="https://doi.org/10.1000/xyz")
        )
        report = self.audit("dup_work.md", _manuscript_doc(body))
        ids = _rule_ids(report)
        self.assertIn("DUPLICATE_WORK", ids)
        self.assertIn("CITATION_PUBLISHED_DOI_AVAILABLE", ids)
        self.assertNotIn("DUPLICATE_REF_IDENTIFIER", ids)
        self.assertTrue(all(item.severity == "warning" for item in _findings_for(report, "DUPLICATE_WORK")))

        # Reverse order: published DOI listed before arXiv entry must also emit DUPLICATE_WORK.
        rev_body = (
            "See ([Author, 2021](#ref-1)) and ([Song, et al. 2021](#ref-2)).\n\n"
            "## References\n\n"
            + _doi_ref(1, doi="10.1000/xyz", url="https://doi.org/10.1000/xyz")
            + _arxiv_ref(2, arxiv="2011.13456", title="Score-Based Generative Modeling through Stochastic Differential Equations")
        )
        rev_report = self.audit("dup_work_rev.md", _manuscript_doc(rev_body))
        self.assertIn("DUPLICATE_WORK", _rule_ids(rev_report))
        self.assertNotIn("DUPLICATE_REF_IDENTIFIER", _rule_ids(rev_report))

    def test_arxiv_alone_with_published_doi_does_not_emit_duplicate_work(self) -> None:
        record = dict(SONG_LEDGER_RECORD)
        record["published_doi"] = "10.1000/xyz"
        self.write_ledger(record)
        body = (
            "See ([Song, et al. 2021](#ref-1)).\n\n## References\n\n"
            + _arxiv_ref(
                1,
                arxiv="2011.13456",
                title="Score-Based Generative Modeling through Stochastic Differential Equations",
            )
        )
        report = self.audit("arxiv_only.md", _manuscript_doc(body))
        ids = _rule_ids(report)
        self.assertIn("CITATION_PUBLISHED_DOI_AVAILABLE", ids)
        self.assertNotIn("DUPLICATE_WORK", ids)

    def test_spec_string_artifact_passes_without_kind_or_source(self) -> None:
        self.write_dt_module("src/mod.py", "def run_step():\n    return None\n")
        self.write("reports/sta.rpt", "wns 0.01\n")
        report = self.audit(
            "spec.md",
            _spec_doc(
                _spec_contract(
                    module_path="src/mod.py",
                    callables=["run_step"],
                    extra={"artifacts": ["reports/sta.rpt"]},
                ),
                "The step binds DT.\n",
            ),
        )
        self.assertEqual(report.error_count, 0, report.findings)
        self.assertNotIn("CONTRACT_MISSING_ARTIFACT_SOURCE", _rule_ids(report))
        self.assertNotIn("SPEC_FIELD_MISSING", _rule_ids(report))

    def test_manuscript_provenance_object_passes_when_files_exist(self) -> None:
        self.write("figures/fig1.svg", "<svg></svg>\n")
        self.write("scripts/plot_fig1.py", "print('plot')\n")
        report = self.audit(
            "ms.md",
            _manuscript_doc(
                "The matched-budget error is plotted from a saved script.\n",
                extra={
                    "artifacts": [
                        {
                            "path": "figures/fig1.svg",
                            "id": "fig-1",
                            "kind": "plot",
                            "source": "scripts/plot_fig1.py",
                            "claim": "Matched-budget error decreases.",
                        }
                    ]
                },
            ),
        )
        self.assertEqual(report.error_count, 0, report.findings)

    def test_missing_declared_source_emits_contract_missing_artifact_source(self) -> None:
        self.write("figures/fig1.svg", "<svg></svg>\n")
        report = self.audit(
            "ms.md",
            _manuscript_doc(
                "The figure source is declared.\n",
                extra={
                    "artifacts": [
                        {
                            "path": "figures/fig1.svg",
                            "id": "fig-1",
                            "kind": "plot",
                            "source": "scripts/missing_plot.py",
                            "claim": "Matched-budget error decreases.",
                        }
                    ]
                },
            ),
        )
        findings = _findings_for(report, "CONTRACT_MISSING_ARTIFACT_SOURCE")
        self.assertTrue(findings, report.findings)
        self.assertTrue(all(item.severity == "error" for item in findings))

    def test_root_escaping_source_emits_contract_missing_artifact_source(self) -> None:
        self.write("figures/fig1.svg", "<svg></svg>\n")
        report = self.audit(
            "ms.md",
            _manuscript_doc(
                "The figure source escapes the root.\n",
                extra={
                    "artifacts": [
                        {
                            "path": "figures/fig1.svg",
                            "source": "../outside.py",
                        }
                    ]
                },
            ),
        )
        self.assertIn("CONTRACT_MISSING_ARTIFACT_SOURCE", _rule_ids(report))

    def test_empty_or_nonstring_provenance_fields_emit_spec_field_missing(self) -> None:
        self.write("figures/fig1.svg", "<svg></svg>\n")
        self.write("scripts/plot_fig1.py", "print('plot')\n")
        cases = (
            {"path": "figures/fig1.svg", "source": ""},
            {"path": "figures/fig1.svg", "source": 12},
            {"path": "figures/fig1.svg", "id": ""},
            {"path": "figures/fig1.svg", "id": 1},
            {"path": "figures/fig1.svg", "kind": ""},
            {"path": "figures/fig1.svg", "kind": ["plot"]},
            {"path": "figures/fig1.svg", "kind": "banana"},
            {"path": "figures/fig1.svg", "claim": ""},
        )
        for idx, artifact in enumerate(cases):
            report = self.audit(
                f"ms_{idx}.md",
                _manuscript_doc("Provenance fields are checked.\n", extra={"artifacts": [dict(artifact)]}),
            )
            self.assertIn("SPEC_FIELD_MISSING", _rule_ids(report), (artifact, report.findings))

        null_ok = self.audit(
            "ms_null_ok.md",
            _manuscript_doc(
                "Optional null provenance keys are treated as omitted.\n",
                extra={"artifacts": [{"path": "figures/fig1.svg", "source": None, "claim": None}]},
            ),
        )
        self.assertEqual(null_ok.error_count, 0, null_ok.findings)


class V33WorkTypeAndExportBibTests(AmcMarkdownTestCase):
    def _iedm_manuscript(self, *, proc: bool = True) -> str:
        venue = "in *Proc. IEDM*" if proc else "*IEDM*"
        return _manuscript_doc(
            "See ([Author, 2021](#ref-1)).\n\n## References\n\n"
            '<a id="ref-1"></a>[1] [Author, A. Title of the work. '
            f"{venue} **1**, 12-19 (2021), doi:10.1000/xyz](https://doi.org/10.1000/xyz)\n"
        )

    def _crossref_bytes(self, *, work_type: str, venue: str, volume: str = "1", page: str = "12-19") -> bytes:
        message = {
            "type": work_type,
            "title": ["Title of the work"],
            "author": [{"family": "Author", "given": "A."}],
            "issued": {"date-parts": [[2021]]},
            "container-title": [venue],
            "short-container-title": [venue],
            "volume": volume,
            "page": page,
        }
        return json.dumps({"message": message}).encode("utf-8")

    def _openalex_bytes(
        self,
        *,
        work_type: str = "article",
        raw_type: str | None = None,
        venue: str = "IEDM",
        source_type: str = "conference",
    ) -> bytes:
        payload = {
            "type": work_type,
            "title": "Title of the work",
            "display_name": "Title of the work",
            "publication_year": 2021,
            "is_retracted": False,
            "authorships": [{"author": {"display_name": "A. Author"}}],
            "primary_location": {"source": {"display_name": venue, "type": source_type}},
        }
        if raw_type is not None:
            payload["raw_type"] = raw_type
        return json.dumps(payload).encode("utf-8")

    def test_legacy_ledgers_without_work_type_load_and_pass_strict_lint(self) -> None:
        fused = json.loads((DEMO_ROOT / ".amc" / "citations.json").read_text(encoding="utf-8"))
        self.assertEqual(fused.get("schema"), "amc.citations/v1")
        self.assertTrue(all("work_type" not in record for record in fused["records"]))
        ledger, findings = load_citation_ledger(DEMO_ROOT)
        self.assertEqual(findings, [])
        self.assertIsNotNone(ledger)
        theory = audit_file(
            DEMO_ROOT / "docs" / "theory.md",
            repo_root=DEMO_ROOT,
            require_verified_citations=True,
            require_claim_audit=True,
            require_verified_derivations=True,
        )
        self.assertEqual(theory.error_count, 0, theory.findings)
        self.assertEqual(theory.warning_count, 0, theory.findings)

        self.write_ledger(SONG_LEDGER_RECORD)
        loaded, song_findings = load_citation_ledger(self.root)
        self.assertEqual(song_findings, [])
        self.assertNotIn("work_type", loaded["records"][0])
        song_doc = self.write(
            "song.md",
            _manuscript_doc(
                "See ([Song, et al. 2021](#ref-1)).\n\n## References\n\n"
                + _arxiv_ref(
                    1,
                    arxiv="2011.13456",
                    title="Score-Based Generative Modeling through Stochastic Differential Equations",
                )
            ),
        )
        song_report = audit_file(song_doc, repo_root=self.root, require_verified_citations=True)
        self.assertEqual(song_report.error_count, 0, song_report.findings)

    def test_crossref_proceedings_article_persists_and_exports_inproceedings(self) -> None:
        paper = self.write("iedm.md", self._iedm_manuscript())

        def http_get(url: str, **_kwargs):
            if "api.crossref.org" in url:
                return self._crossref_bytes(work_type="proceedings-article", venue="IEDM")
            if "api.openalex.org" in url:
                return self._openalex_bytes()
            raise AssertionError(url)

        result = verify_document_citations(
            paper, repo_root=self.root, online=True, write_ledger=True, http_get=http_get
        )
        self.assertTrue(result["ok"], result)
        ledger = json.loads((self.root / ".amc" / "citations.json").read_text(encoding="utf-8"))
        self.assertEqual(ledger["records"][0].get("work_type"), "proceedings-article")
        bib = export_bibtex(paper, ledger=ledger)
        self.assertIn("@inproceedings", bib)
        self.assertIn("booktitle = {IEDM}", bib)
        self.assertIn("volume = {1}", bib)
        self.assertIn("pages = {12-19}", bib)

    def test_crossref_journal_article_and_fused_ring_export_article(self) -> None:
        paper = self.write(
            "journal.md",
            _manuscript_doc(
                "See ([Author, 2021](#ref-1)).\n\n## References\n\n"
                + _doi_ref(1, doi="10.1000/xyz", url="https://doi.org/10.1000/xyz")
            ),
        )

        def http_get(url: str, **_kwargs):
            if "api.crossref.org" in url:
                return self._crossref_bytes(work_type="journal-article", venue="Journal", page="1-2")
            if "api.openalex.org" in url:
                return self._openalex_bytes(venue="Journal", source_type="journal")
            raise AssertionError(url)

        verify_document_citations(
            paper, repo_root=self.root, online=True, write_ledger=True, http_get=http_get
        )
        ledger = json.loads((self.root / ".amc" / "citations.json").read_text(encoding="utf-8"))
        bib = export_bibtex(paper, ledger=ledger)
        self.assertIn("@article", bib)
        self.assertIn("journal = {Journal}", bib)
        self.assertIn("volume = {1}", bib)
        self.assertIn("pages = {1-2}", bib)

        fused_ledger = json.loads((DEMO_ROOT / ".amc" / "citations.json").read_text(encoding="utf-8"))
        fused_bib = export_bibtex(DEMO_ROOT / "docs" / "theory.md", ledger=fused_ledger)
        self.assertGreaterEqual(fused_bib.count("@article"), 3)
        self.assertNotIn("@inproceedings", fused_bib)
        self.assertIn("journal = {", fused_bib)
        self.assertIn("volume = {", fused_bib)
        self.assertIn("pages = {", fused_bib)

    def test_openalex_conference_and_raw_type_traps(self) -> None:
        paper = self.write("iedm.md", self._iedm_manuscript())

        def http_get_conference(url: str, **_kwargs):
            if "api.crossref.org" in url:
                raise HTTPError(url, 404, "Not Found", hdrs=None, fp=io.BytesIO())
            if "api.openalex.org" in url:
                return self._openalex_bytes(work_type="article", venue="IEDM", source_type="conference")
            raise AssertionError(url)

        verify_document_citations(
            paper, repo_root=self.root, online=True, write_ledger=True, http_get=http_get_conference
        )
        ledger = json.loads((self.root / ".amc" / "citations.json").read_text(encoding="utf-8"))
        self.assertEqual(ledger["records"][0].get("work_type"), "proceedings-article")
        bib = export_bibtex(paper, ledger=ledger)
        self.assertIn("@inproceedings", bib)
        self.assertIn("booktitle = {IEDM}", bib)

        (self.root / ".amc" / "citations.json").unlink()

        def http_get_raw(url: str, **_kwargs):
            if "api.crossref.org" in url:
                raise HTTPError(url, 404, "Not Found", hdrs=None, fp=io.BytesIO())
            if "api.openalex.org" in url:
                return self._openalex_bytes(
                    work_type="article",
                    raw_type="proceedings-article",
                    venue="Workshop X",
                    source_type="other",
                )
            raise AssertionError(url)

        verify_document_citations(
            paper, repo_root=self.root, online=True, write_ledger=True, http_get=http_get_raw
        )
        raw_ledger = json.loads((self.root / ".amc" / "citations.json").read_text(encoding="utf-8"))
        self.assertEqual(raw_ledger["records"][0].get("work_type"), "proceedings-article")
        raw_bib = export_bibtex(paper, ledger=raw_ledger)
        self.assertIn("@inproceedings", raw_bib)

        (self.root / ".amc" / "citations.json").unlink()

        def http_get_repo(url: str, **_kwargs):
            if "api.crossref.org" in url:
                raise HTTPError(url, 404, "Not Found", hdrs=None, fp=io.BytesIO())
            if "api.openalex.org" in url:
                return self._openalex_bytes(
                    work_type="article", venue="Mystery Venue", source_type="repository"
                )
            raise AssertionError(url)

        verify_document_citations(
            paper, repo_root=self.root, online=True, write_ledger=True, http_get=http_get_repo
        )
        repo_ledger = json.loads((self.root / ".amc" / "citations.json").read_text(encoding="utf-8"))
        self.assertFalse(repo_ledger["records"][0].get("work_type"))

        # Generic raw_type="article" falls through to primary_location.source.type=="conference".
        (self.root / ".amc" / "citations.json").unlink()

        def http_get_generic_raw(url: str, **_kwargs):
            if "api.crossref.org" in url:
                raise HTTPError(url, 404, "Not Found", hdrs=None, fp=io.BytesIO())
            if "api.openalex.org" in url:
                return self._openalex_bytes(
                    work_type="article",
                    raw_type="article",
                    venue="Computer Science Conference",
                    source_type="conference",
                )
            raise AssertionError(url)

        verify_document_citations(
            paper, repo_root=self.root, online=True, write_ledger=True, http_get=http_get_generic_raw
        )
        gen_raw_ledger = json.loads((self.root / ".amc" / "citations.json").read_text(encoding="utf-8"))
        self.assertEqual(gen_raw_ledger["records"][0].get("work_type"), "proceedings-article")

        # Re-verifying with missing work_type retains previously recorded work_type via _upsert_record.
        verify_document_citations(
            paper, repo_root=self.root, online=True, write_ledger=True, http_get=http_get_repo
        )
        retained_ledger = json.loads((self.root / ".amc" / "citations.json").read_text(encoding="utf-8"))
        self.assertEqual(retained_ledger["records"][0].get("work_type"), "proceedings-article")

    def test_zero_extra_http_requests_for_doi_and_arxiv(self) -> None:
        doi_paper = self.write(
            "doi.md",
            _manuscript_doc(
                "See ([Author, 2021](#ref-1)).\n\n## References\n\n"
                + _doi_ref(1, doi="10.1000/xyz", url="https://doi.org/10.1000/xyz")
            ),
        )
        doi_calls: list[str] = []

        def http_get_doi(url: str, **_kwargs):
            doi_calls.append(url)
            if "api.crossref.org" in url:
                return self._crossref_bytes(work_type="journal-article", venue="Journal", page="1-2")
            if "api.openalex.org" in url:
                return self._openalex_bytes(venue="Journal", source_type="journal")
            raise AssertionError(url)

        verify_document_citations(
            doi_paper, repo_root=self.root, online=True, write_ledger=True, http_get=http_get_doi
        )
        self.assertEqual(len(doi_calls), 2, doi_calls)

        arxiv_paper = self.write(
            "arxiv.md",
            _manuscript_doc(
                "See ([Song, et al. 2021](#ref-1)).\n\n## References\n\n"
                + _arxiv_ref(1, arxiv="2011.13456")
            ),
        )
        atom = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
  <entry>
    <title>Score-Based Generative Modeling</title>
    <author><name>Yang Song</name></author>
    <published>2021-11-26T00:00:00Z</published>
  </entry>
</feed>
"""
        arxiv_calls: list[str] = []

        def http_get_arxiv(url: str, **_kwargs):
            arxiv_calls.append(url)
            self.assertIn("export.arxiv.org", url)
            return atom.encode("utf-8")

        verify_document_citations(
            arxiv_paper, repo_root=self.root, online=True, write_ledger=True, http_get=http_get_arxiv
        )
        self.assertEqual(len(arxiv_calls), 1, arxiv_calls)

    def test_export_fallback_conflict_ethics_and_duplicate_preservation(self) -> None:
        proc_doc = self.write("proc.md", self._iedm_manuscript(proc=True))
        legacy = {
            "id": "doi:10.1000/xyz",
            "doi": "10.1000/xyz",
            "arxiv": None,
            "url": "https://doi.org/10.1000/xyz",
            "title": "Title of the work",
            "first_author": "Author",
            "authors": ["Author, A."],
            "year": 2021,
            "venue": "IEDM",
            "volume": "1",
            "pages": "12-19",
            "retracted": False,
            "published_doi": None,
            "source": "manual",
            "aliases": [],
            "claims": [],
        }
        bib_legacy = export_bibtex(proc_doc, ledger={"schema": "amc.citations/v1", "records": [legacy]})
        self.assertIn("@inproceedings", bib_legacy)
        self.assertIn("booktitle = {", bib_legacy)
        bib_none = export_bibtex(proc_doc, ledger=None)
        self.assertIn("@inproceedings", bib_none)
        self.assertIn("booktitle = {", bib_none)

        journal_doc = self.write(
            "vlsi.md",
            _manuscript_doc(
                "See ([Author, 2021](#ref-1)).\n\n## References\n\n"
                '<a id="ref-1"></a>[1] [Author, A. Title of the work. *IEEE Trans. VLSI Systems* '
                "**1**, 1-2 (2021), doi:10.1000/xyz](https://doi.org/10.1000/xyz)\n"
            ),
        )
        journal_record = dict(legacy)
        journal_record["venue"] = "IEEE Trans. VLSI Systems"
        journal_record["pages"] = "1-2"
        journal_bib = export_bibtex(
            journal_doc, ledger={"schema": "amc.citations/v1", "records": [journal_record]}
        )
        self.assertIn("@article", journal_bib)
        self.assertIn("journal = {IEEE Trans. VLSI Systems}", journal_bib)
        self.assertNotIn("@inproceedings", journal_bib)

        # Venue containing "Science" inside a conference name must classify as @inproceedings,
        # while lowercase English "date" in a journal title must NOT falsely trigger DATE.
        cs_conf_record = dict(legacy)
        cs_conf_record["venue"] = "Computer Science Conference"
        cs_conf_doc = self.write(
            "cs_conf.md",
            _manuscript_doc(
                "See ([Author, 2021](#ref-1)).\n\n## References\n\n"
                + _doi_ref(1, doi="10.1000/xyz", url="https://doi.org/10.1000/xyz")
            ),
        )
        cs_bib = export_bibtex(cs_conf_doc, ledger={"schema": "amc.citations/v1", "records": [cs_conf_record]})
        self.assertIn("@inproceedings", cs_bib)
        self.assertIn("booktitle = {Computer Science Conference}", cs_bib)

        date_word_record = dict(legacy)
        date_word_record["venue"] = "Up-to-date Catalysis Review"
        date_word_bib = export_bibtex(
            cs_conf_doc, ledger={"schema": "amc.citations/v1", "records": [date_word_record]}
        )
        self.assertIn("@article", date_word_bib)
        self.assertNotIn("@inproceedings", date_word_bib)

        conflict = dict(legacy)
        conflict["work_type"] = "journal-article"
        conflict_bib = export_bibtex(
            proc_doc, ledger={"schema": "amc.citations/v1", "records": [conflict]}
        )
        self.assertIn("@inproceedings", conflict_bib)
        self.assertIn("% WARNING:", conflict_bib)

        arxiv_doc = self.write(
            "arxiv.md",
            _manuscript_doc(
                "See ([Song, et al. 2021](#ref-1)).\n\n## References\n\n"
                + _arxiv_ref(
                    1,
                    arxiv="2011.13456",
                    title="Score-Based Generative Modeling through Stochastic Differential Equations",
                )
            ),
        )
        published = dict(SONG_LEDGER_RECORD)
        published["published_doi"] = "10.1000/xyz"
        arxiv_bib = export_bibtex(
            arxiv_doc, ledger={"schema": "amc.citations/v1", "records": [published]}
        )
        self.assertIn("@misc", arxiv_bib)
        self.assertIn("eprint = {2011.13456}", arxiv_bib)
        self.assertIn("% NOTE: ledger reports published_doi", arxiv_bib)
        self.assertNotIn("doi = {10.1000/xyz}", arxiv_bib)

        dup_doc = self.write(
            "dup.md",
            _manuscript_doc(
                "See ([Author, 2021](#ref-1)) and ([Author, 2021](#ref-2)).\n\n## References\n\n"
                + _doi_ref(1, doi="10.1000/xyz", url="https://doi.org/10.1000/xyz")
                + _doi_ref(2, doi="10.1000/xyz", url="https://doi.org/10.1000/xyz")
            ),
        )
        dup_bib = export_bibtex(dup_doc, ledger=None)
        self.assertEqual(dup_bib.count("@"), 2)
        self.assertIn("% WARNING: duplicate DOI", dup_bib)

    def test_cite_format_conference_alignment_and_song_unchanged(self) -> None:
        record = {
            "id": "doi:10.1000/xyz",
            "doi": "10.1000/xyz",
            "arxiv": None,
            "url": "https://doi.org/10.1000/xyz",
            "title": "Title of the work",
            "first_author": "Author",
            "authors": ["Author, A."],
            "year": 2021,
            "venue": "IEDM",
            "volume": "1",
            "pages": "12-19",
            "retracted": False,
            "published_doi": None,
            "source": "manual",
            "aliases": [],
            "claims": [],
            "work_type": "proceedings-article",
        }
        md = format_citation_from_record(record, ref_num=1, lang="en", output_format="md")
        text = format_citation_from_record(record, ref_num=1, lang="en", output_format="text")
        self.assertIn("in *Proc. IEDM*", md["reference_line"])
        self.assertIn("in Proc. IEDM", text["reference_line"])
        self.write_ledger(record)
        page = self.write(
            "roundtrip.md",
            _manuscript_doc(f"See {md['intext']}.\n\n## References\n\n{md['reference_line']}\n"),
        )
        report = audit_file(page, repo_root=self.root)
        self.assertEqual(report.error_count, 0, report.findings)

        song_md = format_citation_from_record(SONG_LEDGER_RECORD, ref_num=1, lang="en", output_format="md")
        self.assertIn("arXiv:2011.13456", song_md["reference_line"])
        self.assertNotIn("Proc.", song_md["reference_line"])
        self.assertNotIn("work_type", SONG_LEDGER_RECORD)


def _corpus_a_docs() -> list[tuple[str, str]]:
    shared_table_ieee = """
| Method | MAE |
| --- | --- |
| Baseline | 76.1 |
| Ablation | 81.8 |
| Proposed | 83.1 |
"""
    docs = [
        (
            "comp_phys_en.md",
            _manuscript_doc(
                "The leapfrog residual is recorded on the held-out trajectory.\n\n"
                "![Fig 1: residual decay](figures/fig1.svg)\n\n"
                "Fig 1: Residual decay on the held-out split.\n\n"
                "The residual in Fig 1 falls after 200 steps. The figure of merit is the conserved energy drift.\n\n"
                + shared_table_ieee
                + "\n```python\nTODO = 'keep this marker inside the fence'\n```\n"
            ),
        ),
        (
            "comp_phys_zh.md",
            _manuscript_doc(
                " leapfrog 残差在留出轨迹上记录。普遍认为该离散格式保持能量（[Author, 2021](#ref-1)）。\n\n"
                "附录推导见附录 A。\n\n"
                "## 附录 A\n\n"
                "补充积分细节。\n\n"
                "## References\n\n"
                + _doi_ref(1, doi="10.1000/phys", url="https://doi.org/10.1000/phys")
            ),
        ),
        (
            "gen_models_en.md",
            _manuscript_doc(
                "The sampler reports held-out FID on the matched budget.\n\n"
                "![Loss convergence across epochs](figures/unlabeled.svg)\n\n"
                "A quoted methods aside says \"widely believed\" without asserting consensus.\n\n"
                "The figure of merit remains the held-out score, and inline `Appendix Z` is code.\n"
            ),
        ),
        (
            "gen_models_zh.md",
            _manuscript_doc(
                "采样器在匹配预算下报告留出集分数。众所周知该分数依赖噪声日程（[Author, 2021](#ref-1)）。\n\n"
                "实现细节保留在 `TODO` 代码记号中。\n\n"
                "## References\n\n"
                + _doi_ref(1, doi="10.1000/gen", url="https://doi.org/10.1000/gen")
            ),
        ),
        (
            "ai4science_en.md",
            _manuscript_doc(
                "The force-field residual is compared at matched compute.\n\n"
                "![Figure 1: force residual](figures/fig1.svg)\n\n"
                "Figure 1: Force residual on the held-out molecules.\n\n"
                "![Figure 2: energy drift](figures/fig2.svg)\n\n"
                "Figure 2: Energy drift across the ensemble.\n\n"
                "![Figure 3: ablation](figures/fig3.svg)\n\n"
                "Figure 3: Ablation of the equivariant block.\n\n"
                "Figures 1-3 summarize the matched comparison. External supplement Fig. S1 reports an extra sweep.\n\n"
                "| Split | Residual |\n| --- | --- |\n| Train | 1e-3 |\n| Valid | 2.5e-4 |\n| Test | 1.0e-5 |\n"
            ),
        ),
        (
            "ai4science_zh.md",
            _manuscript_doc(
                "力场残差在匹配计算量下比较。一般认为该等变约束稳定训练（[Author, 2021](#ref-1)）。\n\n"
                "补充扫描见 Appendix A。\n\n"
                "## Appendix A\n\n"
                "补充分子列表。\n\n"
                "| Split | MAE |\n| --- | --- |\n| A | 3.2±0.1 |\n| B | 3.45±0.05 |\n| C | 2.9±0.2 |\n\n"
                "## References\n\n"
                + _doi_ref(1, doi="10.1000/ai4s", url="https://doi.org/10.1000/ai4s")
            ),
        ),
        (
            "semi_en.md",
            _manuscript_doc(
                "The compact model is fitted at the nominal PVT corner.\n\n"
                "Task-Oriented Dialog Orchestrator (TODO) remains a defined acronym in this draft.\n\n"
                "<!-- TODO: keep the HTML comment for author notes -->\n\n"
                "<!--\nTODO: multiline author note must also stay hidden\nFIXME: second line\n-->\n\n"
                "| Corner | Count |\n| --- | --- |\n| TT | 10 |\n| FF | 20 |\n| SS | 30 |\n"
            ),
        ),
        (
            "semi_zh.md",
            _manuscript_doc(
                "紧凑模型在标称工艺角拟合。学界公认接触电阻会扭曲两端迁移率（[Author, 2021](#ref-1)）。\n\n"
                "补充版图见 [Appendix B](appendix_b.md)。\n\n"
                "| Step | Delay |\n| --- | --- |\n| Place | 12 ms |\n| Route | 1.45 s |\n| Signoff | 0.8 W |\n\n"
                "## References\n\n"
                + _doi_ref(1, doi="10.1000/semi", url="https://doi.org/10.1000/semi")
            ),
        ),
        (
            "vlsi_en.md",
            _manuscript_doc(
                "The placed netlist is signed off at the slow corner.\n\n"
                "TABLE I. Slack summary at the slow corner.\n\n"
                "| Path | Slack |\n| --- | --- |\n| clk | 0.12 |\n| rst | 0.08 |\n| data | 0.15 |\n\n"
                "![Figure 2: ablation map](figures/fig2.svg)\n\n"
                "Figure 2: Ablation map of the critical path.\n\n"
                "Panel Figure 2a and Figure 2A isolate the launch flop. A methods note quotes \"TODO\" as an example token.\n"
            ),
        ),
        (
            "vlsi_zh.md",
            _manuscript_doc(
                "布局网表在慢角签核。\n\n"
                "![图 1: 关键路径](figures/fig1.svg)\n\n"
                "图 1: 慢角关键路径。\n\n"
                "图 1 给出签核裕量。食盐对照写作 Table salt，不指向表格编号。\n"
            ),
        ),
        (
            "agi_en.md",
            _manuscript_doc(
                "The agent is scored on the held-out tool-use split.\n\n"
                "It is widely believed that tool traces reduce silent failure ([Author, et al. 2021](#ref-1)).\n\n"
                "The draft keeps `TODO` inside inline code and \"TODO\" inside quotes.\n\n"
                "## References\n\n"
                + _doi_ref(1, doi="10.1000/agi", url="https://doi.org/10.1000/agi")
            ),
        ),
        (
            "agi_zh.md",
            _manuscript_doc(
                "智能体在留出工具调用分割上评分。普遍认为工具轨迹降低静默失败（[Author, 2021](#ref-1)）。\n\n"
                "补充协议见附录 A。\n\n"
                "## 附录 A\n\n"
                "补充评分细则。\n\n"
                "## References\n\n"
                + _doi_ref(1, doi="10.1000/agizh", url="https://doi.org/10.1000/agizh")
            ),
        ),
    ]
    return docs


def _corpus_b_seeds() -> list[tuple[str, str, str]]:
    return [
        (
            "empty_alt.md",
            "# Note\n\n![](figures/blank.svg)\n\nThe unlabeled embed is intentional.\n",
            "WRITING_EMPTY_IMAGE_ALT",
        ),
        (
            "consensus_en.md",
            "# Note\n\nIt is widely believed that the residual vanishes at equilibrium.\n",
            "WRITING_CONSENSUS_WITHOUT_CITE",
        ),
        (
            "consensus_etal_split.md",
            "# Note\n\nIt is widely believed that X holds, as noted by Smith et al. Later work ([Author, 2021](#ref-1)) checks it.\n",
            "WRITING_CONSENSUS_WITHOUT_CITE",
        ),
        (
            "consensus_zh.md",
            "# Note\n\n普遍认为该残差在平衡点消失。\n",
            "WRITING_CONSENSUS_WITHOUT_CITE",
        ),
        (
            "fig_unresolved.md",
            "# Note\n\n![Figure 1: residual](figures/fig1.svg)\n\nFigure 1: Residual trace.\n\n"
            "Figure 1 shows the residual. Figure 2 is cited without an anchor.\n",
            "WRITING_FIGURE_REF_MISMATCH",
        ),
        (
            "fig_unreferenced.md",
            "# Note\n\n![Figure 1: residual](figures/fig1.svg)\n\nFigure 1: Residual trace.\n\n"
            "The body never names the declared anchor.\n",
            "WRITING_FIGURE_REF_MISMATCH",
        ),
        (
            "todo.md",
            "# Note\n\nThe author's delivery draft still contains TODO before the reviewer's deadline.\n",
            "WRITING_UNRESOLVED_TODO",
        ),
        (
            "fixme.md",
            "# Note\n\nThe delivery draft still contains FIXME in running prose.\n",
            "WRITING_UNRESOLVED_TODO",
        ),
        (
            "table_drift.md",
            "# Note\n\n| Method | MAE |\n| --- | --- |\n| A | 0.12 |\n| B | 0.1200 |\n| C | 0.1 |\n",
            "WRITING_TABLE_PRECISION_DRIFT",
        ),
        (
            "table_drift_with_int.md",
            "# Note\n\n| Method | MAE |\n| --- | --- |\n| A | 0.12 |\n| B | 0.1200 |\n| C | 0.15 |\n| Ref | 10 |\n",
            "WRITING_TABLE_PRECISION_DRIFT",
        ),
        (
            "appendix_en.md",
            "# Note\n\nThe extra sweep is deferred to Appendix B.\n",
            "WRITING_APPENDIX_REF_UNRESOLVED",
        ),
        (
            "appendix_zh.md",
            "# Note\n\n补充扫描见附录 B。\n",
            "WRITING_APPENDIX_REF_UNRESOLVED",
        ),
    ]


class V33AdvisoryRulesAndPreRegisteredFalsifierTests(AmcMarkdownTestCase):
    def _materialize_corpus_assets(self) -> None:
        for name in (
            "figures/fig1.svg",
            "figures/fig2.svg",
            "figures/fig3.svg",
            "figures/unlabeled.svg",
            "figures/blank.svg",
            "appendix_b.md",
        ):
            self.write(name, "<svg></svg>\n" if name.endswith(".svg") else "# Appendix B\n")

    def test_p3_default_silent_without_advisory(self) -> None:
        self._materialize_corpus_assets()
        for name, text, _rule in _corpus_b_seeds():
            report = self.audit(name, text, advisory=False)
            writing = {rule for rule in _rule_ids(report) if rule.startswith("WRITING_")}
            self.assertEqual(writing, set(), (name, report.findings))

    def test_corpus_b_seeded_positives_full_recall(self) -> None:
        self._materialize_corpus_assets()
        recalled = {rule: False for rule in P3_RULES}
        for name, text, rule in _corpus_b_seeds():
            report = self.audit(name, text, advisory=True)
            findings = _findings_for(report, rule)
            self.assertTrue(findings, (name, rule, report.findings))
            self.assertTrue(all(item.severity == "warning" for item in findings), findings)
            recalled[rule] = True
        self.assertTrue(all(recalled.values()), recalled)

    def test_corpus_a_mixed_stem_false_positive_gate(self) -> None:
        self._materialize_corpus_assets()
        docs = _corpus_a_docs()
        self.assertGreaterEqual(len(docs), 12)
        zh = [name for name, _ in docs if name.endswith("_zh.md")]
        en = [name for name, _ in docs if name.endswith("_en.md")]
        self.assertGreaterEqual(len(zh), 3)
        self.assertGreaterEqual(len(en), 3)
        fp_docs = {rule: 0 for rule in P3_RULES}
        for name, text in docs:
            report = self.audit(name, text, advisory=True)
            hit = _p3_ids(report)
            for rule in hit:
                fp_docs[rule] += 1
            self.assertEqual(hit, set(), (name, report.findings))
        for rule, count in fp_docs.items():
            rate = count / len(docs)
            self.assertLess(rate, 0.05, (rule, count, len(docs)))

    def test_self_docs_emit_zero_new_p3_findings(self) -> None:
        targets: list[Path] = []
        for rel in ("README.md", "NOTICE.md"):
            path = REPO_ROOT / rel
            if path.is_file():
                targets.append(path)
        for folder in ("skills", "evals", "agents", "rules", "docs"):
            root = REPO_ROOT / folder
            if root.is_dir():
                targets.extend(sorted(root.rglob("*.md")))
        self.assertTrue(targets)
        offenders: list[str] = []
        for path in targets:
            report = audit_file(
                path,
                repo_root=REPO_ROOT,
                tier_override="index",
                skip_invariants=True,
                advisory=True,
            )
            hit = _p3_ids(report)
            if hit:
                offenders.append(f"{path.relative_to(REPO_ROOT).as_posix()}: {sorted(hit)}")
        self.assertEqual(offenders, [])

    def test_fused_ring_docs_emit_zero_new_p3_findings(self) -> None:
        for name in ("theory.md", "spec.md", "review.md"):
            report = audit_file(DEMO_ROOT / "docs" / name, repo_root=DEMO_ROOT, advisory=True)
            self.assertEqual(_p3_ids(report), set(), (name, report.findings))

    def test_contract_declared_unreferenced_figure_reports_spec_fence_line(self) -> None:
        self.write("figures/fig1.svg", "<svg></svg>\n")
        doc = _manuscript_doc(
            "Line two prose without any figure mention.\n\nLine four prose.\n",
            extra={"artifacts": [{"path": "figures/fig1.svg", "id": "fig-1", "kind": "plot"}]},
        )
        report = self.audit("spec_line_fig.md", doc, advisory=True)
        hits = _findings_for(report, "WRITING_FIGURE_REF_MISMATCH")
        self.assertTrue(hits, report.findings)
        self.assertGreater(hits[0].line, 1, hits)
