"""POLARIS v3.0 architectural, plugin, installer, wheel, research-profile, and standalone tests."""

from __future__ import annotations

import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
COMPOSE_ROOT = REPO_ROOT / "skills" / "polaris-compose"
IDEATE_ROOT = REPO_ROOT / "skills" / "polaris-ideate"
AUDIT_ROOT = REPO_ROOT / "skills" / "polaris-audit"
SCRIPTS_DIR = COMPOSE_ROOT / "scripts"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from polaris_cli.cli import main as polaris_cli_main  # noqa: E402
from polaris_cli.installer import install_polaris  # noqa: E402
from amc_mdspec.research_profile import (  # noqa: E402
    EVIDENCE_SCHEMA,
    QUESTIONS_SCHEMA,
    probe_research_environment,
    scaffold_research_workspace,
    validate_research_artifacts,
)

_ALLOWED_PLUGIN_KEYS = frozenset(
    {
        "name",
        "displayName",
        "description",
        "version",
        "logo",
        "author",
        "homepage",
        "repository",
        "suggestedPrompts",
        "disabled",
    }
)


class PolarisPluginStructureTests(unittest.TestCase):
    def test_plugin_manifest_uses_only_whitelisted_fields(self) -> None:
        manifest_path = REPO_ROOT / "plugin.json"
        self.assertTrue(manifest_path.is_file())
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        unknown = set(data.keys()) - _ALLOWED_PLUGIN_KEYS
        self.assertEqual(unknown, set(), f"Unknown top-level plugin.json keys: {unknown}")
        self.assertEqual(data["name"], "polaris")
        self.assertTrue((REPO_ROOT / data["logo"]).is_file())
        prompts = data.get("suggestedPrompts", [])
        self.assertGreaterEqual(len(prompts), 1)
        self.assertLessEqual(len(prompts), 3)

    def test_skills_agents_and_scoped_rules_hygiene(self) -> None:
        for skill_name in ("polaris", "polaris-ideate", "polaris-compose", "polaris-audit"):
            skill_md = REPO_ROOT / "skills" / skill_name / "SKILL.md"
            self.assertTrue(skill_md.is_file(), f"Missing {skill_md}")
            text = skill_md.read_text(encoding="utf-8")
            self.assertTrue(text.startswith("---\n"))
            self.assertIn(f"name: {skill_name}\n", text)

        for ref_name in (
            "manuscript-rigor-and-claims.md",
            "code-quality-and-performance.md",
            "report-and-remediation-guide.md",
        ):
            self.assertTrue((AUDIT_ROOT / "references" / ref_name).is_file(), f"Missing {ref_name}")

        # Must NOT ship always-on AGENTS.md rule; scoped rule must use model_decision.
        self.assertFalse((REPO_ROOT / "rules" / "AGENTS.md").exists())
        rule_md = REPO_ROOT / "rules" / "epistemic-gates.md"
        self.assertTrue(rule_md.is_file())
        rule_text = rule_md.read_text(encoding="utf-8")
        self.assertIn("trigger: model_decision", rule_text)
        self.assertNotIn("trigger: always_on", rule_text)

        for agent_name in ("polaris-diverge", "polaris-audit"):
            agent_md = REPO_ROOT / "agents" / f"{agent_name}.md"
            self.assertTrue(agent_md.is_file())
            atext = agent_md.read_text(encoding="utf-8")
            self.assertIn(f"name: {agent_name}\n", atext)
            self.assertIn("subagent: true", atext)
            self.assertIn("mainAgent: false", atext)


class PolarisResearchProfileTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_doctor_core_and_research_profile_green_without_adapters(self) -> None:
        proc_core = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "polaris.py"), "doctor", "--repo-root", str(self.root), "--strict", "--json"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc_core.returncode, 0, proc_core.stdout + proc_core.stderr)
        core_data = json.loads(proc_core.stdout)
        self.assertTrue(core_data["ok"])
        self.assertEqual(core_data["profile"], "core")
        self.assertNotIn("research_profile", core_data)

        proc_res = subprocess.run(
            [
                sys.executable,
                str(SCRIPTS_DIR / "polaris.py"),
                "doctor",
                "--profile",
                "research",
                "--repo-root",
                str(self.root),
                "--strict",
                "--json",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc_res.returncode, 0, proc_res.stdout + proc_res.stderr)
        res_data = json.loads(proc_res.stdout)
        self.assertTrue(res_data["ok"])
        self.assertEqual(res_data["profile"], "research")
        rp = res_data["research_profile"]
        self.assertTrue(rp["offline_core_intact"])
        self.assertIn("legal_only", rp["download_policy_default"])
        self.assertIn("pubmed-database", rp["antigravity_scientific_literature"])
        self.assertIn("mineru", rp["optional_adapters"])
        self.assertIn("graphify", rp["optional_adapters"])
        self.assertIn("paper-qa", rp["optional_adapters"])

    def test_lightrag_security_edge_cases_and_doctor_strict_gate(self) -> None:
        # 1. Explicit unquoted 0.0.0.0 without API key -> warn
        (self.root / ".env").write_text("LIGHTRAG_WORKSPACE=demo\nHOST=0.0.0.0\n", encoding="utf-8")
        info = probe_research_environment(self.root, cwd=self.root, env={}, which_fn=lambda _: None)
        self.assertTrue(any("0.0.0.0" in w for w in info["security_warnings"]))

        # 2. Quoted HOST="0.0.0.0" with empty quoted API key -> warn
        (self.root / ".env").write_text(
            'LIGHTRAG_WORKSPACE=demo\nHOST="0.0.0.0" # wide bind\nLIGHTRAG_API_KEY=""\n',
            encoding="utf-8",
        )
        info_quoted = probe_research_environment(self.root, cwd=self.root, env={}, which_fn=lambda _: None)
        self.assertTrue(any("0.0.0.0" in w for w in info_quoted["security_warnings"]))

        # 3. Omitted HOST (upstream default is 0.0.0.0!) without API key -> warn
        (self.root / ".env").write_text("LLM_BINDING=openai\nEMBEDDING_BINDING=openai\n", encoding="utf-8")
        info_omitted = probe_research_environment(self.root, cwd=self.root, env={}, which_fn=lambda _: None)
        self.assertTrue(any("defaults to 0.0.0.0" in w for w in info_omitted["security_warnings"]))

        # 4. doctor --profile research --strict MUST fail on security_warnings
        proc_fail = subprocess.run(
            [
                sys.executable,
                str(SCRIPTS_DIR / "polaris.py"),
                "doctor",
                "--profile",
                "research",
                "--repo-root",
                str(self.root),
                "--strict",
                "--json",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc_fail.returncode, 1, proc_fail.stdout + proc_fail.stderr)
        self.assertFalse(json.loads(proc_fail.stdout)["ok"])

        # 5. Process env LIGHTRAG_HOST=0.0.0.0 without .env -> warn
        (self.root / ".env").unlink()
        info_env = probe_research_environment(
            self.root,
            cwd=self.root,
            env={"LIGHTRAG_WORKSPACE": "demo", "LIGHTRAG_HOST": "0.0.0.0"},
            which_fn=lambda _: None,
        )
        self.assertTrue(any("0.0.0.0" in w for w in info_env["security_warnings"]))

        # 6. Safe localhost bind with API key -> clean
        (self.root / ".env").write_text(
            "LIGHTRAG_WORKSPACE=demo\nHOST=127.0.0.1\nLIGHTRAG_API_KEY=secret\n",
            encoding="utf-8",
        )
        safe = probe_research_environment(self.root, cwd=self.root, env={}, which_fn=lambda _: None)
        self.assertEqual(safe["security_warnings"], [])

        # 7. Generic app `.env` with LLM_BINDING + PORT/LLM_MODEL (no LightRAG markers or binary) -> zero false positives.
        (self.root / ".env").write_text(
            "LLM_BINDING=openai\nPORT=8080\nLLM_MODEL=gpt-4o-mini\n",
            encoding="utf-8",
        )
        generic_app = probe_research_environment(self.root, cwd=self.root, env={}, which_fn=lambda _: None)
        self.assertEqual(generic_app["security_warnings"], [])

    def test_scansci_legal_only_compliance_probe_and_doctor_strict_gate(self) -> None:
        fresh_home = self.root / "home"
        fresh_home.mkdir()

        # Absent binary and no config -> default legal_only, zero compliance warnings.
        absent = probe_research_environment(
            self.root,
            home_dir=fresh_home,
            cwd=self.root,
            env={},
            which_fn=lambda _: None,
        )
        self.assertEqual(absent["download_policy"]["status"], "not_installed_default_legal_only")
        self.assertEqual(absent["compliance_warnings"], [])

        # Installed scansci-pdf binary with NO legal_only config -> non_compliant warning!
        fake_which = lambda name: "/usr/local/bin/scansci-pdf" if name == "scansci-pdf" else None
        unconfigured = probe_research_environment(
            self.root,
            home_dir=fresh_home,
            cwd=self.root,
            env={},
            which_fn=fake_which,
        )
        self.assertEqual(unconfigured["download_policy"]["status"], "non_compliant")
        self.assertTrue(any("legal_only" in w for w in unconfigured["compliance_warnings"]))

        # Explicit grey-source config -> non_compliant & fails doctor --profile research --strict.
        cfg_file = self.root / "scansci.yaml"
        cfg_file.write_text("download_strategy: fastest\nscihub_enabled: true\n", encoding="utf-8")
        grey = probe_research_environment(
            self.root,
            home_dir=fresh_home,
            cwd=self.root,
            env={},
            which_fn=fake_which,
        )
        self.assertEqual(grey["download_policy"]["status"], "non_compliant")
        self.assertGreaterEqual(len(grey["compliance_warnings"]), 2)

        proc_fail = subprocess.run(
            [
                sys.executable,
                str(SCRIPTS_DIR / "polaris.py"),
                "doctor",
                "--profile",
                "research",
                "--repo-root",
                str(self.root),
                "--strict",
                "--json",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc_fail.returncode, 1, proc_fail.stdout + proc_fail.stderr)
        fail_payload = json.loads(proc_fail.stdout)
        self.assertFalse(fail_payload["ok"])
        self.assertTrue(fail_payload["research_profile"]["compliance_warnings"])

        # Explicit legal_only + scihub_enabled: false -> verified_legal_only & green!
        cfg_file.write_text("download_strategy: legal_only\nscihub_enabled: false\n", encoding="utf-8")
        compliant = probe_research_environment(
            self.root,
            home_dir=fresh_home,
            cwd=self.root,
            env={},
            which_fn=fake_which,
        )
        self.assertEqual(compliant["download_policy"]["status"], "verified_legal_only")
        self.assertEqual(compliant["compliance_warnings"], [])

    def test_lone_llm_binding_without_lightrag_is_not_a_security_false_positive(self) -> None:
        (self.root / ".env").write_text("LLM_BINDING=openai\n", encoding="utf-8")
        info = probe_research_environment(self.root, cwd=self.root, env={}, which_fn=lambda _: None)
        self.assertEqual(info["security_warnings"], [])

        proc = subprocess.run(
            [
                sys.executable,
                str(SCRIPTS_DIR / "polaris.py"),
                "doctor",
                "--profile",
                "research",
                "--repo-root",
                str(self.root),
                "--strict",
                "--json",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertTrue(json.loads(proc.stdout)["ok"])

    def test_scansci_dotenv_keys_and_legal_only_false_override(self) -> None:
        fresh_home = self.root / "home"
        fresh_home.mkdir()
        fake_which = lambda name: "/usr/local/bin/scansci-pdf" if name == "scansci-pdf" else None
        cfg_file = self.root / "scansci.yaml"
        cfg_file.write_text("download_strategy: legal_only\nscihub_enabled: false\n", encoding="utf-8")

        (self.root / ".env").write_text(
            "SCANSCI_CONFIG=scansci.yaml\nSCANSCI_DOWNLOAD_STRATEGY=legal_only\nSCANSCI_SCIHUB_ENABLED=false\n",
            encoding="utf-8",
        )
        dotenv_ok = probe_research_environment(
            self.root,
            home_dir=fresh_home,
            cwd=self.root,
            env={},
            which_fn=fake_which,
        )
        self.assertEqual(dotenv_ok["download_policy"]["status"], "verified_legal_only")
        self.assertEqual(dotenv_ok["compliance_warnings"], [])
        checked = " ".join(dotenv_ok["download_policy"]["checked_sources"])
        self.assertIn("SCANSCI_DOWNLOAD_STRATEGY", checked)
        self.assertIn("SCANSCI_SCIHUB_ENABLED", checked)

        (self.root / ".env").write_text("SCANSCI_CONFIG=scansci.yaml\nSCANSCI_SCIHUB_ENABLED=true\n", encoding="utf-8")
        scihub_on = probe_research_environment(
            self.root,
            home_dir=fresh_home,
            cwd=self.root,
            env={},
            which_fn=fake_which,
        )
        self.assertEqual(scihub_on["download_policy"]["status"], "non_compliant")
        self.assertTrue(any("scihub_enabled=true" in w for w in scihub_on["compliance_warnings"]))

        (self.root / ".env").write_text(
            "SCANSCI_CONFIG=scansci.yaml\nSCANSCI_DOWNLOAD_STRATEGY=fastest\n",
            encoding="utf-8",
        )
        strategy_override = probe_research_environment(
            self.root,
            home_dir=fresh_home,
            cwd=self.root,
            env={},
            which_fn=fake_which,
        )
        self.assertEqual(strategy_override["download_policy"]["effective_strategy"], "fastest")
        self.assertEqual(strategy_override["download_policy"]["status"], "non_compliant")

        (self.root / ".env").write_text("SCANSCI_CONFIG=scansci.yaml\nSCANSCI_LEGAL_ONLY=false\n", encoding="utf-8")
        legal_false = probe_research_environment(
            self.root,
            home_dir=fresh_home,
            cwd=self.root,
            env={},
            which_fn=fake_which,
        )
        self.assertEqual(legal_false["download_policy"]["effective_strategy"], "non_legal_only")
        self.assertEqual(legal_false["download_policy"]["status"], "non_compliant")
        self.assertTrue(any("legal_only" in w for w in legal_false["compliance_warnings"]))

        proc_fail = subprocess.run(
            [
                sys.executable,
                str(SCRIPTS_DIR / "polaris.py"),
                "doctor",
                "--profile",
                "research",
                "--repo-root",
                str(self.root),
                "--strict",
                "--json",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc_fail.returncode, 1, proc_fail.stdout + proc_fail.stderr)
        self.assertFalse(json.loads(proc_fail.stdout)["ok"])

    def test_research_init_and_artifact_validation_gates(self) -> None:
        written = scaffold_research_workspace(self.root, topic="Constant-Potential Interfaces")
        self.assertEqual(len(written), 4)
        clean = validate_research_artifacts(self.root)
        self.assertTrue(clean["present"])
        self.assertTrue(clean["valid"], clean["errors"])

        # Graduated question card with non-list hypotheses string and whitespace-only falsifier must fail.
        q_path = self.root / ".amc" / "research" / "questions.json"
        q_bad = {
            "schema": QUESTIONS_SCHEMA,
            "cards": [
                {
                    "id": "Q1",
                    "status": "graduated",
                    "working_title": "Incomplete Card",
                    "research_question": "Does X work?",
                    "why_it_matters": "Matters",
                    "core_assumption_challenged": "Old view",
                    "competing_hypotheses": "H1 vs H2 as one string",
                    "discriminating_test": "Test A",
                    "falsifier": "   ",
                    "two_week_pilot": "Pilot",
                    "strongest_rejection_risk": "Risk",
                }
            ],
        }
        q_path.write_text(json.dumps(q_bad), encoding="utf-8")
        bad_q = validate_research_artifacts(self.root)
        self.assertFalse(bad_q["valid"])
        self.assertTrue(any("falsifier" in e for e in bad_q["errors"]))
        self.assertTrue(any("competing_hypotheses(list>=2)" in e for e in bad_q["errors"]))

        # doctor --profile research --strict must also fail on invalid on-disk artifacts!
        proc_bad = subprocess.run(
            [
                sys.executable,
                str(SCRIPTS_DIR / "polaris.py"),
                "doctor",
                "--profile",
                "research",
                "--repo-root",
                str(self.root),
                "--strict",
                "--json",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc_bad.returncode, 1, proc_bad.stdout + proc_bad.stderr)
        self.assertFalse(json.loads(proc_bad.stdout)["ok"])

        # Reset questions.json and test EXTRACTED evidence without locator.
        scaffold_research_workspace(self.root, topic="Reset", force=True)
        e_path = self.root / ".amc" / "research" / "evidence.json"
        e_bad = {
            "schema": EVIDENCE_SCHEMA,
            "entries": [
                {"id": "E1", "claim": "Test claim", "provenance": "EXTRACTED", "locator": ""},
            ],
        }
        e_path.write_text(json.dumps(e_bad), encoding="utf-8")
        bad_e = validate_research_artifacts(self.root)
        self.assertFalse(bad_e["valid"])
        self.assertTrue(any("locator" in e for e in bad_e["errors"]))

        # EXTRACTED with locator, INFERRED, and Graphify AMBIGUOUS without locator are all valid.
        e_good = {
            "schema": EVIDENCE_SCHEMA,
            "entries": [
                {"id": "E1", "claim": "Quoted passage", "provenance": "EXTRACTED", "locator": "doc:abc/page:4/block:2"},
                {"id": "E2", "claim": "Cross-community analogy", "provenance": "INFERRED", "locator": ""},
                {"id": "E3", "claim": "Low-confidence bridge", "provenance": "AMBIGUOUS", "locator": ""},
            ],
        }
        e_path.write_text(json.dumps(e_good), encoding="utf-8")
        good_e = validate_research_artifacts(self.root)
        self.assertTrue(good_e["valid"], good_e["errors"])


class PolarisInstallerAndStandaloneTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_installer_plugin_skills_and_project_modes(self) -> None:
        plugin_dst = self.root / "plugin_out" / "polaris"
        res_plugin = install_polaris(mode="plugin", target=plugin_dst, source=REPO_ROOT)
        self.assertTrue(res_plugin["ok"])
        self.assertTrue((plugin_dst / "plugin.json").is_file())
        self.assertTrue((plugin_dst / "skills" / "polaris-compose" / "SKILL.md").is_file())
        self.assertTrue((plugin_dst / "agents" / "polaris-audit.md").is_file())
        self.assertTrue((plugin_dst / "rules" / "epistemic-gates.md").is_file())

        # Without --force, reinstalling onto existing target must raise FileExistsError.
        with self.assertRaises(FileExistsError):
            install_polaris(mode="plugin", target=plugin_dst, source=REPO_ROOT, force=False)

        # With --force, overwrite succeeds cleanly.
        res_force = install_polaris(mode="plugin", target=plugin_dst, source=REPO_ROOT, force=True)
        self.assertTrue(res_force["ok"])

        # Standalone skills install mode.
        skills_dst = self.root / "standalone_skills"
        res_skills = install_polaris(mode="skills", target=skills_dst, source=REPO_ROOT)
        self.assertTrue(res_skills["ok"])
        for skill in ("polaris", "polaris-ideate", "polaris-compose", "polaris-audit"):
            self.assertTrue((skills_dst / skill / "SKILL.md").is_file())

        # CLI `polaris install --dry-run --json` works cleanly.
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = polaris_cli_main(
                [
                    "install",
                    "--mode",
                    "project",
                    "--target",
                    str(self.root / "proj_skills"),
                    "--source",
                    str(REPO_ROOT),
                    "--dry-run",
                    "--json",
                ]
            )
        self.assertEqual(rc, 0)
        self.assertTrue(json.loads(buf.getvalue())["ok"])
        self.assertFalse((self.root / "proj_skills").exists())

    def test_standalone_copied_compose_and_ideate_skills_lint_strict_independently(self) -> None:
        isolated_compose = self.root / "isolated_compose"
        shutil.copytree(COMPOSE_ROOT, isolated_compose, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        proc_doc = subprocess.run(
            [sys.executable, str(isolated_compose / "scripts" / "polaris.py"), "doctor", "--strict", "--json"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc_doc.returncode, 0, proc_doc.stdout + proc_doc.stderr)
        self.assertTrue(json.loads(proc_doc.stdout)["ok"])

        # Lint the ENTIRE copied polaris-compose tree (including references/absorption-map.md).
        proc_lint_all = subprocess.run(
            [
                sys.executable,
                str(isolated_compose / "scripts" / "amc.py"),
                "lint",
                str(isolated_compose),
                "--tier",
                "index",
                "--strict",
                "--skip-invariants",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc_lint_all.returncode, 0, proc_lint_all.stdout + proc_lint_all.stderr)

        # Also copy polaris-ideate standalone and verify its entire tree passes strict lint.
        isolated_ideate = self.root / "isolated_ideate"
        shutil.copytree(IDEATE_ROOT, isolated_ideate, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        proc_ideate = subprocess.run(
            [
                sys.executable,
                str(isolated_compose / "scripts" / "polaris.py"),
                "lint",
                str(isolated_ideate),
                "--tier",
                "index",
                "--strict",
                "--skip-invariants",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc_ideate.returncode, 0, proc_ideate.stdout + proc_ideate.stderr)

        # Also copy polaris-audit standalone and verify its entire tree passes strict lint.
        isolated_audit = self.root / "isolated_audit"
        shutil.copytree(AUDIT_ROOT, isolated_audit, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        proc_audit = subprocess.run(
            [
                sys.executable,
                str(isolated_compose / "scripts" / "polaris.py"),
                "lint",
                str(isolated_audit),
                "--tier",
                "index",
                "--strict",
                "--skip-invariants",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc_audit.returncode, 0, proc_audit.stdout + proc_audit.stderr)

    def test_non_editable_wheel_install_works_outside_clone_and_discovers_host_layouts(self) -> None:
        if importlib.util.find_spec("setuptools") is None:
            self.skipTest("setuptools is required for PEP 517 wheel build test")

        src_copy = self.root / "src_copy"
        shutil.copytree(
            REPO_ROOT,
            src_copy,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".git", "build", "dist", "*.egg-info", ".venv"),
        )
        site_dir = self.root / "wheel_site"
        site_dir.mkdir()
        has_bdist_wheel = importlib.util.find_spec("wheel") is not None or (
            importlib.util.find_spec("setuptools.command.bdist_wheel") is not None
        )
        if has_bdist_wheel:
            wheel_dir = self.root / "wheelhouse"
            wheel_dir.mkdir()
            proc_build = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    "import setuptools.build_meta as bm, sys; print(bm.build_wheel(sys.argv[1]))",
                    str(wheel_dir),
                ],
                cwd=str(src_copy),
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_build.returncode, 0, proc_build.stdout + proc_build.stderr)
            wheels = list(wheel_dir.glob("*.whl"))
            self.assertEqual(len(wheels), 1, f"Expected 1 wheel, found: {wheels}")
            with zipfile.ZipFile(wheels[0], "r") as zf:
                zf.extractall(site_dir)
            record_files = list(site_dir.glob("*.dist-info/RECORD"))
            self.assertEqual(len(record_files), 1)
            record_text = record_files[0].read_text(encoding="utf-8")
            self.assertIn("polaris_cli/_bundle/plugin.json", record_text)
            self.assertIn("polaris_cli/_bundle/skills/polaris-compose/SKILL.md", record_text)
        else:
            proc_build = subprocess.run(
                [sys.executable, "setup.py", "build_py", "--build-lib", str(site_dir)],
                cwd=str(src_copy),
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_build.returncode, 0, proc_build.stdout + proc_build.stderr)

        # Confirm zero top-level `amc_mdspec` pollution in installed site-packages, and verify v3.1/v3.2 modules bundled.
        self.assertFalse((site_dir / "amc_mdspec").exists())
        self.assertTrue((site_dir / "polaris_cli" / "_mdspec" / "cli.py").is_file())
        self.assertTrue((site_dir / "polaris_cli" / "_mdspec" / "adapters.py").is_file())
        self.assertTrue((site_dir / "polaris_cli" / "_mdspec" / "benchmark_v32.py").is_file())
        self.assertTrue((site_dir / "polaris_cli" / "_bundle" / "plugin.json").is_file())

        outside_cwd = self.root / "outside_work"
        outside_cwd.mkdir()
        fresh_home = self.root / "fresh_home"
        fresh_home.mkdir()
        (outside_cwd / "note.md").write_text("# Sample Note\n\nAll clean.\n", encoding="utf-8")

        base_env = os.environ.copy()
        base_env["PYTHONPATH"] = str(site_dir)
        base_env["HOME"] = str(fresh_home)
        base_env["USERPROFILE"] = str(fresh_home)
        base_env.pop("POLARIS_HOME", None)

        def run_wheel_cli(*args: str, cwd: Path = outside_cwd, env: dict[str, str] = base_env) -> subprocess.CompletedProcess[str]:
            return subprocess.run(
                [sys.executable, "-m", "polaris_cli.cli", *args],
                cwd=str(cwd),
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )

        # 1. `polaris lint` works outside clone with empty HOME.
        p_lint = run_wheel_cli("lint", "note.md", "--tier", "index", "--strict", "--skip-invariants")
        self.assertEqual(p_lint.returncode, 0, p_lint.stdout + p_lint.stderr)

        # 2. `polaris doctor --strict` and `--profile research --strict` succeed from bundled wheel payload!
        p_doc = run_wheel_cli("doctor", "--strict", "--json")
        self.assertEqual(p_doc.returncode, 0, p_doc.stdout + p_doc.stderr)
        doc_payload = json.loads(p_doc.stdout)
        self.assertTrue(doc_payload["ok"])
        self.assertTrue(doc_payload["skill_md_present"])
        self.assertIn("_bundle", doc_payload["skill_root"])

        p_res = run_wheel_cli("doctor", "--profile", "research", "--strict", "--json")
        self.assertEqual(p_res.returncode, 0, p_res.stdout + p_res.stderr)
        self.assertTrue(json.loads(p_res.stdout)["ok"])

        p_adp = run_wheel_cli("adapter", "status", "--strict", "--json")
        self.assertEqual(p_adp.returncode, 0, p_adp.stdout + p_adp.stderr)
        self.assertTrue(json.loads(p_adp.stdout)["ok"])

        p_eval_help = run_wheel_cli("eval-rag", "--help")
        self.assertEqual(p_eval_help.returncode, 0, p_eval_help.stdout + p_eval_help.stderr)

        # 3. `polaris install --dry-run` works WITHOUT `--source` from outside the clone!
        p_dry = run_wheel_cli("install", "--dry-run", "--json")
        self.assertEqual(p_dry.returncode, 0, p_dry.stdout + p_dry.stderr)
        self.assertTrue(json.loads(p_dry.stdout)["ok"])

        # 4. Host destination discovery after `--mode skills --platform claude|codex` and `--mode project`.
        for platform_name, expected_frag in (
            ("claude", ".claude/skills/polaris-compose"),
            ("codex", ".codex/skills/polaris-compose"),
        ):
            host_home = self.root / f"home_{platform_name}"
            host_home.mkdir()
            host_env = dict(base_env)
            host_env["HOME"] = str(host_home)
            host_env["USERPROFILE"] = str(host_home)

            p_inst = run_wheel_cli("install", "--mode", "skills", "--platform", platform_name, "--json", env=host_env)
            self.assertEqual(p_inst.returncode, 0, p_inst.stdout + p_inst.stderr)
            p_chk = run_wheel_cli("doctor", "--strict", "--json", env=host_env)
            self.assertEqual(p_chk.returncode, 0, p_chk.stdout + p_chk.stderr)
            chk_data = json.loads(p_chk.stdout)
            self.assertTrue(chk_data["ok"])
            self.assertTrue(chk_data["skill_root"].endswith(expected_frag), chk_data["skill_root"])

        proj_dir = self.root / "proj_repo"
        proj_dir.mkdir()
        p_proj_inst = run_wheel_cli("install", "--mode", "project", "--json", cwd=proj_dir)
        self.assertEqual(p_proj_inst.returncode, 0, p_proj_inst.stdout + p_proj_inst.stderr)
        p_proj_doc = run_wheel_cli("doctor", "--strict", "--json", cwd=proj_dir)
        self.assertEqual(p_proj_doc.returncode, 0, p_proj_doc.stdout + p_proj_doc.stderr)
        proj_data = json.loads(p_proj_doc.stdout)
        self.assertTrue(proj_data["ok"])
        self.assertTrue(proj_data["skill_root"].endswith(".agents/skills/polaris-compose"), proj_data["skill_root"])


class PolarisCliImportHardeningTests(unittest.TestCase):
    def test_clone_fallback_import_succeeds_without_bundled_mdspec(self) -> None:
        self.assertTrue(callable(polaris_cli_main))

    def test_narrowed_module_not_found_does_not_swallow_unrelated_importerror(self) -> None:
        import importlib
        import importlib.machinery
        import types

        import polaris_cli.cli as cli_mod

        saved_cli = sys.modules.get("polaris_cli.cli")
        saved_pkg = sys.modules.get("polaris_cli._mdspec")
        saved_sub = sys.modules.get("polaris_cli._mdspec.cli")

        fake_pkg = types.ModuleType("polaris_cli._mdspec")
        fake_pkg.__path__ = []  # type: ignore[attr-defined]
        fake_pkg.__package__ = "polaris_cli._mdspec"

        class _UnrelatedMissingLoader:
            def create_module(self, spec):  # noqa: ANN001
                return None

            def exec_module(self, module):  # noqa: ANN001
                raise ModuleNotFoundError(
                    "No module named 'unrelated_internal_dep'",
                    name="unrelated_internal_dep",
                )

        class _UnrelatedMissingFinder:
            def find_spec(self, fullname, path, target=None):  # noqa: ANN001
                if fullname == "polaris_cli._mdspec.cli":
                    return importlib.machinery.ModuleSpec(fullname, _UnrelatedMissingLoader())
                return None

        finder = _UnrelatedMissingFinder()
        sys.modules.pop("polaris_cli.cli", None)
        sys.modules["polaris_cli._mdspec"] = fake_pkg
        sys.modules.pop("polaris_cli._mdspec.cli", None)
        sys.meta_path.insert(0, finder)
        try:
            with self.assertRaises(ModuleNotFoundError) as ctx:
                importlib.import_module("polaris_cli.cli")
            self.assertEqual(ctx.exception.name, "unrelated_internal_dep")
        finally:
            if finder in sys.meta_path:
                sys.meta_path.remove(finder)
            sys.modules.pop("polaris_cli.cli", None)
            if saved_cli is not None:
                sys.modules["polaris_cli.cli"] = saved_cli
            else:
                sys.modules.pop("polaris_cli.cli", None)
            if saved_pkg is not None:
                sys.modules["polaris_cli._mdspec"] = saved_pkg
            else:
                sys.modules.pop("polaris_cli._mdspec", None)
            if saved_sub is not None:
                sys.modules["polaris_cli._mdspec.cli"] = saved_sub
            else:
                sys.modules.pop("polaris_cli._mdspec.cli", None)
            importlib.import_module("polaris_cli.cli")
            self.assertIs(sys.modules["polaris_cli.cli"], cli_mod)


if __name__ == "__main__":
    unittest.main()
