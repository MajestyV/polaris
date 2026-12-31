"""POLARIS v3.4 (P0–P2) tests: version sync, host contract, D1–D3 epistemic firewall, promote, results[] drift & runs ledger."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "skills" / "polaris-compose" / "scripts"
DEMO_ROOT = REPO_ROOT / "examples" / "fused-ring-organic-semiconductors"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import polaris_cli  # noqa: E402
from amc_mdspec import audit_file  # noqa: E402
from amc_mdspec.promote import promote_evidence  # noqa: E402
from amc_mdspec.research_profile import (  # noqa: E402
    EVIDENCE_SCHEMA,
    probe_research_environment,
    validate_research_artifacts,
)
from amc_mdspec.runs import (  # noqa: E402
    EXPECTED_RUN_LEDGER_SCHEMA,
    load_run_ledger,
    record_run,
    sha256_file,
)
from amc_mdspec.verify_citations import _USER_AGENT  # noqa: E402


def _rule_ids(report) -> list[str]:
    return [f.rule_id for f in report.findings]


def _run_polaris(*args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / "polaris.py"), *args],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )


def _manuscript_with_ref(
    *,
    body_extra: str = "",
    ref_line: str = (
        '<a id="ref-1"></a>[1] [Author, A. Demo Title. *Chem. Rev.* **10**, 1–10 (2021), '
        "doi:10.1000/demo1](https://doi.org/10.1000/demo1)"
    ),
    spec_extra: dict | None = None,
) -> str:
    spec = {
        "schema": "amc.spec/v1",
        "tier": "manuscript",
        "authority": "manuscript",
    }
    if spec_extra:
        spec.update(spec_extra)
    return (
        "# Demo Manuscript\n\n"
        "The baseline establishes the regime ([Author, 2021](#ref-1)).\n\n"
        f"{body_extra}\n"
        "## References\n\n"
        f"{ref_line}\n\n"
        "<details>\n<summary>Contract</summary>\n\n"
        "```amc-spec\n"
        f"{json.dumps(spec, indent=2)}\n"
        "```\n\n"
        "</details>\n"
    )


def _verified_ledger(doi: str = "10.1000/demo1", title: str = "Demo Title", author: str = "Author", year: int = 2021) -> dict:
    return {
        "schema": "amc.citations/v1",
        "records": [
            {
                "id": f"doi:{doi}",
                "doi": doi,
                "arxiv": None,
                "url": f"https://doi.org/{doi}",
                "title": title,
                "first_author": author,
                "authors": [f"{author}, A."],
                "year": year,
                "venue": "Chem. Rev.",
                "volume": "10",
                "pages": "1-10",
                "retracted": False,
                "published_doi": None,
                "source": "crossref",
                "verified_at": "2026-12-28T00:00:00Z",
                "aliases": [],
                "claims": [],
            }
        ],
    }


class P0VersionIdentityAndHostContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_version_sync_and_polaris_user_agent(self) -> None:
        plugin = json.loads((REPO_ROOT / "plugin.json").read_text(encoding="utf-8"))
        pyproject_text = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
        badge_text = (REPO_ROOT / "assets" / "badges" / "version.svg").read_text(encoding="utf-8")
        readme_text = (REPO_ROOT / "README.md").read_text(encoding="utf-8")

        m_pyproj = re.search(r'^version\s*=\s*"([^"]+)"', pyproject_text, re.MULTILINE)
        self.assertIsNotNone(m_pyproj)
        assert m_pyproj is not None

        expected = "3.4.0"
        self.assertEqual(plugin["version"], expected)
        self.assertEqual(m_pyproj.group(1), expected)
        self.assertEqual(polaris_cli.__version__, expected)
        self.assertIn(f"v{expected}", badge_text)
        self.assertNotIn("v3.0.0", badge_text)
        self.assertIn(f"POLARIS v{expected}", readme_text)
        self.assertTrue(_USER_AGENT.startswith("polaris-research/3.4"))
        self.assertNotIn("academic-markdown-composer", _USER_AGENT)

    def test_v10_missing_host_literature_skills_reported_without_failing_strict_doctor(self) -> None:
        empty_home = self.root / "empty_home"
        empty_home.mkdir()
        info = probe_research_environment(
            self.root,
            config_root=empty_home / ".gemini" / "config",
            home_dir=empty_home,
            cwd=self.root,
            env={},
            which_fn=lambda _: None,
        )
        host_deps = info["stage1_host_dependencies"]
        self.assertEqual(host_deps["status"], "host_skills_absent")
        self.assertEqual(host_deps["available_count"], 0)
        self.assertGreater(host_deps["total_checked"], 0)
        self.assertFalse(host_deps["blocks_core_doctor"])
        self.assertIn("host", host_deps["note"].lower())

        # CLI `doctor --profile research --strict` stays green even with empty HOME (no host lit skills).
        env = os.environ.copy()
        env["HOME"] = str(empty_home)
        env["USERPROFILE"] = str(empty_home)
        proc = _run_polaris("doctor", "--profile", "research", "--repo-root", str(self.root), "--strict", "--json", env=env)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["research_profile"]["stage1_host_dependencies"]["status"], "host_skills_absent")

        proc_text = _run_polaris("doctor", "--profile", "research", "--repo-root", str(self.root), "--strict", env=env)
        self.assertEqual(proc_text.returncode, 0, proc_text.stdout + proc_text.stderr)
        self.assertIn("research_stage1_host_skills: status=host_skills_absent", proc_text.stdout)
        self.assertIn("research_stage1_host_note:", proc_text.stdout)


class P1EpistemicGatesAndPromoteTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _write(self, rel: str, content: str) -> Path:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
        return path

    def test_v1_claim_audit_hardening_requires_locator_and_passing_status(self) -> None:
        self._write(".amc/citations.json", json.dumps(_verified_ledger(), indent=2) + "\n")

        # 1. Exact V1 scenario: missing Locator column AND status `unsupported`.
        v1_doc = self._write(
            "docs/v1.md",
            _manuscript_with_ref(
                body_extra=(
                    "## Claim Audit\n\n"
                    "| Ref | Claim | Status |\n"
                    "| --- | --- | --- |\n"
                    "| [1] | Fake claim | unsupported |\n"
                )
            ),
        )
        proc = _run_polaris(
            "lint",
            str(v1_doc),
            "--repo-root",
            str(self.root),
            "--strict",
            "--require-verified-citations",
            "--require-claim-audit",
            "--json",
        )
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        findings = json.loads(proc.stdout)["findings"]
        rule_ids = [f["rule_id"] for f in findings]
        self.assertIn("CLAIM_AUDIT_FAILED", rule_ids)
        self.assertTrue(any("missing: Locator" in f["message"] for f in findings))
        self.assertTrue(any("unsupported" in f["message"] for f in findings))

        # 2. Has Locator column, but status is `misattributed` -> CLAIM_AUDIT_FAILED error.
        misattr = self._write(
            "docs/misattr.md",
            _manuscript_with_ref(
                body_extra=(
                    "## Claim Audit\n\n"
                    "| Ref | Claim | Locator | Status |\n"
                    "| --- | --- | --- | --- |\n"
                    "| [1] | Wrong attribution | `doi:10.1000/demo1#section:methods` | misattributed |\n"
                )
            ),
        )
        rep_mis = audit_file(misattr, repo_root=self.root, require_claim_audit=True)
        self.assertIn("CLAIM_AUDIT_FAILED", _rule_ids(rep_mis))
        self.assertGreater(rep_mis.error_count, 0)

        # 3. Empty/placeholder locator (`TODO`) -> CLAIM_AUDIT_FAILED error.
        placeholder = self._write(
            "docs/todo_loc.md",
            _manuscript_with_ref(
                body_extra=(
                    "## Claim Audit\n\n"
                    "| Ref | Claim | Locator | Status |\n"
                    "| --- | --- | --- | --- |\n"
                    "| [1] | Claim | TODO | supported |\n"
                )
            ),
        )
        rep_todo = audit_file(placeholder, repo_root=self.root, require_claim_audit=True)
        self.assertIn("CLAIM_AUDIT_FAILED", _rule_ids(rep_todo))

        # 4. Column header "Cited claim in this page" must NOT be mistaken for a Locator column.
        page_word_header = self._write(
            "docs/page_header.md",
            _manuscript_with_ref(
                body_extra=(
                    "## Claim Audit\n\n"
                    "| Ref | Cited claim in this page | Audit status |\n"
                    "| --- | --- | --- |\n"
                    "| [1] | Valid claim | supported |\n"
                )
            ),
        )
        rep_hdr = audit_file(page_word_header, repo_root=self.root, require_claim_audit=True)
        self.assertIn("CLAIM_AUDIT_FAILED", _rule_ids(rep_hdr))

        # 5. Abstract-only locator in Claim Audit -> LOCATOR_DEPTH_INSUFFICIENT warning (fails --strict).
        abs_doc = self._write(
            "docs/abs_loc.md",
            _manuscript_with_ref(
                body_extra=(
                    "## Claim Audit\n\n"
                    "| Ref | Claim | Locator | Status |\n"
                    "| --- | --- | --- | --- |\n"
                    "| [1] | Headline claim | `doi:10.1000/demo1#abstract` | supported |\n"
                )
            ),
        )
        rep_abs = audit_file(abs_doc, repo_root=self.root, require_claim_audit=True)
        self.assertIn("LOCATOR_DEPTH_INSUFFICIENT", _rule_ids(rep_abs))
        proc_abs_strict = _run_polaris(
            "lint", str(abs_doc), "--repo-root", str(self.root), "--strict", "--require-claim-audit"
        )
        self.assertEqual(proc_abs_strict.returncode, 1)

        # 6. Full-text locator + `supported` passes strict lint with 0 errors and 0 warnings.
        good_doc = self._write(
            "docs/good.md",
            _manuscript_with_ref(
                body_extra=(
                    "## Claim Audit\n\n"
                    "| Ref | Claim | Locator | Status |\n"
                    "| --- | --- | --- | --- |\n"
                    "| [1] | Validated claim | `doi:10.1000/demo1#section:results` | supported |\n"
                )
            ),
        )
        proc_good = _run_polaris(
            "lint",
            str(good_doc),
            "--repo-root",
            str(self.root),
            "--strict",
            "--require-verified-citations",
            "--require-claim-audit",
        )
        self.assertEqual(proc_good.returncode, 0, proc_good.stdout + proc_good.stderr)

    def test_v2_abstract_locator_depth_gate_in_research_artifacts_and_strict_doctor(self) -> None:
        # Unmarked `#abstract` EXTRACTED entry with `source_backed` triggers LOCATOR_DEPTH_INSUFFICIENT & fails strict doctor.
        ev_bad = {
            "schema": EVIDENCE_SCHEMA,
            "entries": [
                {
                    "id": "ev-6",
                    "claim": "Y6 exceeds 15% PCE.",
                    "provenance": "EXTRACTED",
                    "locator": "doi:10.1016/j.joule.2019.01.004#abstract",
                    "support": "source_backed",
                }
            ],
        }
        self._write(".amc/research/evidence.json", json.dumps(ev_bad, indent=2) + "\n")
        art_bad = validate_research_artifacts(self.root)
        self.assertTrue(any("LOCATOR_DEPTH_INSUFFICIENT" in w for w in art_bad["warnings"]), art_bad)

        proc_fail = _run_polaris("doctor", "--profile", "research", "--repo-root", str(self.root), "--strict", "--json")
        self.assertEqual(proc_fail.returncode, 1, proc_fail.stdout + proc_fail.stderr)
        self.assertFalse(json.loads(proc_fail.stdout)["ok"])

        # Marking `support: "provisional"` honestly satisfies research doctor while tracking abstract-only count.
        ev_bad["entries"][0]["support"] = "provisional"
        self._write(".amc/research/evidence.json", json.dumps(ev_bad, indent=2) + "\n")
        art_prov = validate_research_artifacts(self.root)
        self.assertEqual(art_prov["warnings"], [])
        self.assertEqual(art_prov["files"]["evidence.json"]["provisional_abstract_only"], 1)
        proc_ok = _run_polaris("doctor", "--profile", "research", "--repo-root", str(self.root), "--strict", "--json")
        self.assertEqual(proc_ok.returncode, 0, proc_ok.stdout + proc_ok.stderr)

    def test_v3_v4_v5_executable_epistemic_firewall_without_false_positives(self) -> None:
        # V3: Governed reference whose URL is `synthesis:ev-2+ev-4+ev-5` -> EVIDENCE_FIREWALL_VIOLATION.
        v3_ref = self._write(
            "docs/v3_ref.md",
            _manuscript_with_ref(
                ref_line='<a id="ref-1"></a>[1] [Author, A. Cross-paper synthesis (2021)](synthesis:ev-2+ev-4+ev-5)'
            ),
        )
        rep_v3_ref = audit_file(v3_ref, repo_root=self.root)
        self.assertIn("EVIDENCE_FIREWALL_VIOLATION", _rule_ids(rep_v3_ref))

        # V3b: Claim Audit locator using `note-graph:` or bare `ev-7` -> EVIDENCE_FIREWALL_VIOLATION even without --require-claim-audit.
        self._write(".amc/citations.json", json.dumps(_verified_ledger(), indent=2) + "\n")
        v3_loc = self._write(
            "docs/v3_loc.md",
            _manuscript_with_ref(
                body_extra=(
                    "## Claim Audit\n\n"
                    "| Ref | Claim | Locator | Status |\n"
                    "| --- | --- | --- | --- |\n"
                    "| [1] | Claim | `note-graph:bridge-4` | supported |\n"
                )
            ),
        )
        rep_v3_loc = audit_file(v3_loc, repo_root=self.root, require_claim_audit=False)
        self.assertIn("EVIDENCE_FIREWALL_VIOLATION", _rule_ids(rep_v3_loc))

        # V5: Unverified governed DOI appearing ONLY on an INFERRED row errors even WITHOUT --require-verified-citations.
        ev_pool = {
            "schema": EVIDENCE_SCHEMA,
            "entries": [
                {
                    "id": "ev-inf",
                    "claim": "Speculative link from unverified paper.",
                    "provenance": "INFERRED",
                    "locator": "doi:10.1000/inferred-only#section:discussion",
                    "support": "advisory",
                }
            ],
        }
        self._write(".amc/research/evidence.json", json.dumps(ev_pool, indent=2) + "\n")
        v5_doc = self._write(
            "docs/v5.md",
            _manuscript_with_ref(
                ref_line=(
                    '<a id="ref-1"></a>[1] [Author, A. Speculative Paper. *Nat. Mater.* **5**, 1–5 (2021), '
                    "doi:10.1000/inferred-only](https://doi.org/10.1000/inferred-only)"
                )
            ),
        )
        rep_v5 = audit_file(v5_doc, repo_root=self.root, require_verified_citations=False)
        self.assertIn("EVIDENCE_FIREWALL_VIOLATION", _rule_ids(rep_v5))
        self.assertGreater(rep_v5.error_count, 0)

        # V4 negative control: once that DOI IS ledger-verified in .amc/citations.json, co-occurrence in an INFERRED row PASSES!
        self._write(
            ".amc/citations.json",
            json.dumps(_verified_ledger(doi="10.1000/inferred-only", title="Speculative Paper"), indent=2) + "\n",
        )
        rep_v4 = audit_file(v5_doc, repo_root=self.root, require_verified_citations=False)
        self.assertNotIn("EVIDENCE_FIREWALL_VIOLATION", _rule_ids(rep_v4))
        self.assertEqual(rep_v4.error_count, 0, rep_v4.findings)

        # V4 on public demo: Fratini 2020 verified while ev-7 remains INFERRED passes strict demo lint!
        proc_demo = _run_polaris(
            "lint",
            str(DEMO_ROOT / "docs"),
            "--repo-root",
            str(DEMO_ROOT),
            "--strict",
            "--require-verified-citations",
            "--require-claim-audit",
            "--require-verified-derivations",
        )
        self.assertEqual(proc_demo.returncode, 0, proc_demo.stdout + proc_demo.stderr)

    def test_v6_promote_refuses_inferred_and_abstract_and_verifies_extracted_online(self) -> None:
        # V6 on public demo: explicitly promoting `ev-7` (INFERRED) or `ev-6` (#abstract/provisional) MUST refuse (exit 1).
        proc_ev7 = _run_polaris("promote", "--repo-root", str(DEMO_ROOT), "--id", "ev-7", "--json")
        self.assertEqual(proc_ev7.returncode, 1, proc_ev7.stdout + proc_ev7.stderr)
        p_ev7 = json.loads(proc_ev7.stdout)
        self.assertFalse(p_ev7["ok"])
        self.assertEqual(p_ev7["promoted"], [])
        self.assertEqual(p_ev7["rejected"][0]["reason"], "non_extracted_provenance:INFERRED")

        proc_ev6 = _run_polaris("promote", "--repo-root", str(DEMO_ROOT), "--id", "ev-6", "--json")
        self.assertEqual(proc_ev6.returncode, 1, proc_ev6.stdout + proc_ev6.stderr)
        p_ev6 = json.loads(proc_ev6.stdout)
        self.assertFalse(p_ev6["ok"])
        self.assertEqual(p_ev6["rejected"][0]["reason"], "abstract_only_locator")

        # Online mocked promotion into a fresh repo writes ONLY eligible EXTRACTED DOI/arXiv entries to .amc/citations.json.
        ev_mix = {
            "schema": EVIDENCE_SCHEMA,
            "entries": [
                {
                    "id": "ev-good",
                    "claim": "Rigid fused cores lower reorganization energy.",
                    "provenance": "EXTRACTED",
                    "locator": "doi:10.1000/good1#section:results",
                    "support": "source_backed",
                },
                {
                    "id": "ev-abs",
                    "claim": "Abstract-only claim.",
                    "provenance": "EXTRACTED",
                    "locator": "doi:10.1000/abs1#abstract",
                    "support": "source_backed",
                },
                {
                    "id": "ev-inf",
                    "claim": "Cross-paper synthesis.",
                    "provenance": "INFERRED",
                    "locator": "synthesis:ev-good",
                    "support": "advisory",
                },
                {
                    "id": "ev-amb",
                    "claim": "Contested measurement.",
                    "provenance": "AMBIGUOUS",
                    "locator": "doi:10.1000/amb1#section:metrology",
                    "support": "advisory",
                },
                {
                    "id": "ev-unk",
                    "claim": "Open question.",
                    "provenance": "UNKNOWN",
                    "locator": "",
                    "support": "advisory",
                },
            ],
        }
        self._write(".amc/research/evidence.json", json.dumps(ev_mix, indent=2) + "\n")

        def fake_http_get(url: str, **_kwargs) -> bytes:
            if "api.crossref.org" in url:
                return json.dumps(
                    {
                        "message": {
                            "title": ["Rigid Fused Cores"],
                            "author": [{"family": "Smith", "given": "Jane"}],
                            "issued": {"date-parts": [[2024]]},
                            "container-title": ["Chem. Rev."],
                            "volume": "124",
                            "page": "100-120",
                            "type": "journal-article",
                        }
                    }
                ).encode("utf-8")
            if "api.openalex.org" in url:
                return json.dumps(
                    {
                        "display_name": "Rigid Fused Cores",
                        "is_retracted": False,
                        "publication_year": 2024,
                    }
                ).encode("utf-8")
            raise AssertionError(f"Unexpected URL: {url}")

        res = promote_evidence(
            self.root,
            online=True,
            write_ledger=True,
            claim_audit_out=Path(".amc/research/claim-audit-draft.md"),
            http_get=fake_http_get,
        )
        self.assertTrue(res["ok"], res)
        self.assertTrue(res["ledger_written"])
        self.assertEqual([item["id"] for item in res["promoted"]], ["ev-good"])
        rejected_by_id = {item["id"]: item["reason"] for item in res["rejected"]}
        self.assertEqual(
            rejected_by_id,
            {
                "ev-abs": "abstract_only_locator",
                "ev-inf": "non_extracted_provenance:INFERRED",
                "ev-amb": "non_extracted_provenance:AMBIGUOUS",
                "ev-unk": "non_extracted_provenance:UNKNOWN",
            },
        )
        ledger = json.loads((self.root / ".amc" / "citations.json").read_text(encoding="utf-8"))
        self.assertEqual([r["doi"] for r in ledger["records"]], ["10.1000/good1"])
        draft_md = (self.root / ".amc" / "research" / "claim-audit-draft.md").read_text(encoding="utf-8")
        self.assertIn("| Ref | Claim in Draft | Locator | Entailment Status |", draft_md)
        self.assertIn("doi:10.1000/good1#section:results", draft_md)
        self.assertIn("Smith, J.", draft_md)


class P2NumericResultDriftAndRunLedgerTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _write(self, rel: str, content: str) -> Path:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
        return path

    def test_v7_results_json_and_csv_numeric_drift_and_backward_compat(self) -> None:
        self._write(".amc/citations.json", json.dumps(_verified_ledger(), indent=2) + "\n")
        self._write("logs/metrics.json", json.dumps({"metrics": {"acc": 0.91}, "rows": [{"mae": 0.042}]}) + "\n")
        self._write("logs/table1.csv", "model,split,f1\nbaseline,test,0.75\nours,test,0.884\n")

        # 1. Backward compatibility: plain `{id, metric, unit, path}` still passes with 0 errors.
        plain_doc = self._write(
            "docs/plain.md",
            _manuscript_with_ref(
                spec_extra={"results": [{"id": "r0", "metric": "acc", "unit": "1", "path": "logs/metrics.json"}]}
            ),
        )
        rep_plain = audit_file(plain_doc, repo_root=self.root)
        self.assertEqual(rep_plain.error_count, 0, rep_plain.findings)

        # 2. V7 exact scenario: JSON metric is 0.91, manuscript contract claims 0.19 -> CONTRACT_RESULT_DRIFT.
        drift_json = self._write(
            "docs/drift_json.md",
            _manuscript_with_ref(
                spec_extra={
                    "results": [
                        {
                            "id": "r-acc",
                            "metric": "accuracy",
                            "unit": "1",
                            "path": "logs/metrics.json",
                            "json_path": "metrics.acc",
                            "expected_value": 0.19,
                        }
                    ]
                }
            ),
        )
        rep_drift = audit_file(drift_json, repo_root=self.root)
        self.assertIn("CONTRACT_RESULT_DRIFT", _rule_ids(rep_drift))
        self.assertTrue(any("expected 0.19, actual 0.91" in f.message for f in rep_drift.findings))

        # 3. Matching JSON indexed path + matching CSV `csv_where` + custom `tol` -> PASS!
        exact_doc = self._write(
            "docs/exact.md",
            _manuscript_with_ref(
                spec_extra={
                    "results": [
                        {
                            "id": "r-acc",
                            "metric": "accuracy",
                            "unit": "1",
                            "path": "logs/metrics.json",
                            "json_path": "metrics.acc",
                            "expected_value": 0.91,
                        },
                        {
                            "id": "r-mae",
                            "metric": "MAE",
                            "unit": "eV",
                            "path": "logs/metrics.json",
                            "json_path": "$.rows[0].mae",
                            "expected_value": 0.04,
                            "tol": 0.005,
                        },
                        {
                            "id": "r-f1",
                            "metric": "F1",
                            "unit": "1",
                            "path": "logs/table1.csv",
                            "csv_column": "f1",
                            "csv_where": {"model": "ours", "split": "test"},
                            "expected_value": 0.884,
                        },
                    ]
                }
            ),
        )
        rep_exact = audit_file(exact_doc, repo_root=self.root)
        self.assertEqual(rep_exact.error_count, 0, rep_exact.findings)

        # 4. CSV drift (0.884 vs expected 0.95) -> CONTRACT_RESULT_DRIFT.
        drift_csv = self._write(
            "docs/drift_csv.md",
            _manuscript_with_ref(
                spec_extra={
                    "results": [
                        {
                            "id": "r-f1",
                            "metric": "F1",
                            "unit": "1",
                            "path": "logs/table1.csv",
                            "csv_column": "f1",
                            "csv_row": 1,
                            "expected_value": 0.95,
                        }
                    ]
                }
            ),
        )
        rep_csv = audit_file(drift_csv, repo_root=self.root)
        self.assertIn("CONTRACT_RESULT_DRIFT", _rule_ids(rep_csv))

        # 5. Missing JSON key -> CONTRACT_RESULT_DRIFT.
        missing_key = self._write(
            "docs/missing_key.md",
            _manuscript_with_ref(
                spec_extra={
                    "results": [
                        {
                            "id": "r-bad-key",
                            "metric": "acc",
                            "unit": "1",
                            "path": "logs/metrics.json",
                            "json_path": "metrics.nonexistent",
                            "expected_value": 0.91,
                        }
                    ]
                }
            ),
        )
        rep_missing = audit_file(missing_key, repo_root=self.root)
        self.assertIn("CONTRACT_RESULT_DRIFT", _rule_ids(rep_missing))

    def test_stdlib_run_ledger_cli_sha256_binding_and_doctor_validation(self) -> None:
        self._write(".amc/citations.json", json.dumps(_verified_ledger(), indent=2) + "\n")
        metrics_file = self._write("logs/run1.json", json.dumps({"score": 0.912}) + "\n")

        # Record run via CLI `polaris record-run`.
        proc = _run_polaris(
            "record-run",
            "--repo-root",
            str(self.root),
            "--id",
            "exp-table1-s42",
            "--path",
            "logs/run1.json",
            "--command",
            "python3 eval.py --seed 42 --split test",
            "--seed",
            "42",
            "--split",
            "test",
            "--corner",
            "TT_25C",
            "--json",
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        rec_payload = json.loads(proc.stdout)
        self.assertTrue(rec_payload["ok"])
        digest = sha256_file(metrics_file)
        self.assertEqual(rec_payload["record"]["sha256"], digest)
        self.assertEqual(rec_payload["record"]["seed"], 42)

        ledger, findings = load_run_ledger(self.root)
        self.assertEqual(findings, [])
        assert ledger is not None
        self.assertEqual(ledger["schema"], EXPECTED_RUN_LEDGER_SCHEMA)

        # Doctor validates `.amc/runs.json` cleanly.
        proc_doc = _run_polaris("doctor", "--repo-root", str(self.root), "--strict", "--json")
        self.assertEqual(proc_doc.returncode, 0, proc_doc.stdout + proc_doc.stderr)
        doc_data = json.loads(proc_doc.stdout)
        self.assertTrue(doc_data["run_ledger"]["valid"])
        self.assertEqual(doc_data["run_ledger"]["runs"], 1)

        # Bound manuscript with `run_id` + `sha256` + `json_path` + `expected_value` passes!
        bound = self._write(
            "docs/bound.md",
            _manuscript_with_ref(
                spec_extra={
                    "results": [
                        {
                            "id": "r-score",
                            "metric": "score",
                            "unit": "1",
                            "path": "logs/run1.json",
                            "run_id": "exp-table1-s42",
                            "sha256": digest,
                            "json_path": "score",
                            "expected_value": 0.912,
                        }
                    ]
                }
            ),
        )
        rep_ok = audit_file(bound, repo_root=self.root)
        self.assertEqual(rep_ok.error_count, 0, rep_ok.findings)

        # Mutating the artifact file silently without re-recording causes BOTH sha256 and run_id drift!
        self._write("logs/run1.json", json.dumps({"score": 0.912, "extra": True}) + "\n")
        rep_mut = audit_file(bound, repo_root=self.root)
        self.assertIn("CONTRACT_RESULT_DRIFT", _rule_ids(rep_mut))
        self.assertGreaterEqual(sum(1 for f in rep_mut.findings if f.rule_id == "CONTRACT_RESULT_DRIFT"), 2)

        # Corrupt `.amc/runs.json` fails `doctor --strict`.
        self._write(".amc/runs.json", '{"schema": "wrong/v0", "runs": []}\n')
        proc_bad_doc = _run_polaris("doctor", "--repo-root", str(self.root), "--strict", "--json")
        self.assertEqual(proc_bad_doc.returncode, 1, proc_bad_doc.stdout + proc_bad_doc.stderr)
        self.assertFalse(json.loads(proc_bad_doc.stdout)["run_ledger"]["valid"])

        # Re-recording onto a corrupt ledger fails closed (ValueError).
        with self.assertRaises(ValueError):
            record_run(self.root, run_id="r2", result_path="logs/run1.json", command="echo ok")


class GrokAdversarialAuditEdgeCaseTests(unittest.TestCase):
    """Covers all High, Medium, and Low adversarial audit findings (H1–H6, M1–M13)."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _write(self, rel: str, content: str) -> Path:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
        return path

    def test_h1_h2_h3_h4_firewall_and_abstract_depth_edge_cases(self) -> None:
        self._write(".amc/citations.json", json.dumps(_verified_ledger(), indent=2) + "\n")

        # H1: Corrupt `.amc/research/evidence.json` fails closed on governed lint.
        self._write(".amc/research/evidence.json", "{corrupt json\n")
        doc = self._write("docs/paper.md", _manuscript_with_ref())
        rep_corrupt = audit_file(doc, repo_root=self.root)
        self.assertIn("EVIDENCE_FIREWALL_VIOLATION", _rule_ids(rep_corrupt))

        # M9: Non-UTF-8 evidence.json and questions.json do not crash research artifact validation.
        (self.root / ".amc" / "research" / "evidence.json").write_bytes(b"\xff\xfe\x00bad")
        (self.root / ".amc" / "research" / "questions.json").write_bytes(b"\xff\xfe\x00bad")
        art_bin = validate_research_artifacts(self.root)
        self.assertFalse(art_bin["valid"])
        self.assertGreaterEqual(len(art_bin["errors"]), 2)
        (self.root / ".amc" / "research" / "questions.json").unlink()
        (self.root / ".amc" / "research" / "evidence.json").unlink()

        # H2: Legitimate title containing `Evidence:` / `Synthesis:` produces ZERO false positives.
        title_ledger = _verified_ledger(
            doi="10.1000/evtitle",
            title="Evidence: Synthesis: Methods in Organic Electronics",
            author="Author",
            year=2021,
        )
        self._write(".amc/citations.json", json.dumps(title_ledger, indent=2) + "\n")
        legit_title_doc = self._write(
            "docs/title.md",
            _manuscript_with_ref(
                ref_line=(
                    '<a id="ref-1"></a>[1] [Author, A. Evidence: Synthesis: Methods in Organic Electronics. '
                    "*Chem. Rev.* **10**, 1–10 (2021), doi:10.1000/evtitle](https://doi.org/10.1000/evtitle)"
                )
            ),
        )
        rep_title = audit_file(legit_title_doc, repo_root=self.root)
        self.assertNotIn("EVIDENCE_FIREWALL_VIOLATION", _rule_ids(rep_title))
        self.assertEqual(rep_title.error_count, 0, rep_title.findings)

        # H3: Bare DOI and bare arXiv locators in `INFERRED` rows are indexed by the identifier firewall.
        ev_bare = {
            "schema": EVIDENCE_SCHEMA,
            "entries": [
                {
                    "id": "ev-bare-doi",
                    "claim": "Unprefixed DOI claim",
                    "provenance": "INFERRED",
                    "locator": "10.1000/bare-inf#section:discussion",
                    "support": "advisory",
                },
                {
                    "id": "ev-bare-arxiv",
                    "claim": "Unprefixed arXiv claim",
                    "provenance": "INFERRED",
                    "locator": "2401.12345v2#p.4",
                    "support": "advisory",
                },
            ],
        }
        self._write(".amc/research/evidence.json", json.dumps(ev_bare, indent=2) + "\n")
        bare_doi_doc = self._write(
            "docs/bare_doi.md",
            _manuscript_with_ref(
                ref_line=(
                    '<a id="ref-1"></a>[1] [Author, A. Bare DOI. *Nat. Mater.* **5**, 1–5 (2021), '
                    "doi:10.1000/bare-inf](https://doi.org/10.1000/bare-inf)"
                )
            ),
        )
        self.assertIn("EVIDENCE_FIREWALL_VIOLATION", _rule_ids(audit_file(bare_doi_doc, repo_root=self.root)))
        bare_arxiv_doc = self._write(
            "docs/bare_arxiv.md",
            _manuscript_with_ref(
                ref_line=(
                    '<a id="ref-1"></a>[1] [Author, A. Bare ArXiv (2021), '
                    "arXiv:2401.12345](https://arxiv.org/abs/2401.12345)"
                )
            ),
        )
        self.assertIn("EVIDENCE_FIREWALL_VIOLATION", _rule_ids(audit_file(bare_arxiv_doc, repo_root=self.root)))

        # H4: `#section:abstract` cannot bypass D3 in research_profile, Claim Audit, or promote.
        ev_sec_abs = {
            "schema": EVIDENCE_SCHEMA,
            "entries": [
                {
                    "id": "ev-sec-abs",
                    "claim": "Disguised abstract locator",
                    "provenance": "EXTRACTED",
                    "locator": "doi:10.1000/demo1#section:abstract",
                    "support": "source_backed",
                }
            ],
        }
        self._write(".amc/research/evidence.json", json.dumps(ev_sec_abs, indent=2) + "\n")
        art_abs = validate_research_artifacts(self.root)
        self.assertTrue(any("LOCATOR_DEPTH_INSUFFICIENT" in w for w in art_abs["warnings"]), art_abs)
        prom_abs = promote_evidence(self.root, entry_ids=["ev-sec-abs"])
        self.assertFalse(prom_abs["ok"])
        self.assertEqual(prom_abs["rejected"][0]["reason"], "abstract_only_locator")

        self._write(".amc/citations.json", json.dumps(_verified_ledger(), indent=2) + "\n")
        (self.root / ".amc" / "research" / "evidence.json").unlink()
        sec_abs_doc = self._write(
            "docs/sec_abs.md",
            _manuscript_with_ref(
                body_extra=(
                    "## Claim Audit\n\n"
                    "| Ref | Claim | Locator | Status |\n"
                    "| --- | --- | --- | --- |\n"
                    "| [1] | Claim | `doi:10.1000/demo1#section:abstract` | supported |\n"
                )
            ),
        )
        self.assertIn(
            "LOCATOR_DEPTH_INSUFFICIENT",
            _rule_ids(audit_file(sec_abs_doc, repo_root=self.root, require_claim_audit=True)),
        )

    def test_m2_m3_m4_m5_claim_audit_table_edge_cases(self) -> None:
        ledger_two = {
            "schema": "amc.citations/v1",
            "records": [
                _verified_ledger(doi="10.1000/demo1", title="First Paper", author="Author", year=2021)["records"][0],
                _verified_ledger(doi="10.1000/demo2", title="Second Paper", author="Beta", year=2022)["records"][0],
            ],
        }
        self._write(".amc/citations.json", json.dumps(ledger_two, indent=2) + "\n")

        # M2 (escaped `\|`), M3 (`[1], [2]` without year pollution), M4 (non-audit metrics table under section), Chinese headers.
        complex_doc = self._write(
            "docs/complex_audit.md",
            (
                "# Complex Audit\n\n"
                "We combine both results ([Author, 2021](#ref-1); [Beta, 2022](#ref-2)).\n\n"
                "## Claim Audit\n\n"
                "| Metric | Value |\n"
                "| --- | --- |\n"
                "| Coverage | 100% |\n\n"
                "| 编号 | 论点 | 定位 | 状态 |\n"
                "| --- | --- | --- | --- |\n"
                "| [1], [2] (2021) | Scales as \\|J\\|^2 under hopping | `doi:10.1000/demo1#section:results` | 支持 |\n\n"
                "## References\n\n"
                '<a id="ref-1"></a>[1] [Author, A. First Paper. *Chem. Rev.* **10**, 1–10 (2021), '
                "doi:10.1000/demo1](https://doi.org/10.1000/demo1)  \n"
                '<a id="ref-2"></a>[2] [Beta, A. Second Paper. *Chem. Rev.* **11**, 1–10 (2022), '
                "doi:10.1000/demo2](https://doi.org/10.1000/demo2)\n\n"
                "<details>\n<summary>Contract</summary>\n\n"
                "```amc-spec\n"
                '{"schema": "amc.spec/v1", "tier": "manuscript", "authority": "manuscript"}\n'
                "```\n\n</details>\n"
            ),
        )
        rep_complex = audit_file(
            complex_doc, repo_root=self.root, require_verified_citations=True, require_claim_audit=True
        )
        self.assertEqual(rep_complex.error_count, 0, rep_complex.findings)
        self.assertEqual(rep_complex.warning_count, 0, rep_complex.findings)

        # M5: `not supported` and `supported (not independently verified)` must both fail CLAIM_AUDIT_FAILED.
        for bad_status in ("not supported", "supported (not independently verified)"):
            bad_doc = self._write(
                "docs/bad_status.md",
                _manuscript_with_ref(
                    body_extra=(
                        "## Claim Audit\n\n"
                        "| Ref | Claim | Locator | Status |\n"
                        "| --- | --- | --- | --- |\n"
                        f"| [1] | Claim | `doi:10.1000/demo1#section:results` | {bad_status} |\n"
                    )
                ),
            )
            rep_bad = audit_file(bad_doc, repo_root=self.root, require_claim_audit=True)
            self.assertIn("CLAIM_AUDIT_FAILED", _rule_ids(rep_bad), bad_status)

    def test_h5_h6_m1_m10_promote_atomicity_containment_and_fulltext_depth(self) -> None:
        # M1: Identifier-only locator without full-text anchor rejected as `missing_fulltext_locator`.
        # H5: Dual-DOI entry where 1st is valid and 2nd is retracted writes ZERO records to `.amc/citations.json`.
        ev_atomic = {
            "schema": EVIDENCE_SCHEMA,
            "entries": [
                {
                    "id": "ev-no-anchor",
                    "claim": "No page or section anchor.",
                    "provenance": "EXTRACTED",
                    "locator": "doi:10.1000/ok1",
                    "support": "source_backed",
                },
                {
                    "id": "ev-dual-retracted",
                    "claim": "Two DOIs where second is retracted.",
                    "provenance": "EXTRACTED",
                    "locator": "doi:10.1000/ok1#section:results;doi:10.1000/bad2#section:results",
                    "support": "source_backed",
                },
            ],
        }
        self._write(".amc/research/evidence.json", json.dumps(ev_atomic, indent=2) + "\n")

        def fake_http(url: str, **_kwargs) -> bytes:
            if "10.1000%2Fok1" in url or "10.1000/ok1" in url:
                if "crossref" in url:
                    return json.dumps(
                        {
                            "message": {
                                "title": ["Good Paper"],
                                "author": [{"family": "Good", "given": "A."}],
                                "issued": {"date-parts": [[2023]]},
                                "type": "journal-article",
                            }
                        }
                    ).encode("utf-8")
                return json.dumps({"display_name": "Good Paper", "is_retracted": False, "publication_year": 2023}).encode("utf-8")
            if "crossref" in url:
                return json.dumps(
                    {
                        "message": {
                            "title": ["Retracted Paper"],
                            "author": [{"family": "Bad", "given": "B."}],
                            "issued": {"date-parts": [[2023]]},
                            "type": "journal-article",
                        }
                    }
                ).encode("utf-8")
            return json.dumps({"display_name": "Retracted Paper", "is_retracted": True, "publication_year": 2023}).encode("utf-8")

        res = promote_evidence(self.root, online=True, write_ledger=True, http_get=fake_http)
        reasons = {r["id"]: r["reason"] for r in res["rejected"]}
        self.assertEqual(reasons["ev-no-anchor"], "missing_fulltext_locator")
        self.assertEqual(reasons["ev-dual-retracted"], "retracted_remote")
        self.assertFalse(res["ledger_written"])
        self.assertFalse((self.root / ".amc" / "citations.json").exists())

        # H6: `--claim-audit-out` and `--ledger` path traversal outside repo_root are rejected.
        with self.assertRaises(ValueError):
            promote_evidence(self.root, claim_audit_out=Path("../outside.md"))
        with self.assertRaises(ValueError):
            promote_evidence(self.root, online=True, write_ledger=True, ledger_path=Path("../outside.json"))

        # M10: Explicit missing `--ledger` does NOT silently inherit default `.amc/citations.json`.
        self._write(".amc/citations.json", json.dumps(_verified_ledger(doi="10.1000/ok1"), indent=2) + "\n")
        self._write(
            ".amc/research/evidence.json",
            json.dumps(
                {
                    "schema": EVIDENCE_SCHEMA,
                    "entries": [
                        {
                            "id": "ev-ok",
                            "claim": "Full-text verified.",
                            "provenance": "EXTRACTED",
                            "locator": "doi:10.1000/ok1#section:results",
                            "support": "source_backed",
                        }
                    ],
                }
            )
            + "\n",
        )
        res_custom = promote_evidence(self.root, ledger_path=Path(".amc/custom_missing.json"), online=False)
        self.assertEqual(res_custom["promoted"][0]["identifiers"][0]["status"], "pending_online_verification")

        # CLI `--strict` exits 1 when pending_online > 0; `--no-write` avoids writing ledger.
        proc_strict = _run_polaris(
            "promote", "--repo-root", str(self.root), "--ledger", ".amc/custom_missing.json", "--strict", "--json"
        )
        self.assertEqual(proc_strict.returncode, 1)

        # CLI malformed evidence exits 2 cleanly.
        (self.root / ".amc" / "research" / "evidence.json").write_bytes(b"\xff\xfe")
        proc_bad_ev = _run_polaris("promote", "--repo-root", str(self.root), "--json")
        self.assertEqual(proc_bad_ev.returncode, 2)

    def test_m6_m7_m11_m12_p2_and_socket_isolation_edge_cases(self) -> None:
        self._write(".amc/citations.json", json.dumps(_verified_ledger(), indent=2) + "\n")

        # M7: JSON with UTF-8 BOM, hyphenated keys, nested lists, zero value, tol=0, and NaN/bool rejection.
        bom_json = self.root / "logs" / "bom.json"
        bom_json.parent.mkdir(parents=True, exist_ok=True)
        bom_json.write_bytes(
            "\ufeff".encode("utf-8")
            + json.dumps(
                {
                    "zero-metric": 0,
                    "nested": [[{"val": 1.25}]],
                    "bad_bool": True,
                    "bad_nan": "NaN",
                }
            ).encode("utf-8")
        )
        # M6: CSV with quoted comma in value and embedded newline in another column.
        csv_path = self.root / "logs" / "quoted.csv"
        csv_path.write_text(
            'model,notes,split,score\n"A, B","line1\nline2",test,0.875\n',
            encoding="utf-8",
            newline="\n",
        )
        ok_doc = self._write(
            "docs/edge_ok.md",
            _manuscript_with_ref(
                spec_extra={
                    "results": [
                        {
                            "id": "r-zero",
                            "metric": "loss",
                            "unit": "1",
                            "path": "logs/bom.json",
                            "json_path": "zero-metric",
                            "expected_value": 0,
                            "tol": 0,
                        },
                        {
                            "id": "r-nested",
                            "metric": "val",
                            "unit": "1",
                            "path": "logs/bom.json",
                            "json_path": "nested[0][0].val",
                            "expected_value": 1.25,
                            "tol": 0,
                        },
                        {
                            "id": "r-csv-quoted",
                            "metric": "score",
                            "unit": "1",
                            "path": "logs/quoted.csv",
                            "csv_column": "score",
                            "csv_where": 'model="A, B",split=test',
                            "expected_value": 0.875,
                        },
                    ]
                }
            ),
        )
        rep_ok = audit_file(ok_doc, repo_root=self.root)
        self.assertEqual(rep_ok.error_count, 0, rep_ok.findings)

        # Bool / NaN extracted values fail CONTRACT_RESULT_DRIFT; tol=0 catches tiny drift.
        bad_vals_doc = self._write(
            "docs/edge_bad.md",
            _manuscript_with_ref(
                spec_extra={
                    "results": [
                        {
                            "id": "r-bool",
                            "metric": "b",
                            "unit": "1",
                            "path": "logs/bom.json",
                            "json_path": "bad_bool",
                            "expected_value": 1,
                        },
                        {
                            "id": "r-nan",
                            "metric": "n",
                            "unit": "1",
                            "path": "logs/bom.json",
                            "json_path": "bad_nan",
                            "expected_value": 0,
                        },
                        {
                            "id": "r-exact-tol0",
                            "metric": "val",
                            "unit": "1",
                            "path": "logs/bom.json",
                            "json_path": "nested[0][0].val",
                            "expected_value": 1.2500001,
                            "tol": 0,
                        },
                    ]
                }
            ),
        )
        rep_bad = audit_file(bad_vals_doc, repo_root=self.root)
        self.assertEqual(sum(1 for f in rep_bad.findings if f.rule_id == "CONTRACT_RESULT_DRIFT"), 3)

        # M11: Duplicate run_ids in `.amc/runs.json` rejected by load_run_ledger.
        digest = sha256_file(bom_json)
        self._write(
            ".amc/runs.json",
            json.dumps(
                {
                    "schema": EXPECTED_RUN_LEDGER_SCHEMA,
                    "runs": [
                        {"id": "dup", "command": "echo 1", "path": "logs/bom.json", "sha256": digest},
                        {"id": "dup", "command": "echo 2", "path": "logs/bom.json", "sha256": digest},
                    ],
                }
            )
            + "\n",
        )
        dup_ledger, dup_findings = load_run_ledger(self.root)
        self.assertIsNone(dup_ledger)
        self.assertTrue(any(f.rule_id == "INVALID_RUN_LEDGER" for f in dup_findings))

        # M12: `--runs-ledger` path traversal outside repo_root is rejected.
        with self.assertRaises(ValueError):
            record_run(
                self.root,
                run_id="r-esc",
                result_path="logs/bom.json",
                command="echo ok",
                runs_path="../outside_runs.json",
            )

        # Run-id path mismatch fails CONTRACT_RESULT_DRIFT.
        (self.root / ".amc" / "runs.json").unlink()
        record_run(self.root, run_id="r-bom", result_path="logs/bom.json", command="echo bom")
        mismatch_doc = self._write(
            "docs/run_mismatch.md",
            _manuscript_with_ref(
                spec_extra={
                    "results": [
                        {
                            "id": "r-wrong-path",
                            "metric": "score",
                            "unit": "1",
                            "path": "logs/quoted.csv",
                            "run_id": "r-bom",
                        }
                    ]
                }
            ),
        )
        self.assertIn("CONTRACT_RESULT_DRIFT", _rule_ids(audit_file(mismatch_doc, repo_root=self.root)))

        # Low: `lint` subprocess keeps BOTH `amc_mdspec.verify_citations` AND `amc_mdspec.promote` unloaded!
        probe_code = (
            "import sys; sys.path.insert(0, %r); "
            "from amc_mdspec import audit_file; "
            "audit_file(%r, repo_root=%r); "
            "assert 'amc_mdspec.verify_citations' not in sys.modules; "
            "assert 'amc_mdspec.promote' not in sys.modules; "
            "print('ISOLATED_OK')"
        ) % (str(SCRIPTS_DIR), str(ok_doc), str(self.root))
        proc_iso = subprocess.run([sys.executable, "-c", probe_code], capture_output=True, text=True, check=False)
        self.assertEqual(proc_iso.returncode, 0, proc_iso.stdout + proc_iso.stderr)
        self.assertIn("ISOLATED_OK", proc_iso.stdout)

    def test_promote_scaffolds_tight_multiline_references(self) -> None:
        from amc_mdspec.promote import render_claim_audit_markdown

        rec1 = _verified_ledger(doi="10.1000/one", title="First Work", author="Alpha", year=2021)["records"][0]
        rec2 = _verified_ledger(doi="10.1000/two", title="Second Work", author="Beta", year=2022)["records"][0]
        rendered = render_claim_audit_markdown(
            [
                {
                    "id": "ev-1",
                    "claim": "Claim one",
                    "locator": "doi:10.1000/one#section:results",
                    "identifiers": [{"id": "doi:10.1000/one", "record": rec1}],
                },
                {
                    "id": "ev-2",
                    "claim": "Claim two",
                    "locator": "doi:10.1000/two#section:results",
                    "identifiers": [{"id": "doi:10.1000/two", "record": rec2}],
                },
            ],
            lang="en",
        )
        ref_lines = [line for line in rendered.splitlines() if line.startswith('<a id="ref-')]
        self.assertEqual(len(ref_lines), 2, rendered)
        self.assertTrue(ref_lines[0].endswith("  "), repr(ref_lines[0]))
        self.assertFalse(ref_lines[1].endswith("  "), repr(ref_lines[1]))


if __name__ == "__main__":
    unittest.main()
