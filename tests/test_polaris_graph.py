"""Zero-dependency regression tests for `polaris graph` interactive provenance constellation."""

from __future__ import annotations

import http.client
import io
import json
import re
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "skills" / "polaris-compose" / "scripts"
DEMO_ROOT = REPO_ROOT / "examples" / "fused-ring-organic-semiconductors"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from amc_mdspec.graph import (  # noqa: E402
    GRAPH_SCHEMA,
    build_graph_ir,
    create_live_server,
    validate_graph_ir,
)
from amc_mdspec.graph_ui import LIVE_CSP, STATIC_CSP, render_graph_html, serialize_json_island  # noqa: E402
from polaris_cli.cli import main as polaris_cli_main  # noqa: E402


def _create_synthetic_workspace(root: Path, *, citation_eligible_bug: bool = False, retracted: bool = False) -> None:
    (root / ".amc" / "research").mkdir(parents=True, exist_ok=True)
    (root / "docs").mkdir(parents=True, exist_ok=True)
    (root / "src").mkdir(parents=True, exist_ok=True)

    (root / "src" / "surface_code.py").write_text(
        "THRESHOLD_RATE = 0.01\ndef logical_error_rate(p: float, d: int) -> float:\n    return (p / THRESHOLD_RATE) ** ((d + 1) / 2)\n",
        encoding="utf-8",
    )
    (root / ".amc" / "research" / "evidence.json").write_text(
        json.dumps(
            {
                "schema": "polaris.evidence/v1",
                "topic": "Quantum Error Correction Thresholds",
                "entries": [
                    {
                        "id": "ev-1",
                        "claim": "Surface codes achieve high circuit-level fault-tolerance thresholds.",
                        "provenance": "EXTRACTED",
                        "locator": "doi:10.1103/PhysRevA.86.032324#sec:threshold",
                        "support": "source_backed",
                        "source": "Fowler et al. (2012) Phys. Rev. A",
                        "citation_eligible": citation_eligible_bug,
                    },
                    {
                        "id": "ev-2",
                        "claim": "Biased-noise decoders may lower overhead under dephasing dominance.",
                        "provenance": "INFERRED",
                        "locator": "synthesis:ev-1",
                        "support": "advisory",
                        "source": "Cross-paper synthesis",
                        "citation_eligible": False,
                    },
                    {
                        "id": "ev-3",
                        "claim": "Sub-threshold scaling in correlated burst errors remains contested.",
                        "provenance": "AMBIGUOUS",
                        "locator": "doi:10.1103/PhysRevA.86.032324#sec:bursts",
                        "support": "advisory",
                        "source": "Correlated-noise debate",
                        "citation_eligible": False,
                    },
                    {
                        "id": "ev-4",
                        "claim": "Cryogenic control dissipation scaling beyond 10k qubits is unresolved.",
                        "provenance": "UNKNOWN",
                        "locator": "",
                        "support": "advisory",
                        "source": "Open gap",
                        "citation_eligible": False,
                    },
                ],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    (root / ".amc" / "research" / "questions.json").write_text(
        json.dumps(
            {
                "schema": "polaris.questions/v1",
                "topic": "Quantum Error Correction Thresholds",
                "cards": [
                    {
                        "id": "Q1",
                        "status": "graduated",
                        "working_title": "Surface Code Logical Suppression under Biased Noise",
                        "research_question": "Does bias-tailored decoding improve logical error suppression at fixed distance?",
                        "competing_hypotheses": ["H1: Standard XZZX scaling", "H2: Correlated burst floor"],
                        "discriminating_test": "Compare Monte Carlo logical rates across distances d=3,5,7.",
                        "falsifier": "If bias ratio >10 yields no threshold gain.",
                        "provenance_seeds": ["ev-1", "ev-2"],
                    }
                ],
                "killed_candidates": [{"id": "Q0-killed", "reason": "Too vague to falsify."}],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    (root / ".amc" / "citations.json").write_text(
        json.dumps(
            {
                "schema": "amc.citations/v1",
                "records": [
                    {
                        "id": "doi:10.1103/physreva.86.032324",
                        "doi": "10.1103/physreva.86.032324",
                        "arxiv": None,
                        "url": "https://doi.org/10.1103/PhysRevA.86.032324",
                        "title": "Surface codes: Towards practical large-scale quantum computation",
                        "first_author": "Fowler",
                        "authors": ["Fowler, A. G."],
                        "year": 2012,
                        "venue": "Phys. Rev. A",
                        "retracted": retracted,
                        "source": "crossref",
                        "verified_at": "2026-12-20T00:00:00Z",
                    }
                ],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    (root / ".amc" / "derivations.json").write_text(
        json.dumps(
            {
                "schema": "amc.derivations/v1",
                "records": [
                    {
                        "file": "docs/theory.md",
                        "file_sha256": "abc123",
                        "sidecar_path": "scripts/check_qec.py",
                        "status": "falsify-pass",
                        "verified_at": "2026-12-20T00:00:00Z",
                        "checks": [
                            {
                                "step_id": "S1",
                                "obligation": "exponential_suppression",
                                "status": "falsify-pass",
                                "detail": "ratio=0.1000, err=1e-12",
                            }
                        ],
                    }
                ],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    (root / "docs" / "theory.md").write_text(
        "# Surface Code Theory\n\n$$\n{\\color{#e53935}\\boxed{\\color{black} p_L = (p / p_{\\mathrm{th}})^{(d+1)/2}}} \\tag{1}\n$$\n\n"
        "```amc-spec\n{\"schema\": \"amc.spec/v1\", \"tier\": \"theory\", \"authority\": \"theory\"}\n```\n",
        encoding="utf-8",
    )
    (root / "docs" / "spec.md").write_text(
        "# QEC Spec\n\n```amc-spec\n"
        + json.dumps(
            {
                "schema": "amc.spec/v1",
                "tier": "spec",
                "authority": "executable",
                "modules": [{"path": "src/surface_code.py", "callables": ["logical_error_rate"]}],
                "symbols": [{"name": "p_th", "value": "0.01", "unit": "1", "code": "THRESHOLD_RATE"}],
            },
            indent=2,
        )
        + "\n```\n",
        encoding="utf-8",
    )
    (root / "docs" / "review.md").write_text(
        "# QEC Review\n\nSee [theory.md](./theory.md) and [spec.md](./spec.md) ([Fowler, 2012](#ref-1)).\n\n"
        "## Claim Audit\n\n| Ref | Scope | Verdict |\n| --- | --- | --- |\n| [1] | Threshold | Supported |\n\n"
        "## References\n\n"
        "<a id=\"ref-1\"></a>[1] [Fowler, A. G. Surface codes. *Phys. Rev. A* (2012), doi:10.1103/PhysRevA.86.032324](https://doi.org/10.1103/PhysRevA.86.032324)\n\n"
        "```amc-spec\n{\"schema\": \"amc.spec/v1\", \"tier\": \"manuscript\", \"authority\": \"manuscript\"}\n```\n",
        encoding="utf-8",
    )


class PolarisGraphTests(unittest.TestCase):
    def test_public_demo_ir_schema_and_invariants(self) -> None:
        self.assertTrue(DEMO_ROOT.is_dir(), "Public STEM demo directory must exist")
        ir = build_graph_ir(DEMO_ROOT)
        self.assertEqual(ir["schema"], GRAPH_SCHEMA)
        ok, violations = validate_graph_ir(ir)
        self.assertTrue(ok, f"Unexpected violations: {violations}")

        nodes_by_id = {n["id"]: n for n in ir["nodes"]}
        self.assertIn("gate:citations", nodes_by_id)
        self.assertIn("gate:otdv", nodes_by_id)
        self.assertIn("gate:claims", nodes_by_id)
        self.assertIn("q:Q1", nodes_by_id)
        self.assertIn("killed:Q0-killed", nodes_by_id)
        self.assertIn("doc:docs/review.md", nodes_by_id)
        self.assertIn("doc:docs/theory.md", nodes_by_id)
        self.assertIn("doc:docs/spec.md", nodes_by_id)
        self.assertIn("eq:docs/theory.md:2", nodes_by_id)
        self.assertIn("code:src/marcus_kernel.py", nodes_by_id)

        cit_nodes = [n for n in ir["nodes"] if n["kind"] == "citation"]
        self.assertEqual(len(cit_nodes), 9)
        ev_nodes = [n for n in ir["nodes"] if n["kind"] == "evidence"]
        self.assertEqual(len(ev_nodes), 9)
        self.assertTrue(all(n["lane"] == "sandbox" and not n["citation_eligible"] for n in ev_nodes))

        blocked = [e for e in ir["edges"] if e["status"] == "blocked"]
        self.assertGreaterEqual(len(blocked), 3)
        self.assertTrue(all(e["crosses_firewall"] and e["blocked_reason"] for e in blocked))

        # OTDV node must carry all 6 verification checks
        otdv_sections = nodes_by_id["gate:otdv"]["inspector"]["sections"]
        status_secs = [s for s in otdv_sections if s["type"] == "status_list"]
        self.assertTrue(status_secs)
        self.assertEqual(len(status_secs[0]["items"]), 6)

        # Default 3-lane layout must have zero bounding-box label collisions
        nodes = ir["nodes"]
        for i, a in enumerate(nodes):
            aw = max(len(a["label"]) * 6.5, len(a.get("subtitle", "")) * 5.6, 54)
            for b in nodes[i + 1 :]:
                bw = max(len(b["label"]) * 6.5, len(b.get("subtitle", "")) * 5.6, 54)
                overlap = abs(a["x"] - b["x"]) < (aw + bw) / 2 and abs(a["y"] - b["y"]) < 42
                self.assertFalse(overlap, f"Label overlap between {a['id']} ({a['label']}) and {b['id']} ({b['label']})")

    def test_deterministic_ids_hashes_and_html(self) -> None:
        ir1 = build_graph_ir(DEMO_ROOT)
        ir2 = build_graph_ir(DEMO_ROOT)
        self.assertEqual(json.dumps(ir1, sort_keys=True), json.dumps(ir2, sort_keys=True))
        html1 = render_graph_html(ir1, live_mode=False)
        html2 = render_graph_html(ir2, live_mode=False)
        self.assertEqual(html1, html2)

    def test_non_osc_domain_neutral_workspace_and_source_neutrality(self) -> None:
        # Ensure generator sources contain zero OSC-specific strings
        for rel in ("graph.py", "graph_ui.py"):
            src = (SCRIPTS_DIR / "amc_mdspec" / rel).read_text(encoding="utf-8").lower()
            for token in ("btbt", "pentacene", "marcus_kernel", "coropceanu", "fused-ring", "takimiya"):
                self.assertNotIn(token, src, f"Domain-specific token {token!r} leaked into {rel}")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _create_synthetic_workspace(root)
            ir = build_graph_ir(root)
            ok, violations = validate_graph_ir(ir)
            self.assertTrue(ok, f"Unexpected violations: {violations}")
            ids = {n["id"] for n in ir["nodes"]}
            self.assertIn("code:src/surface_code.py", ids)
            self.assertIn("eq:docs/theory.md:1", ids)
            self.assertIn("cit:doi:10.1103/physreva.86.032324", ids)
            blocked = [e for e in ir["edges"] if e["status"] == "blocked"]
            self.assertEqual(len(blocked), 3)

    def test_sandbox_citation_eligible_violation_fails_check(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _create_synthetic_workspace(root, citation_eligible_bug=True)
            ir = build_graph_ir(root)
            ok, violations = validate_graph_ir(ir)
            self.assertFalse(ok)
            self.assertTrue(any("SANDBOX_CITATION_ELIGIBLE" in v for v in violations))

            out = io.StringIO()
            err = io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code = polaris_cli_main(["graph", str(root), "--check"])
            self.assertEqual(code, 1)
            self.assertIn("SANDBOX_CITATION_ELIGIBLE", err.getvalue())

    def test_retracted_citation_never_healthy_support(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _create_synthetic_workspace(root, retracted=True)
            ir = build_graph_ir(root)
            ok, violations = validate_graph_ir(ir)
            self.assertTrue(ok, f"Unexpected violations: {violations}")
            cit = next(n for n in ir["nodes"] if n["kind"] == "citation")
            self.assertTrue(cit["retracted"])
            self.assertFalse(cit["citation_eligible"])
            self.assertEqual(cit["epistemic"], "RETRACTED_CITATION")
            out_edges = [e for e in ir["edges"] if e["src"] == cit["id"]]
            self.assertTrue(out_edges)
            self.assertTrue(all(e["status"] == "retracted" for e in out_edges))

            # Tampering an outgoing retracted edge to active must fail validation
            out_edges[0]["status"] = "active"
            ok_bad, v_bad = validate_graph_ir(ir)
            self.assertFalse(ok_bad)
            self.assertTrue(any("ACTIVE_RETRACTED_EDGE" in v for v in v_bad))

    def test_unblocked_firewall_bypass_and_missing_fields_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _create_synthetic_workspace(root)
            ir = build_graph_ir(root)
            ir["edges"].append(
                {
                    "id": "edge:forged",
                    "src": "ev:ev-2",
                    "dst": "doc:docs/review.md",
                    "kind": "cites",
                    "status": "active",
                    "crosses_firewall": True,
                }
            )
            ok, violations = validate_graph_ir(ir)
            self.assertFalse(ok)
            self.assertTrue(any("UNBLOCKED_FIREWALL_BYPASS" in v for v in violations))

            # Removing citation_eligible from a node must also fail validation (V16)
            ir2 = build_graph_ir(root)
            del ir2["nodes"][0]["citation_eligible"]
            ok2, v2 = validate_graph_ir(ir2)
            self.assertFalse(ok2)
            self.assertTrue(any("MISSING_CITATION_ELIGIBLE" in v for v in v2))

            # Forged active sandbox -> firewall edge (ev:ev-2 INFERRED -> gate:citations) must fail --check
            ir3 = build_graph_ir(root)
            ir3["edges"].append(
                {
                    "id": "edge:forged-fw",
                    "src": "ev:ev-2",
                    "dst": "gate:citations",
                    "kind": "corroborates",
                    "status": "active",
                    "crosses_firewall": True,
                }
            )
            ok3, v3 = validate_graph_ir(ir3)
            self.assertFalse(ok3)
            self.assertTrue(any("UNBLOCKED_FIREWALL_BYPASS" in v for v in v3))

    def test_xss_script_breakout_unsafe_url_and_no_remote_assets(self) -> None:
        payload_xss = '</script><img src=x onerror="alert(1)">'
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _create_synthetic_workspace(root)
            ev_path = root / ".amc" / "research" / "evidence.json"
            ev_obj = json.loads(ev_path.read_text(encoding="utf-8"))
            ev_obj["entries"][0]["claim"] = f"Claim with XSS {payload_xss}"
            ev_path.write_text(json.dumps(ev_obj), encoding="utf-8")

            cit_path = root / ".amc" / "citations.json"
            cit_obj = json.loads(cit_path.read_text(encoding="utf-8"))
            cit_obj["records"][0]["url"] = "javascript:alert(1)"
            cit_path.write_text(json.dumps(cit_obj), encoding="utf-8")

            ir = build_graph_ir(root)
            cit = next(n for n in ir["nodes"] if n["kind"] == "citation")
            link_sections = [s for s in cit["inspector"]["sections"] if s["type"] == "links"]
            self.assertEqual(link_sections, [], "Unsafe javascript: URL must not be emitted in clickable links")

            island = serialize_json_island(ir)
            self.assertNotIn("</script>", island.lower())
            self.assertIn("\\u003c/script\\u003e", island)

            html_doc = render_graph_html(ir, live_mode=False)
            self.assertNotIn("<img src=x", html_doc)
            self.assertIn(STATIC_CSP.replace("'", "&#x27;"), html_doc)
            self.assertIn('data-live-mode="static"', html_doc)
            # Zero remote script/link/stylesheet references (single-file offline guarantee)
            self.assertFalse(re.search(r'<script[^>]+src=', html_doc, re.IGNORECASE))
            self.assertFalse(re.search(r'<link[^>]+href=["\']https?://', html_doc, re.IGNORECASE))

            live_html = render_graph_html(ir, live_mode=True, poll_ms=400)
            self.assertIn(LIVE_CSP.replace("'", "&#x27;"), live_html)
            self.assertIn('data-live-mode="live"', live_html)
            self.assertIn('data-poll-ms="400"', live_html)

    def test_extensible_node_kind_passes_validation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _create_synthetic_workspace(root)
            ir = build_graph_ir(root)
            ir["nodes"].append(
                {
                    "id": "proof:lean-thm-1",
                    "kind": "formal_proof",
                    "lane": "governed",
                    "community": "OTDV",
                    "epistemic": "DERIVATION_PASS",
                    "citation_eligible": True,
                    "retracted": False,
                    "status": "verified",
                    "label": "Lean4 Theorem 1",
                    "subtitle": "proofs/thm1.lean",
                    "shape": "hex",
                    "x": 740.0,
                    "y": 420.0,
                    "search_text": "lean4 theorem",
                    "inspector": {
                        "required": {
                            "lane": "governed",
                            "epistemic": "DERIVATION_PASS",
                            "citation_eligible": True,
                            "status": "verified",
                            "retracted": False,
                        },
                        "meta_badges": [{"label": "LEAN4", "tone": "pass"}],
                        "sections": [{"type": "kv", "title": "Proof Kernel", "items": [{"k": "Axioms", "v": "standard"}]}],
                    },
                }
            )
            ok, violations = validate_graph_ir(ir)
            self.assertTrue(ok, f"Unexpected violations: {violations}")
            html_doc = render_graph_html(ir, live_mode=False)
            self.assertIn("Lean4 Theorem 1", html_doc)

    def test_loopback_server_security_etag_and_torn_json_recovery(self) -> None:
        with self.assertRaises(ValueError):
            create_live_server(DEMO_ROOT, host="0.0.0.0", port=0)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _create_synthetic_workspace(root)
            server = create_live_server(root, host="127.0.0.1", port=0, poll_ms=250, debounce_ms=20)
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
            thread.start()
            try:
                # V2: evil Host header rejected with 403
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                conn.request("GET", "/api/graph.json", headers={"Host": "evil.example"})
                resp = conn.getresponse()
                resp.read()
                self.assertEqual(resp.status, 403)
                conn.close()

                # V4: filesystem traversal returns 404
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                conn.request("GET", "/../.amc/research/evidence.json")
                resp = conn.getresponse()
                resp.read()
                self.assertEqual(resp.status, 404)
                conn.close()

                # V3 & V11: GET / returns live CSP and zero CORS
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                conn.request("GET", "/")
                resp = conn.getresponse()
                body = resp.read().decode("utf-8")
                self.assertEqual(resp.status, 200)
                self.assertIsNone(resp.getheader("Access-Control-Allow-Origin"))
                self.assertIn("connect-src 'self'", resp.getheader("Content-Security-Policy") or "")
                self.assertIn("no-cache", resp.getheader("Cache-Control") or "")
                self.assertIn('data-live-mode="live"', body)
                conn.close()

                # V7: GET /api/graph.json -> 200 + ETag -> repeat with If-None-Match -> 304
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                conn.request("GET", "/api/graph.json")
                resp = conn.getresponse()
                data1 = json.loads(resp.read().decode("utf-8"))
                etag1 = resp.getheader("ETag")
                self.assertEqual(resp.status, 200)
                self.assertTrue(etag1)
                self.assertFalse(data1["live"]["stale"])
                self.assertIsNone(resp.getheader("Access-Control-Allow-Origin"))
                conn.close()

                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                conn.request("GET", "/api/graph.json", headers={"If-None-Match": str(etag1)})
                resp = conn.getresponse()
                resp.read()
                self.assertEqual(resp.status, 304)
                conn.close()

                # V5: Torn JSON must keep last known-good IR and report stale=True
                cit_path = root / ".amc" / "citations.json"
                original_cit = json.loads(cit_path.read_text(encoding="utf-8"))
                cit_path.write_text('{"schema": "amc.citations/v1", "records": [', encoding="utf-8")
                time.sleep(0.05)

                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                conn.request("GET", "/api/graph.json")
                resp = conn.getresponse()
                data_stale = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(resp.status, 200)
                self.assertTrue(data_stale["live"]["stale"])
                self.assertEqual(len(data_stale["nodes"]), len(data1["nodes"]))
                conn.close()

                # V5b: Restoring IDENTICAL original bytes after torn JSON must clear stale and yield 304 on matching ETag
                raw_orig_bytes = json.dumps(original_cit, indent=2)
                cit_path.write_text(raw_orig_bytes, encoding="utf-8")
                time.sleep(0.04)
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                conn.request("GET", "/api/graph.json", headers={"If-None-Match": str(etag1)})
                resp = conn.getresponse()
                resp.read()
                self.assertEqual(resp.status, 304)
                conn.close()

                # V6: Valid atomic update (including same-length replacement) clears stale, changes ETag, updates verified_at
                original_cit["records"][0]["verified_at"] = "2026-12-30T01:23:45Z"
                tmp_file = root / ".amc" / "citations.json.tmp"
                tmp_file.write_text(json.dumps(original_cit, indent=2), encoding="utf-8")
                tmp_file.replace(cit_path)
                time.sleep(0.05)

                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                conn.request("GET", "/api/graph.json", headers={"If-None-Match": str(etag1)})
                resp = conn.getresponse()
                data2 = json.loads(resp.read().decode("utf-8"))
                etag2 = resp.getheader("ETag")
                self.assertEqual(resp.status, 200)
                self.assertNotEqual(etag1, etag2)
                self.assertFalse(data2["live"]["stale"])
                cit_node = next(n for n in data2["nodes"] if n["kind"] == "citation")
                kv_vals = [it["v"] for s in cit_node["inspector"]["sections"] if s["type"] == "kv" for it in s["items"]]
                self.assertIn("2026-12-30T01:23:45Z", kv_vals)
                conn.close()
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=3)
            self.assertFalse(thread.is_alive())

    def test_live_server_localhost_bind_and_start_while_torn_recovery(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _create_synthetic_workspace(root)
            cit_path = root / ".amc" / "citations.json"
            valid_cit_text = cit_path.read_text(encoding="utf-8")
            # Start server while citations.json is mid-write (truncated JSON)
            cit_path.write_text('{"schema": "amc.citations/v1", "records": [', encoding="utf-8")

            server = create_live_server(root, host="localhost", port=0, poll_ms=250, debounce_ms=10)
            host_bound, port = server.server_address[:2]
            self.assertEqual(host_bound, "127.0.0.1")
            thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
            thread.start()
            try:
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                conn.request("GET", "/api/graph.json", headers={"Host": f"localhost:{port}"})
                resp = conn.getresponse()
                d_start = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(resp.status, 200)
                self.assertTrue(d_start["live"]["stale"])
                conn.close()

                # Fix citations.json -> server auto-recovers without restart
                cit_path.write_text(valid_cit_text, encoding="utf-8")
                time.sleep(0.04)
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                conn.request("GET", "/api/graph.json", headers={"Host": f"localhost:{port}"})
                resp = conn.getresponse()
                d_fixed = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(resp.status, 200)
                self.assertFalse(d_fixed["live"]["stale"])
                self.assertTrue(any(n["kind"] == "citation" for n in d_fixed["nodes"]))
                conn.close()
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=3)
            self.assertFalse(thread.is_alive())

    def test_cli_graph_subcommand_and_empty_check(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            empty_dir = Path(tmp) / "empty"
            empty_dir.mkdir()
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code = polaris_cli_main(["graph", str(empty_dir), "--check"])
            self.assertEqual(code, 1)
            self.assertIn("EMPTY_WORKSPACE", err.getvalue())

            # Non-loopback serve must fail with exit code 2
            out2, err2 = io.StringIO(), io.StringIO()
            with redirect_stdout(out2), redirect_stderr(err2):
                code2 = polaris_cli_main(["graph", str(DEMO_ROOT), "--serve", "--host", "0.0.0.0"])
            self.assertEqual(code2, 2)
            self.assertIn("loopback", err2.getvalue().lower())

            # Valid --out + --json-out + --check
            out_html = Path(tmp) / "constellation.html"
            out_json = Path(tmp) / "constellation.json"
            out3, err3 = io.StringIO(), io.StringIO()
            with redirect_stdout(out3), redirect_stderr(err3):
                code3 = polaris_cli_main(
                    ["graph", str(DEMO_ROOT), "--out", str(out_html), "--json-out", str(out_json), "--check"]
                )
            self.assertEqual(code3, 0, err3.getvalue())
            self.assertTrue(out_html.is_file())
            self.assertTrue(out_json.is_file())
            self.assertIn("invariants_ok: True", out3.getvalue())


if __name__ == "__main__":
    unittest.main()
