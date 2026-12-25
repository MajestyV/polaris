"""POLARIS v3.1 adapter wrappers and v3.2 note-graph / LightRAG falsifier tests."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
COMPOSE_ROOT = REPO_ROOT / "skills" / "polaris-compose"
SCRIPTS_DIR = COMPOSE_ROOT / "scripts"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from amc_mdspec.adapters import (  # noqa: E402
    assess_parse_escalation,
    build_scansci_queue,
    execute_scansci_queue,
    format_mineru_locator,
    ingest_contracrow_results,
    ingest_mineru_content_list,
    ingest_note_graph_bridges,
    plan_or_run_code_graph,
    plan_or_run_contracrow,
    plan_or_run_note_graph,
    run_mineru_escalation,
    scan_note_graph_inputs,
)
from amc_mdspec.benchmark_v32 import (  # noqa: E402
    evaluate_lightrag_falsifier,
    scaffold_benchmark_template,
    validate_corpus_manifest,
)
from amc_mdspec.research_profile import scaffold_research_workspace  # noqa: E402


def _run_cli(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / "polaris.py"), *args],
        cwd=str(cwd or REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _corpus_manifest(paper_count: int, *, parser: str = "mineru") -> dict[str, object]:
    documents = [
        {
            "doc_id": f"paper-{idx:03d}",
            "parsed_md_path": f"parsed/paper-{idx:03d}.md",
            "sha256": f"{idx:064x}",
            "shared_parser": parser,
        }
        for idx in range(1, paper_count + 1)
    ]
    return {
        "schema": "polaris.rag_corpus/v1",
        "shared_parser": parser,
        "documents": documents,
        "queries": [
            {
                "query_id": "q-001",
                "text": "Which parsed papers support the seeded claim?",
                "relevant_doc_ids": ["paper-001"],
                "seeded_contradiction": False,
                "expected_contradiction_doc_ids": [],
            },
            {
                "query_id": "q-002",
                "text": "Does paper-001 contradict the seeded claim?",
                "relevant_doc_ids": ["paper-001"],
                "seeded_contradiction": True,
                "expected_contradiction_doc_ids": ["paper-001"],
            },
        ],
    }


def _run_payload(
    *,
    system: str,
    parser: str = "mineru",
    retrieved: list[str] | None = None,
    predicted: list[str] | None = None,
    latency_ms: float = 100.0,
    tokens: int = 40,
    cited_provenance: str = "EXTRACTED",
    cited_locator: str = "paper-001:p1:b1",
    security_posture: dict[str, object] | None = None,
) -> dict[str, object]:
    hits = retrieved if retrieved is not None else ["paper-001"]
    contradictions = predicted if predicted is not None else ["paper-001"]
    cited = [
        {
            "doc_id": "paper-001",
            "locator": cited_locator,
            "provenance": cited_provenance,
            "cited": True,
        }
    ]
    payload: dict[str, object] = {
        "schema": "polaris.rag_run/v1",
        "system": system,
        "shared_parser": parser,
        "index_tokens": 10,
        "queries": [
            {
                "query_id": "q-001",
                "retrieved_doc_ids": hits,
                "predicted_contradiction_doc_ids": [],
                "latency_ms": latency_ms,
                "prompt_tokens": tokens,
                "completion_tokens": tokens,
                "cited_entries": cited,
            },
            {
                "query_id": "q-002",
                "retrieved_doc_ids": hits,
                "predicted_contradiction_doc_ids": contradictions,
                "latency_ms": latency_ms,
                "prompt_tokens": tokens,
                "completion_tokens": tokens,
                "cited_entries": cited,
            },
        ],
    }
    if security_posture is not None:
        payload["security_posture"] = security_posture
    return payload


class AdapterUnitTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        scaffold_research_workspace(self.root, topic="Adapter Tests")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _assert_epistemic_firewall(self) -> None:
        self.assertFalse((self.root / ".amc" / "citations.json").exists())
        evidence_path = self.root / ".amc" / "research" / "evidence.json"
        if evidence_path.is_file():
            payload = json.loads(evidence_path.read_text(encoding="utf-8"))
            for entry in payload.get("entries", []):
                if str(entry.get("adapter") or "").startswith("graphify"):
                    self.assertNotEqual(entry.get("provenance"), "EXTRACTED")
                    self.assertFalse(entry.get("citation_eligible"))

    def test_mineru_locator_escalation_remote_gate_and_ingest(self) -> None:
        locator = format_mineru_locator("paper-001", 2, 3)
        self.assertEqual(locator, "doc:paper-001/tier:mineru/page:2/block:3")

        dense = self.root / "dense.txt"
        dense.write_text(("E = m c^2 + \\alpha " * 30) + "\n", encoding="utf-8")
        assessment = assess_parse_escalation(dense)
        self.assertEqual(assessment["recommended_parser"], "mineru")

        pdf = self.root / "paper.pdf"
        pdf.write_bytes(b"%PDF-fake")
        blocked = run_mineru_escalation(pdf, remote=True, allow_remote=False, which_fn=lambda _: None)
        self.assertFalse(blocked["ok"])
        self.assertTrue(blocked["consent_required"])

        planned = run_mineru_escalation(
            pdf,
            reason="dense-math",
            remote=False,
            which_fn=lambda _: None,
        )
        self.assertTrue(planned["ok"])
        self.assertEqual(planned["mode"], "dry-run")
        self.assertEqual(planned["assessment"]["recommended_parser"], "mineru")

        content = self.root / "content_list.json"
        _write_json(
            content,
            [
                {"page_idx": 0, "text": "Extracted governing identity from page one."},
                {"page": 2, "latex": "F = -\\nabla U"},
            ],
        )
        ingested = ingest_mineru_content_list(content, repo_root=self.root, doc_id="paper-001")
        self.assertTrue(ingested["ok"])
        self.assertGreaterEqual(ingested["added"], 2)
        evidence = json.loads((self.root / ".amc" / "research" / "evidence.json").read_text(encoding="utf-8"))
        self.assertTrue(all(item["provenance"] == "EXTRACTED" for item in evidence["entries"]))
        self.assertTrue(all(item["citation_eligible"] is False for item in evidence["entries"]))
        self._assert_epistemic_firewall()

    def test_scansci_queue_confirm_and_forbidden_flags(self) -> None:
        queued = build_scansci_queue(self.root, identifiers=["10.1000/example", "arXiv:0000.00000"])
        self.assertTrue(queued["ok"])
        self.assertEqual(queued["queue"]["download_strategy"], "legal_only")
        self.assertFalse(queued["queue"]["scihub_enabled"])

        dry = execute_scansci_queue(self.root, execute=False, env={}, which_fn=lambda _: None)
        self.assertTrue(dry["ok"])
        self.assertEqual(dry["mode"], "dry-run")

        unconfirmed = execute_scansci_queue(self.root, execute=True, confirm=False, env={}, which_fn=lambda _: None)
        self.assertFalse(unconfirmed["ok"])
        self.assertTrue(unconfirmed["confirmation_required"])

        forbidden = execute_scansci_queue(
            self.root,
            execute=True,
            confirm=True,
            extra_args=["--scihub"],
            env={},
            which_fn=lambda _: "/usr/bin/scansci-pdf",
        )
        self.assertFalse(forbidden["ok"])
        self.assertIn("Forbidden ScanSci flag", forbidden["error"])

        missing_bin = execute_scansci_queue(
            self.root,
            execute=True,
            confirm=True,
            env={},
            which_fn=lambda _: None,
        )
        self.assertFalse(missing_bin["ok"])
        self.assertIn("not available", missing_bin["error"])
        self._assert_epistemic_firewall()

    def test_contracrow_requires_claims_and_downgrades_locator_free_results(self) -> None:
        empty = plan_or_run_contracrow(self.root, paper_dir=self.root / "papers", claims=[], which_fn=lambda _: None)
        self.assertFalse(empty["ok"])

        planned = plan_or_run_contracrow(
            self.root,
            paper_dir=self.root / "papers",
            claims=["The interface remains stable under bias."],
            which_fn=lambda _: None,
        )
        self.assertTrue(planned["ok"])
        self.assertEqual(planned["mode"], "dry-run")
        self.assertEqual(planned["commands"][0][:3], ["pqa", "--settings", "contracrow"])

        results = self.root / "contracrow.json"
        _write_json(
            results,
            {
                "results": [
                    {
                        "claim": "Supported excerpt with a page locator.",
                        "locator": "paper-001:p4",
                        "support": "agreement",
                    },
                    {
                        "claim": "Locator-free contradiction candidate.",
                        "support": "contradiction",
                    },
                ]
            },
        )
        ingested = ingest_contracrow_results(results, repo_root=self.root)
        self.assertTrue(ingested["ok"])
        evidence = json.loads((self.root / ".amc" / "research" / "evidence.json").read_text(encoding="utf-8"))
        by_claim = {item["claim"]: item for item in evidence["entries"]}
        self.assertEqual(by_claim["Supported excerpt with a page locator."]["provenance"], "EXTRACTED")
        self.assertEqual(by_claim["Locator-free contradiction candidate."]["provenance"], "INFERRED")
        self.assertFalse(by_claim["Locator-free contradiction candidate."]["citation_eligible"])
        self._assert_epistemic_firewall()

    def test_code_graph_dry_run_and_spec_audit(self) -> None:
        src = self.root / "src"
        src.mkdir()
        (src / "solver.py").write_text("def step_update(x):\n    return x\n", encoding="utf-8")
        (src / "core.vhd").write_text("entity core is\nend core;\n", encoding="utf-8")
        spec = self.root / "spec.md"
        spec.write_text(
            "# Spec\n\n```amc-spec\n"
            + json.dumps(
                {
                    "schema": "amc.spec/v1",
                    "tier": "spec",
                    "modules": [{"path": "src/solver.py", "callables": ["step_update"]}],
                }
            )
            + "\n```\n",
            encoding="utf-8",
        )
        graph = self.root / "graph.json"
        _write_json(
            graph,
            {
                "nodes": [{"id": "step_update", "name": "step_update"}, {"id": "helper", "name": "helper"}],
                "edges": [{"source": "step_update", "target": "helper"}],
            },
        )
        plan = plan_or_run_code_graph(
            self.root,
            target_dir=src,
            spec_paths=[spec],
            graph_json=graph,
            which_fn=lambda _: None,
        )
        self.assertTrue(plan["ok"])
        self.assertEqual(plan["command"], ["graphify", str(src), "--code-only"])
        self.assertEqual(plan["llm_credits"], 0)
        self.assertTrue(any(path.endswith("solver.py") for path in plan["graphify_code_only_files"]))
        self.assertTrue(any(path.endswith("core.vhd") for path in plan["polaris_exclusive_files"]))
        self.assertTrue(plan["spec_audit"]["matched_nodes"])
        self.assertIn("helper", plan["spec_audit"]["advisory_impact_neighbors"])
        self._assert_epistemic_firewall()

    def test_note_graph_rejects_pdf_stamps_inferred_ambiguous_and_local_links(self) -> None:
        notes = self.root / "notes"
        (notes / "alpha").mkdir(parents=True)
        (notes / "beta").mkdir(parents=True)
        (notes / "alpha" / "one.md").write_text("See [[two]] and [missing](gone.md).\n", encoding="utf-8")
        (notes / "beta" / "two.md").write_text("Cross-community note.\n", encoding="utf-8")
        (notes / "raw.pdf").write_bytes(b"%PDF-fake")

        rejected = scan_note_graph_inputs(notes)
        self.assertFalse(rejected["ok"])
        self.assertTrue(rejected["pdf_files"])

        blocked = plan_or_run_note_graph(self.root, notes_dir=notes, mode="local-links")
        self.assertFalse(blocked["ok"])

        (notes / "raw.pdf").unlink()
        local = plan_or_run_note_graph(
            self.root,
            notes_dir=notes,
            mode="local-links",
            ingest_to_evidence=True,
        )
        self.assertTrue(local["ok"])
        self.assertEqual(local["llm_credits"], 0)
        provenances = {item["provenance"] for item in local["bridges"]}
        self.assertTrue(provenances <= {"INFERRED", "AMBIGUOUS"})
        self.assertIn("INFERRED", provenances)
        self.assertIn("AMBIGUOUS", provenances)
        self.assertTrue(all(item["citation_eligible"] is False for item in local["bridges"]))

        graphify_plan = plan_or_run_note_graph(
            self.root,
            notes_dir=notes,
            mode="graphify",
            execute=True,
            opt_in=False,
            which_fn=lambda _: "/usr/bin/graphify",
        )
        self.assertFalse(graphify_plan["ok"])
        self.assertTrue(graphify_plan["opt_in_required"])

        graph_json = self.root / "note-graph.json"
        _write_json(
            graph_json,
            {
                "nodes": [
                    {"id": "one", "community": "alpha"},
                    {"id": "two", "community": "beta"},
                    {"id": "three", "community": "beta"},
                ],
                "edges": [
                    {"source": "one", "target": "two", "confidence": 0.9},
                    {"source": "two", "target": "three", "relation": "AMBIGUOUS", "confidence": 0.2},
                ],
                "surprising_connections": [{"source": "one", "target": "two"}],
            },
        )
        ingested = ingest_note_graph_bridges(graph_json, repo_root=self.root)
        self.assertTrue(ingested["ok"])
        evidence = json.loads((self.root / ".amc" / "research" / "evidence.json").read_text(encoding="utf-8"))
        graph_entries = [item for item in evidence["entries"] if item.get("adapter") == "graphify-note-graph"]
        self.assertTrue(graph_entries)
        self.assertTrue(all(item["provenance"] in {"INFERRED", "AMBIGUOUS"} for item in graph_entries))
        self.assertFalse(any(item["provenance"] == "EXTRACTED" for item in graph_entries))
        self._assert_epistemic_firewall()


class FalsifierHarnessTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _write_eval_inputs(
        self,
        *,
        paper_count: int,
        baseline: dict[str, object],
        candidate: dict[str, object],
        parser: str = "mineru",
    ) -> tuple[Path, Path, Path]:
        manifest_path = self.root / "corpus.json"
        baseline_path = self.root / "baseline.json"
        candidate_path = self.root / "candidate.json"
        _write_json(manifest_path, _corpus_manifest(paper_count, parser=parser))
        _write_json(baseline_path, baseline)
        _write_json(candidate_path, candidate)
        return manifest_path, baseline_path, candidate_path

    def test_under_200_blocks_without_smoke_test(self) -> None:
        manifest, baseline, candidate = self._write_eval_inputs(
            paper_count=2,
            baseline=_run_payload(system="paper-qa+graphify", retrieved=[]),
            candidate=_run_payload(
                system="LightRAG",
                security_posture={"host": "127.0.0.1", "auth_enabled": True},
            ),
        )
        blocked = validate_corpus_manifest(manifest)
        self.assertFalse(blocked["ok"])
        report = evaluate_lightrag_falsifier(manifest, baseline, candidate, repo_root=self.root, env={})
        self.assertEqual(report["decision"], "BLOCKED_CORPUS_TOO_SMALL")
        self.assertFalse(report["ok"])

    def test_smoke_test_stamp_never_approves(self) -> None:
        manifest, baseline, candidate = self._write_eval_inputs(
            paper_count=2,
            baseline=_run_payload(system="paper-qa+graphify", retrieved=[]),
            candidate=_run_payload(
                system="LightRAG",
                security_posture={"host": "127.0.0.1", "auth_enabled": True},
            ),
        )
        report = evaluate_lightrag_falsifier(
            manifest,
            baseline,
            candidate,
            repo_root=self.root,
            env={},
            allow_smoke_test=True,
        )
        self.assertEqual(report["decision"], "SMOKE_TEST_ONLY_NOT_ELIGIBLE_FOR_GATE")
        self.assertTrue(report["ok"])
        self.assertTrue(report["smoke_test"])
        self.assertFalse(report["eligible_for_gate"])
        self.assertTrue(report["would_pass_thresholds"])

    def test_approve_reject_security_and_parser_confound_gates(self) -> None:
        local_auth = {"host": "127.0.0.1", "auth_enabled": True}
        approve_manifest, approve_base, approve_cand = self._write_eval_inputs(
            paper_count=200,
            baseline=_run_payload(system="paper-qa+graphify", retrieved=[]),
            candidate=_run_payload(system="LightRAG", security_posture=local_auth),
        )
        approved = evaluate_lightrag_falsifier(
            approve_manifest,
            approve_base,
            approve_cand,
            repo_root=self.root,
            env={},
        )
        self.assertEqual(approved["decision"], "APPROVE_LIGHTRAG_ADAPTER")
        self.assertTrue(approved["ok"])
        self.assertTrue(approved["eligible_for_gate"])

        reject_manifest, reject_base, reject_cand = self._write_eval_inputs(
            paper_count=200,
            baseline=_run_payload(system="paper-qa+graphify"),
            candidate=_run_payload(
                system="LightRAG",
                retrieved=[],
                predicted=[],
                security_posture=local_auth,
            ),
        )
        rejected = evaluate_lightrag_falsifier(
            reject_manifest,
            reject_base,
            reject_cand,
            repo_root=self.root,
            env={},
        )
        self.assertEqual(rejected["decision"], "REJECT_KEEP_SIMPLE_STACK")
        self.assertTrue(rejected["ok"])
        self.assertIn("quality", rejected["failed_gates"])

        security_manifest, security_base, security_cand = self._write_eval_inputs(
            paper_count=200,
            baseline=_run_payload(system="paper-qa+graphify", retrieved=[]),
            candidate=_run_payload(
                system="LightRAG",
                security_posture={"host": "0.0.0.0", "auth_enabled": False},
            ),
        )
        security = evaluate_lightrag_falsifier(
            security_manifest,
            security_base,
            security_cand,
            repo_root=self.root,
            env={},
        )
        self.assertEqual(security["decision"], "BLOCKED_SECURITY_NONCOMPLIANT")
        self.assertFalse(security["ok"])

        parser_manifest, parser_base, parser_cand = self._write_eval_inputs(
            paper_count=200,
            baseline=_run_payload(system="paper-qa+graphify", retrieved=[]),
            candidate=_run_payload(
                system="LightRAG",
                parser="paper-processing",
                security_posture=local_auth,
            ),
        )
        confounded = evaluate_lightrag_falsifier(
            parser_manifest,
            parser_base,
            parser_cand,
            repo_root=self.root,
            env={},
        )
        self.assertEqual(confounded["decision"], "BLOCKED_PARSER_CONFOUNDED")
        self.assertFalse(confounded["ok"])

        raw_pdf_manifest = self.root / "raw-pdf.json"
        payload = _corpus_manifest(200)
        payload["documents"][0]["parsed_md_path"] = "papers/paper-001.pdf"  # type: ignore[index]
        _write_json(raw_pdf_manifest, payload)
        invalid = validate_corpus_manifest(raw_pdf_manifest)
        self.assertFalse(invalid["ok"])
        self.assertTrue(any("raw PDF" in err for err in invalid["errors"]))


class AdapterAndEvalCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        scaffold_research_workspace(self.root, topic="CLI Adapter Tests")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_adapter_status_and_subcommand_gates(self) -> None:
        status = _run_cli("adapter", "status", "--repo-root", str(self.root), "--json")
        self.assertEqual(status.returncode, 0, status.stdout + status.stderr)
        status_payload = json.loads(status.stdout)
        self.assertEqual(status_payload["adapter_command"], "status")
        self.assertIn("mineru", status_payload["optional_adapters"])

        pdf = self.root / "paper.pdf"
        pdf.write_bytes(b"%PDF-fake")
        remote_blocked = _run_cli(
            "adapter",
            "parse-escalate",
            str(pdf),
            "--remote",
            "--repo-root",
            str(self.root),
            "--json",
        )
        self.assertEqual(remote_blocked.returncode, 1, remote_blocked.stdout + remote_blocked.stderr)
        remote_payload = json.loads(remote_blocked.stdout)
        self.assertFalse(remote_payload["ok"])
        self.assertTrue(remote_payload["consent_required"])

        planned = _run_cli(
            "adapter",
            "parse-escalate",
            str(pdf),
            "--reason",
            "scanned",
            "--repo-root",
            str(self.root),
            "--json",
        )
        self.assertEqual(planned.returncode, 0, planned.stdout + planned.stderr)
        self.assertEqual(json.loads(planned.stdout)["mode"], "dry-run")

        queue = _run_cli(
            "adapter",
            "scansci-queue",
            "--add",
            "10.1000/example",
            "--repo-root",
            str(self.root),
            "--json",
        )
        self.assertEqual(queue.returncode, 0, queue.stdout + queue.stderr)
        self.assertTrue((self.root / ".amc" / "research" / "download-queue.json").is_file())

        unconfirmed = _run_cli(
            "adapter",
            "scansci-queue",
            "--execute",
            "--repo-root",
            str(self.root),
            "--json",
        )
        self.assertEqual(unconfirmed.returncode, 1, unconfirmed.stdout + unconfirmed.stderr)
        self.assertIn("confirm", unconfirmed.stdout.lower() + unconfirmed.stderr.lower())

        forbidden = _run_cli(
            "adapter",
            "scansci-queue",
            "--execute",
            "--confirm",
            "--extra-arg=--scihub",
            "--repo-root",
            str(self.root),
            "--json",
        )
        self.assertEqual(forbidden.returncode, 1, forbidden.stdout + forbidden.stderr)
        self.assertIn("Forbidden", forbidden.stdout)

        papers = self.root / "papers"
        papers.mkdir()
        contra = _run_cli(
            "adapter",
            "contracrow",
            "--paper-dir",
            str(papers),
            "--claim",
            "The measured gap remains open.",
            "--repo-root",
            str(self.root),
            "--json",
        )
        self.assertEqual(contra.returncode, 0, contra.stdout + contra.stderr)
        self.assertEqual(json.loads(contra.stdout)["adapter"], "paper-qa")

        src = self.root / "src"
        src.mkdir()
        (src / "mod.py").write_text("x = 1\n", encoding="utf-8")
        code = _run_cli(
            "adapter",
            "code-graph",
            "--target-dir",
            str(src),
            "--repo-root",
            str(self.root),
            "--json",
        )
        self.assertEqual(code.returncode, 0, code.stdout + code.stderr)
        self.assertEqual(json.loads(code.stdout)["llm_credits"], 0)

        notes = self.root / "notes"
        notes.mkdir()
        (notes / "a.md").write_text("Note A\n", encoding="utf-8")
        (notes / "paper.pdf").write_bytes(b"%PDF-fake")
        pdf_block = _run_cli(
            "adapter",
            "note-graph",
            str(notes),
            "--mode",
            "local-links",
            "--repo-root",
            str(self.root),
            "--json",
        )
        self.assertEqual(pdf_block.returncode, 1, pdf_block.stdout + pdf_block.stderr)
        self.assertIn("raw PDFs", pdf_block.stdout)

        (notes / "paper.pdf").unlink()
        (notes / "community-b").mkdir()
        (notes / "community-b" / "b.md").write_text("See [[a]].\n", encoding="utf-8")
        local = _run_cli(
            "adapter",
            "note-graph",
            str(notes),
            "--mode",
            "local-links",
            "--ingest-to-evidence",
            "--repo-root",
            str(self.root),
            "--json",
        )
        self.assertEqual(local.returncode, 0, local.stdout + local.stderr)
        local_payload = json.loads(local.stdout)
        self.assertTrue(all(item["provenance"] in {"INFERRED", "AMBIGUOUS"} for item in local_payload["bridges"]))
        self.assertFalse((self.root / ".amc" / "citations.json").exists())

    def test_eval_rag_cli_scaffold_smoke_under_200_and_strict(self) -> None:
        scaffold_dir = self.root / "templates"
        scaffolded = _run_cli("eval-rag", "--scaffold-dir", str(scaffold_dir), "--format", "json")
        self.assertEqual(scaffolded.returncode, 0, scaffolded.stdout + scaffolded.stderr)
        written = json.loads(scaffolded.stdout)["written"]
        self.assertEqual(len(written), 3)
        self.assertTrue((scaffold_dir / "corpus_manifest.example.json").is_file())

        smoke = _run_cli(
            "eval-rag",
            "--manifest",
            str(scaffold_dir / "corpus_manifest.example.json"),
            "--baseline",
            str(scaffold_dir / "baseline_run.example.json"),
            "--candidate",
            str(scaffold_dir / "candidate_run.example.json"),
            "--repo-root",
            str(self.root),
            "--smoke-test",
            "--format",
            "json",
        )
        self.assertEqual(smoke.returncode, 0, smoke.stdout + smoke.stderr)
        smoke_report = json.loads(smoke.stdout)
        self.assertEqual(smoke_report["decision"], "SMOKE_TEST_ONLY_NOT_ELIGIBLE_FOR_GATE")

        under = _run_cli(
            "eval-rag",
            "--manifest",
            str(scaffold_dir / "corpus_manifest.example.json"),
            "--baseline",
            str(scaffold_dir / "baseline_run.example.json"),
            "--candidate",
            str(scaffold_dir / "candidate_run.example.json"),
            "--repo-root",
            str(self.root),
            "--format",
            "json",
        )
        self.assertEqual(under.returncode, 1, under.stdout + under.stderr)
        self.assertEqual(json.loads(under.stdout)["decision"], "BLOCKED_CORPUS_TOO_SMALL")

        local_auth = {"host": "127.0.0.1", "auth_enabled": True}
        manifest = self.root / "corpus200.json"
        baseline = self.root / "baseline200.json"
        candidate = self.root / "candidate200.json"
        _write_json(manifest, _corpus_manifest(200))
        _write_json(baseline, _run_payload(system="paper-qa+graphify", retrieved=[]))
        _write_json(candidate, _run_payload(system="LightRAG", security_posture=local_auth))
        approved = _run_cli(
            "eval-rag",
            "--manifest",
            str(manifest),
            "--baseline",
            str(baseline),
            "--candidate",
            str(candidate),
            "--repo-root",
            str(self.root),
            "--format",
            "json",
            "--strict",
        )
        self.assertEqual(approved.returncode, 0, approved.stdout + approved.stderr)
        self.assertEqual(json.loads(approved.stdout)["decision"], "APPROVE_LIGHTRAG_ADAPTER")

        bad_candidate = self.root / "candidate-insecure.json"
        _write_json(
            bad_candidate,
            _run_payload(system="LightRAG", security_posture={"host": "0.0.0.0", "auth_enabled": True}),
        )
        security = _run_cli(
            "eval-rag",
            "--manifest",
            str(manifest),
            "--baseline",
            str(baseline),
            "--candidate",
            str(bad_candidate),
            "--repo-root",
            str(self.root),
            "--format",
            "json",
        )
        self.assertEqual(security.returncode, 1, security.stdout + security.stderr)
        self.assertEqual(json.loads(security.stdout)["decision"], "BLOCKED_SECURITY_NONCOMPLIANT")

        confound_candidate = self.root / "candidate-parser.json"
        _write_json(
            confound_candidate,
            _run_payload(system="LightRAG", parser="paper-processing", security_posture=local_auth),
        )
        confound = _run_cli(
            "eval-rag",
            "--manifest",
            str(manifest),
            "--baseline",
            str(baseline),
            "--candidate",
            str(confound_candidate),
            "--repo-root",
            str(self.root),
            "--format",
            "json",
        )
        self.assertEqual(confound.returncode, 1, confound.stdout + confound.stderr)
        self.assertEqual(json.loads(confound.stdout)["decision"], "BLOCKED_PARSER_CONFOUNDED")

        reject_candidate = self.root / "candidate-reject.json"
        _write_json(
            baseline,
            _run_payload(system="paper-qa+graphify"),
        )
        _write_json(
            reject_candidate,
            _run_payload(system="LightRAG", retrieved=[], predicted=[], security_posture=local_auth),
        )
        rejected = _run_cli(
            "eval-rag",
            "--manifest",
            str(manifest),
            "--baseline",
            str(baseline),
            "--candidate",
            str(reject_candidate),
            "--repo-root",
            str(self.root),
            "--format",
            "json",
            "--strict",
        )
        self.assertEqual(rejected.returncode, 1, rejected.stdout + rejected.stderr)
        self.assertEqual(json.loads(rejected.stdout)["decision"], "REJECT_KEEP_SIMPLE_STACK")

        templates = scaffold_benchmark_template(self.root / "direct-templates")
        self.assertEqual(len(templates), 3)

    def test_grok_audit_regressions_h1_through_m11(self) -> None:
        local_auth = {"host": "127.0.0.1", "auth_enabled": True}

        # H1: --min-papers 2 CANNOT approve a 2-paper corpus (clamped to >=200).
        small_manifest = self.root / "small2.json"
        small_base = self.root / "small_base.json"
        small_cand = self.root / "small_cand.json"
        _write_json(small_manifest, _corpus_manifest(2))
        _write_json(small_base, _run_payload(system="paper-qa+graphify", retrieved=[]))
        _write_json(small_cand, _run_payload(system="LightRAG", security_posture=local_auth))
        h1_cli = _run_cli(
            "eval-rag",
            "--manifest",
            str(small_manifest),
            "--baseline",
            str(small_base),
            "--candidate",
            str(small_cand),
            "--min-papers",
            "2",
            "--repo-root",
            str(self.root),
            "--json",
            "--strict",
        )
        self.assertEqual(h1_cli.returncode, 1, h1_cli.stdout + h1_cli.stderr)
        self.assertEqual(json.loads(h1_cli.stdout)["decision"], "BLOCKED_CORPUS_TOO_SMALL")

        # H1b: --min-papers 2 --smoke-test still stamps SMOKE_TEST_ONLY_NOT_ELIGIBLE_FOR_GATE.
        h1_smoke = _run_cli(
            "eval-rag",
            "--manifest",
            str(small_manifest),
            "--baseline",
            str(small_base),
            "--candidate",
            str(small_cand),
            "--min-papers",
            "2",
            "--smoke-test",
            "--repo-root",
            str(self.root),
            "--json",
            "--strict",
        )
        self.assertEqual(h1_smoke.returncode, 1, h1_smoke.stdout + h1_smoke.stderr)
        self.assertEqual(json.loads(h1_smoke.stdout)["decision"], "SMOKE_TEST_ONLY_NOT_ELIGIBLE_FOR_GATE")

        # M1 & M2: Empty cited_entries and omitted latency_ms fail provenance & latency gates (never vacuously pass).
        m200 = self.root / "m200.json"
        b200 = self.root / "b200.json"
        c_empty = self.root / "c_empty.json"
        _write_json(m200, _corpus_manifest(200))
        _write_json(b200, _run_payload(system="paper-qa+graphify", retrieved=[]))
        cand_bad = _run_payload(system="LightRAG", security_posture=local_auth)
        for q in cand_bad["queries"]:  # type: ignore[index]
            q["cited_entries"] = []  # type: ignore[index]
            del q["latency_ms"]  # type: ignore[attr-defined]
        _write_json(c_empty, cand_bad)
        r_empty = evaluate_lightrag_falsifier(m200, b200, c_empty, repo_root=self.root, env={})
        self.assertEqual(r_empty["decision"], "REJECT_KEEP_SIMPLE_STACK")
        self.assertIn("provenance", r_empty["failed_gates"])
        self.assertIn("latency", r_empty["failed_gates"])

        # M3: lightrag_binary_available + lone LLM_BINDING .env blocks eval-rag just like doctor --strict.
        env_dir = self.root / "env_lr"
        env_dir.mkdir()
        (env_dir / ".env").write_text("LLM_BINDING=openai\n", encoding="utf-8")
        c_good = self.root / "c_good.json"
        _write_json(c_good, _run_payload(system="LightRAG", security_posture=local_auth))
        r_m3 = evaluate_lightrag_falsifier(
            m200, b200, c_good, repo_root=env_dir, cwd=env_dir, env={}, lightrag_binary_available=True
        )
        self.assertEqual(r_m3["decision"], "BLOCKED_SECURITY_NONCOMPLIANT")

        # M4: ScanSci allowlist blocks --config / -c / unlisted flags AND tampered queue JSON.
        q_path = self.root / ".amc" / "research" / "download-queue.json"
        build_scansci_queue(self.root, identifiers=["10.1000/a"], force=True)
        for bad_args in (["--config", "grey.yaml"], ["-c", "grey.yaml"], ["--unknown-flag"]):
            res_bad = execute_scansci_queue(
                self.root, execute=False, extra_args=bad_args, env={}, which_fn=lambda _: "/usr/bin/scansci-pdf"
            )
            self.assertFalse(res_bad["ok"], f"Expected rejection for {bad_args}")
        # Tamper queue JSON to scihub_enabled=True -> rejected even in dry-run!
        tampered = json.loads(q_path.read_text(encoding="utf-8"))
        tampered["scihub_enabled"] = True
        _write_json(q_path, tampered)
        res_tampered = execute_scansci_queue(self.root, execute=False, env={}, which_fn=lambda _: None)
        self.assertFalse(res_tampered["ok"])
        self.assertIn("non-compliant", res_tampered["error"].lower())

        # M5: Unbulleted plain-text claims.txt works cleanly in contracrow CLI.
        claims_txt = self.root / "claims.txt"
        claims_txt.write_text("# header comment\nFirst plain text claim without bullet.\n2. Second numbered claim.\n", encoding="utf-8")
        papers = self.root / "papers_m5"
        papers.mkdir()
        m5_cli = _run_cli(
            "adapter",
            "contracrow",
            "--paper-dir",
            str(papers),
            "--claims-file",
            str(claims_txt),
            "--repo-root",
            str(self.root),
            "--json",
        )
        self.assertEqual(m5_cli.returncode, 0, m5_cli.stdout + m5_cli.stderr)
        m5_payload = json.loads(m5_cli.stdout)
        self.assertEqual(len(m5_payload["claims"]), 2)

        # M8: Mixed-case .Pdf is rejected AND uppercase .MD is scanned in note-graph.
        notes_m8 = self.root / "notes_m8"
        notes_m8.mkdir()
        (notes_m8 / "UPPER.MD").write_text("# Uppercase Markdown Note\n", encoding="utf-8")
        (notes_m8 / "Sneaky.Pdf").write_bytes(b"%PDF-1.4")
        self.assertFalse(scan_note_graph_inputs(notes_m8)["ok"])
        (notes_m8 / "Sneaky.Pdf").unlink()
        ok_scan = scan_note_graph_inputs(notes_m8)
        self.assertTrue(ok_scan["ok"])
        self.assertEqual(ok_scan["md_count"], 1)

        # M10: Missing query result in baseline blocks as BLOCKED_INCOMPLETE_RUN.
        b_incomplete = self.root / "b_incomplete.json"
        base_missing = _run_payload(system="paper-qa+graphify", retrieved=[])
        base_missing["queries"] = [base_missing["queries"][0]]  # type: ignore[index]
        _write_json(b_incomplete, base_missing)
        r_m10 = evaluate_lightrag_falsifier(m200, b_incomplete, c_good, repo_root=self.root, env={})
        self.assertEqual(r_m10["decision"], "BLOCKED_INCOMPLETE_RUN")

        # M11: Zero seeded contradiction queries blocks gate-eligible manifest.
        m_no_contra = self.root / "m_no_contra.json"
        mc = _corpus_manifest(200)
        mc["queries"] = [mc["queries"][0]]  # type: ignore[index]
        _write_json(m_no_contra, mc)
        r_m11 = evaluate_lightrag_falsifier(m_no_contra, b200, c_good, repo_root=self.root, env={})
        self.assertEqual(r_m11["decision"], "BLOCKED_INVALID_MANIFEST")
        self.assertTrue(any("seeded_contradiction" in e for e in r_m11["errors"]))

    def test_grok_round2_audit_regressions(self) -> None:
        local_auth = {"host": "127.0.0.1", "auth_enabled": True}

        # 1. ScanSci value-slot smuggling (`--timeout --scihub`, `--proxy -c grey.yaml`) & positional extras MUST fail.
        build_scansci_queue(self.root, identifiers=["10.1000/safe"], force=True)
        for smuggled in (
            ["--timeout", "--scihub"],
            ["--timeout", "--config", "grey.yaml"],
            ["--timeout", "--strategy", "fastest"],
            ["--proxy", "-c", "grey.yaml"],
            ["--timeout"],
            ["--verbose=true"],
            ["unqueued-extra-doi"],
        ):
            res = execute_scansci_queue(
                self.root, execute=False, extra_args=smuggled, env={}, which_fn=lambda _: "/usr/bin/scansci-pdf"
            )
            self.assertFalse(res["ok"], f"Expected smuggled args rejection for {smuggled}")
        # Valid allowlisted extra arg still passes and places `--strategy legal_only -- <ident>` last.
        res_ok = execute_scansci_queue(
            self.root,
            execute=False,
            extra_args=["--timeout", "30", "--verbose"],
            env={},
            which_fn=lambda _: None,
        )
        self.assertTrue(res_ok["ok"], res_ok)
        self.assertEqual(res_ok["commands"][0][-4:], ["--strategy", "legal_only", "--", "10.1000/safe"])

        # 2. Uncited placeholder entries (`cited: False`) cannot satisfy provenance gate.
        m200 = self.root / "r2_m200.json"
        b200 = self.root / "r2_b200.json"
        c_uncited = self.root / "r2_c_uncited.json"
        _write_json(m200, _corpus_manifest(200))
        _write_json(b200, _run_payload(system="paper-qa+graphify", retrieved=[]))
        cand_placeholder = _run_payload(system="LightRAG", security_posture=local_auth)
        for q in cand_placeholder["queries"]:  # type: ignore[index]
            q["cited_entries"] = [{"doc_id": "paper-001", "provenance": "INFERRED", "cited": False}]  # type: ignore[index]
        _write_json(c_uncited, cand_placeholder)
        r_uncited = evaluate_lightrag_falsifier(m200, b200, c_uncited, repo_root=self.root, env={})
        self.assertEqual(r_uncited["decision"], "REJECT_KEEP_SIMPLE_STACK")
        self.assertIn("provenance", r_uncited["failed_gates"])

        # 3. Omitted tokens & cost cannot pass cost gate vacuously (0 / 1 = 0.0).
        b_nocost = self.root / "r2_b_nocost.json"
        c_nocost = self.root / "r2_c_nocost.json"
        bp_nc = _run_payload(system="paper-qa+graphify", retrieved=[], tokens=0)
        cp_nc = _run_payload(system="LightRAG", security_posture=local_auth, tokens=0)
        bp_nc["index_tokens"] = 0
        cp_nc["index_tokens"] = 0
        _write_json(b_nocost, bp_nc)
        _write_json(c_nocost, cp_nc)
        r_nocost = evaluate_lightrag_falsifier(m200, b_nocost, c_nocost, repo_root=self.root, env={})
        self.assertEqual(r_nocost["decision"], "REJECT_KEEP_SIMPLE_STACK")
        self.assertIn("cost", r_nocost["failed_gates"])

        # 4. Baseline missing latency_ms fails latency gate (not candidate-only).
        b_nolat = self.root / "r2_b_nolat.json"
        c_good = self.root / "r2_c_good.json"
        bp_nl = _run_payload(system="paper-qa+graphify", retrieved=[])
        del bp_nl["queries"][0]["latency_ms"]  # type: ignore[index]
        _write_json(b_nolat, bp_nl)
        _write_json(c_good, _run_payload(system="LightRAG", security_posture=local_auth))
        r_nolat = evaluate_lightrag_falsifier(m200, b_nolat, c_good, repo_root=self.root, env={})
        self.assertEqual(r_nolat["decision"], "REJECT_KEEP_SIMPLE_STACK")
        self.assertIn("latency", r_nolat["failed_gates"])

        # 5. 200 distinct doc_ids aliasing 1 sha256/parsed_md_path are rejected as duplicate content.
        m_alias = self.root / "r2_m_alias.json"
        alias_manifest = _corpus_manifest(200)
        for doc in alias_manifest["documents"]:  # type: ignore[index]
            doc["sha256"] = "0" * 64  # type: ignore[index]
            doc["parsed_md_path"] = "parsed/single.md"  # type: ignore[index]
        _write_json(m_alias, alias_manifest)
        r_alias = evaluate_lightrag_falsifier(m_alias, b200, c_good, repo_root=self.root, env={})
        self.assertEqual(r_alias["decision"], "BLOCKED_INVALID_MANIFEST")
        self.assertFalse(r_alias["ok"])

        # 6. Library default security check runs even when repo_root=None and env=None (isolated os.environ).
        import os
        from unittest import mock

        lr_dir = self.root / "r2_lr_cwd"
        lr_dir.mkdir()
        (lr_dir / ".env").write_text("LIGHTRAG_WORKSPACE=demo\nHOST=0.0.0.0\n", encoding="utf-8")
        with mock.patch.dict(os.environ, {}, clear=True):
            r_libsec = evaluate_lightrag_falsifier(m200, b200, c_good, cwd=lr_dir)
        self.assertEqual(r_libsec["decision"], "BLOCKED_SECURITY_NONCOMPLIANT")

        # 7. Invalid UTF-8 manifest returns BLOCKED_INVALID_MANIFEST instead of crashing.
        bad_utf8 = self.root / "bad_utf8.json"
        bad_utf8.write_bytes(b"\xff\xfe\x00\x01")
        r_utf8 = evaluate_lightrag_falsifier(bad_utf8, b200, c_good, repo_root=self.root, env={})
        self.assertEqual(r_utf8["decision"], "BLOCKED_INVALID_MANIFEST")
        self.assertFalse(r_utf8["ok"])

        # 8. eval-rag --output respects --force (refuses overwrite without --force, succeeds with --force).
        out_rpt = self.root / "report.json"
        out_rpt.write_text("existing\n", encoding="utf-8")
        p_noforce = _run_cli(
            "eval-rag",
            "--manifest", str(m200),
            "--baseline", str(b200),
            "--candidate", str(c_good),
            "--repo-root", str(self.root),
            "--json",
            "--output", str(out_rpt),
        )
        self.assertEqual(p_noforce.returncode, 2)
        p_force = _run_cli(
            "eval-rag",
            "--manifest", str(m200),
            "--baseline", str(b200),
            "--candidate", str(c_good),
            "--repo-root", str(self.root),
            "--json",
            "--output", str(out_rpt),
            "--force",
        )
        self.assertEqual(p_force.returncode, 0, p_force.stdout + p_force.stderr)
        self.assertEqual(json.loads(out_rpt.read_text(encoding="utf-8"))["decision"], "APPROVE_LIGHTRAG_ADAPTER")

    def test_grok_round3_audit_regressions(self) -> None:
        local_auth = {"host": "127.0.0.1", "auth_enabled": True}

        # 1. Queue identifier flag injection (`--scihub`) is blocked both at build time and execute time.
        bad_q = build_scansci_queue(self.root, identifiers=["--scihub"], force=True)
        self.assertFalse(bad_q["ok"])
        tampered_q_path = self.root / ".amc" / "research" / "download-queue.json"
        _write_json(
            tampered_q_path,
            {
                "schema": "polaris.download_queue/v1",
                "download_strategy": "legal_only",
                "scihub_enabled": False,
                "requires_human_confirmation": True,
                "items": [{"id": "dl-1", "identifier": "--scihub", "channel": "oa", "approved": True, "status": "queued"}],
            },
        )
        bad_exec = execute_scansci_queue(self.root, execute=False, env={}, which_fn=lambda _: "/usr/bin/scansci-pdf")
        self.assertFalse(bad_exec["ok"])
        self.assertIn("flag injection", bad_exec["error"].lower())

        # 2. Path aliases (`parsed/./single.md`, `parsed/a/../single.md`, `parsed//single.md`) cannot inflate paper_count.
        m_path_alias = self.root / "r3_path_alias.json"
        b200 = self.root / "r3_b200.json"
        c200 = self.root / "r3_c200.json"
        alias_docs = []
        variants = [
            "parsed/single.md",
            "./parsed/single.md",
            "parsed/./single.md",
            "parsed/sub/../single.md",
            "parsed//single.md",
        ]
        for idx in range(200):
            alias_docs.append(
                {
                    "doc_id": f"alias-{idx:03d}",
                    "parsed_md_path": variants[idx % len(variants)] if idx < 5 else f"parsed/sub{idx}/../single.md",
                    "shared_parser": "mineru",
                }
            )
        alias_manifest = _corpus_manifest(2)
        alias_manifest["documents"] = alias_docs
        alias_manifest["queries"][0]["relevant_doc_ids"] = ["alias-000"]  # type: ignore[index]
        alias_manifest["queries"][1]["relevant_doc_ids"] = ["alias-000"]  # type: ignore[index]
        alias_manifest["queries"][1]["expected_contradiction_doc_ids"] = ["alias-000"]  # type: ignore[index]
        _write_json(m_path_alias, alias_manifest)
        _write_json(b200, _run_payload(system="paper-qa+graphify", retrieved=[]))
        _write_json(c200, _run_payload(system="LightRAG", security_posture=local_auth))
        r_alias = evaluate_lightrag_falsifier(m_path_alias, b200, c200, repo_root=self.root, env={})
        self.assertEqual(r_alias["decision"], "BLOCKED_INVALID_MANIFEST")
        self.assertEqual(r_alias["manifest_validation"]["paper_count"], 1)

        # 3. Cited entries omitting `provenance` fail the provenance leak gate (and bool total_tokens rejected).
        m200 = self.root / "r3_m200.json"
        _write_json(m200, _corpus_manifest(200))
        c_omitted_prov = self.root / "r3_c_omitted_prov.json"
        cand_no_prov = _run_payload(system="LightRAG", security_posture=local_auth)
        for q in cand_no_prov["queries"]:  # type: ignore[index]
            q["cited_entries"] = [{"doc_id": "paper-001", "locator": "paper-001:p1:b1", "cited": True}]  # type: ignore[index]
            q["total_tokens"] = True  # type: ignore[index]
        cand_no_prov["index_tokens"] = 0
        _write_json(c_omitted_prov, cand_no_prov)
        r_no_prov = evaluate_lightrag_falsifier(m200, b200, c_omitted_prov, repo_root=self.root, env={})
        self.assertEqual(r_no_prov["decision"], "REJECT_KEEP_SIMPLE_STACK")
        self.assertIn("provenance", r_no_prov["failed_gates"])
        self.assertIn("cost", r_no_prov["failed_gates"])

        # 4. Baseline provenance leak rate > 0 fails provenance gate.
        b_leak = self.root / "r3_b_leak.json"
        _write_json(b_leak, _run_payload(system="paper-qa+graphify", retrieved=[], cited_provenance="INFERRED"))
        r_bleak = evaluate_lightrag_falsifier(m200, b_leak, c200, repo_root=self.root, env={})
        self.assertEqual(r_bleak["decision"], "REJECT_KEEP_SIMPLE_STACK")
        self.assertIn("provenance", r_bleak["failed_gates"])


if __name__ == "__main__":
    unittest.main()
