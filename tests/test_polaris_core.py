"""Zero-dependency regression suite for Academic Markdown Composer."""

from __future__ import annotations

import io
import json
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILL_ROOT = REPO_ROOT / "skills" / "polaris-compose"
SCRIPTS_DIR = SKILL_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import amc  # noqa: E402
import check_markdown  # noqa: E402
from amc_mdspec import audit_file  # noqa: E402
from amc_mdspec.citations import names_match  # noqa: E402
from amc_mdspec.scaffold import render_project_config, render_template, write_lf  # noqa: E402

FORBIDDEN_SCRIPT_TOKENS = (
    "CP2K",
    "MACE-OFF",
    "z_AFM",
    "RTX 4060",
    "phact-spec",
    "phact.spec",
    "phact_mdspec",
    "havana",
)

STEM_POSITIONING_TOKENS = ("STEM", "semiconductor", "VLSI", "AGI", "domain-fluency.md")


def _lf(text: str) -> str:
    body = text.replace("\r\n", "\n").replace("\r", "\n")
    if not body.endswith("\n"):
        body += "\n"
    return body


def _rule_ids(report) -> set[str]:
    return {finding.rule_id for finding in report.findings}


def _findings_for(report, rule_id: str):
    return [finding for finding in report.findings if finding.rule_id == rule_id]


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _stale_verified_at() -> str:
    stamp = datetime.now(timezone.utc) - timedelta(days=400)
    return stamp.replace(microsecond=0).isoformat().replace("+00:00", "Z")


CLEAN_NOTE = _lf(
    """
# Scratch Note

The residual is $r = y - x$.

$$
E = mc^{2}
$$

The identity is recorded for later use.
"""
)

VALID_THEORY_FENCE = {
    "schema": "amc.spec/v1",
    "tier": "theory",
    "authority": "theory",
    "conventions": {
        "units_or_domain": "Dimensionless continuous time.",
        "exact_identities": ["The residual identity holds exactly."],
        "approximations": ["A finite step replaces the integral."],
        "failure_regimes": ["The identity is not claimed for discontinuous coefficients."],
    },
}

VALID_REF_BLOCK = _lf(
    """
The construction follows ([Song, et al. 2021](#ref-1)).

## References

<a id="ref-1"></a>[1] [Song et al., Score-Based Generative Modeling through Stochastic Differential Equations, *ICLR* (2021), arXiv:2011.13456](https://arxiv.org/abs/2011.13456)
"""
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

DOI_REF_LINE = (
    '<a id="ref-1"></a>[1] [Author, A. Title of the work, *Journal* **1**, 1-2 (2021), '
    "doi:10.1000/xyz](https://doi.org/10.1000/xyz)\n"
)

NIST_LEDGER_RECORD = {
    "id": "url:https://dlmf.nist.gov/",
    "doi": None,
    "arxiv": None,
    "url": "https://dlmf.nist.gov/",
    "title": "Digital Library of Mathematical Functions",
    "first_author": "NIST",
    "authors": ["NIST"],
    "year": 2024,
    "venue": "DLMF",
    "retracted": False,
    "published_doi": None,
    "source": "manual",
    "aliases": [],
    "claims": [],
}


def _fence(contract: dict) -> str:
    return "```amc-spec\n" + json.dumps(contract, indent=2) + "\n```\n"


def _ledger_payload(*records: dict) -> str:
    stamped = []
    for record in records:
        item = dict(record)
        item.setdefault("verified_at", _utc_now())
        stamped.append(item)
    return json.dumps({"schema": "amc.citations/v1", "records": stamped}, indent=2) + "\n"


def _theory_doc(*, conventions: dict | None = None, authority: str = "theory", body: str | None = None) -> str:
    contract = dict(VALID_THEORY_FENCE)
    contract["authority"] = authority
    if conventions is None:
        contract.pop("conventions", None)
    else:
        contract["conventions"] = conventions
    prose = body if body is not None else VALID_REF_BLOCK
    return _lf("# Theory Page\n\n" + prose + "\n" + _fence(contract))


def _spec_contract(
    *,
    module_path: str,
    callables: list[str],
    tensors: list[dict] | None = None,
    extra: dict | None = None,
) -> dict:
    contract = {
        "schema": "amc.spec/v1",
        "tier": "spec",
        "authority": "executable",
        "modules": [{"path": module_path, "callables": callables}],
        "symbols": [{"name": "dt", "value": "0.001", "unit": "1", "code": "DT"}],
        "signs": [{"name": "forward_time", "convention": "t increases along the update."}],
        "acceptance": [{"id": "callable-bound", "criterion": "The callable exists."}],
    }
    if tensors is not None:
        contract["tensors"] = tensors
    if extra:
        contract.update(extra)
    return contract


def _spec_doc(contract: dict, body: str) -> str:
    return _lf("# Spec Page\n\n" + body + "\n" + _fence(contract))


def _manuscript_doc(body: str, extra: dict | None = None) -> str:
    contract = {"schema": "amc.spec/v1", "tier": "manuscript", "authority": "manuscript"}
    if extra:
        contract.update(extra)
    return _lf("# Manuscript\n\n" + body + "\n" + _fence(contract))


def _doi_manuscript(intext: str = "See ([Author, 2021](#ref-1)).\n") -> str:
    return _manuscript_doc(intext + "\n## References\n\n" + DOI_REF_LINE)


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

    def write_bytes(self, rel: str, data: bytes) -> Path:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def write_ledger(self, *records: dict) -> Path:
        return self.write(".amc/citations.json", _ledger_payload(*records))

    def audit(self, rel: str, text: str | None = None, **kwargs):
        path = self.root / rel
        if text is not None:
            self.write(rel, text)
        return audit_file(path, repo_root=self.root, **kwargs)

    def run_cli(self, argv: list[str]) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = amc.main(argv)
        return code, stdout.getvalue(), stderr.getvalue()

    def write_dt_module(self, rel: str, body: str, *, name: str = "DT", value: str = "0.001") -> Path:
        return self.write(rel, f"{name} = {value}\n{body}")


class KatexCoreRegressionTests(AmcMarkdownTestCase):
    def test_bold_code_span_does_not_glue(self) -> None:
        report = self.audit("scratch.md", "# Note\n\nUse **`code`** in running prose.\n")
        self.assertEqual(report.error_count, 0, report.findings)

    def test_mathrm_angstrom_fails_text_angstrom_passes(self) -> None:
        bad = self.audit("bad.md", "# Note\n\nThe length is $1\\,\\mathrm{\\AA}$.\n")
        self.assertIn("MATHRM_NONLETTER", _rule_ids(bad))
        good = self.audit("good.md", "# Note\n\nThe length is $1\\,\\text{\\AA}$.\n")
        self.assertNotIn("MATHRM_NONLETTER", _rule_ids(good))
        self.assertEqual(good.error_count, 0, good.findings)

    def test_non_ascii_en_dash_in_math(self) -> None:
        report = self.audit("scratch.md", "# Note\n\nThe range is $a–b$.\n")
        self.assertIn("NON_ASCII_MATH", _rule_ids(report))

    def test_bare_vert_star_and_prime_inline(self) -> None:
        vert = self.audit("vert.md", "# Note\n\nThe abs is $|x|$.\n")
        star = self.audit("star.md", "# Note\n\nThe product is $a*b$.\n")
        prime = self.audit("prime.md", "# Note\n\nThe derivative is $f'$.\n")
        self.assertIn("BARE_VERT", _rule_ids(vert))
        self.assertIn("BARE_STAR_INLINE", _rule_ids(star))
        self.assertIn("BARE_PRIME", _rule_ids(prime))

    def test_iint_inline_fails_iiint_inline_passes(self) -> None:
        bad = self.audit("iint.md", "# Note\n\nThe integral is $\\iint f$.\n")
        good = self.audit("iiint.md", "# Note\n\nThe integral is $\\iiint f$.\n")
        self.assertIn("IINT_INLINE", _rule_ids(bad))
        self.assertNotIn("IINT_INLINE", _rule_ids(good))
        self.assertEqual(good.error_count, 0, good.findings)

    def test_html_like_in_math(self) -> None:
        report = self.audit("scratch.md", "# Note\n\nThe compare is $I<J$.\n")
        self.assertIn("HTML_LIKE_IN_MATH", _rule_ids(report))

    def test_double_superscript(self) -> None:
        report = self.audit("scratch.md", "# Note\n\nThe power is $x^2^3$.\n")
        self.assertIn("DOUBLE_SUPERSCRIPT", _rule_ids(report))

    def test_overlong_inline_math(self) -> None:
        expr = "x" + ("+x" * 60)
        self.assertGreater(len(expr), 110)
        report = self.audit("scratch.md", f"# Note\n\nThe span is ${expr}$.\n")
        self.assertIn("OVERLONG_INLINE_MATH", _rule_ids(report))

    def test_inline_table_and_indented_display(self) -> None:
        inline = self.audit("inline.md", "# Note\n\nSee $$E=mc^{2}$$ here.\n")
        table = self.audit("table.md", "# Note\n\n| qty |\n| --- |\n| $$E=mc^{2}$$ |\n")
        indented = self.audit("indented.md", "# Note\n\n  $$\n  E = mc^{2}\n  $$\n")
        self.assertIn("INLINE_DISPLAY", _rule_ids(inline))
        self.assertIn("INLINE_DISPLAY", _rule_ids(table))
        self.assertIn("INLINE_DISPLAY", _rule_ids(indented))

    def test_display_blank_lines_empty_and_unclosed(self) -> None:
        missing_before = self.audit(
            "before.md",
            "# Note\nThe next line opens display.\n$$\nE = mc^{2}\n$$\n\nDone.\n",
        )
        missing_after = self.audit(
            "after.md",
            "# Note\n\n$$\nE = mc^{2}\n$$\nDone.\n",
        )
        empty = self.audit("empty.md", "# Note\n\n$$\n\n$$\n\nDone.\n")
        unclosed = self.audit("unclosed.md", "# Note\n\n$$\nE = mc^{2}\n")
        self.assertIn("NO_BLANK_BEFORE_DISPLAY", _rule_ids(missing_before))
        self.assertIn("NO_BLANK_AFTER_DISPLAY", _rule_ids(missing_after))
        self.assertIn("EMPTY_DISPLAY_BLOCK", _rule_ids(empty))
        self.assertIn("UNCLOSED_DISPLAY_BLOCK", _rule_ids(unclosed))

    def test_crossed_begin_end_stack(self) -> None:
        report = self.audit(
            "scratch.md",
            "# Note\n\n$$\n\\begin{aligned}\\begin{cases} x \\end{aligned}\\end{cases}\n$$\n\nDone.\n",
        )
        self.assertIn("BEGIN_END_MISMATCH", _rule_ids(report))

    def test_disallowed_environment(self) -> None:
        report = self.audit(
            "scratch.md",
            "# Note\n\n$$\n\\begin{equation} x = 1 \\end{equation}\n$$\n\nDone.\n",
        )
        self.assertIn("DISALLOWED_ENV", _rule_ids(report))

    def test_equation_tag_rules(self) -> None:
        inline = self.audit("inline.md", "# Note\n\nThe tag is $\\tag{1} x$.\n")
        nonstandard = self.audit(
            "tag.md",
            "# Note\n\n$$\nx = 1 \\tag{A}\n$$\n\nDone.\n",
        )
        aligned = self.audit(
            "aligned.md",
            "# Note\n\n$$\n\\begin{aligned}\nx &= 1 \\tag{1}\n\\end{aligned}\n$$\n\nDone.\n",
        )
        duplicate = self.audit(
            "dup.md",
            "# Note\n\n$$\nx = 1 \\tag{1}\n$$\n\n$$\ny = 2 \\tag{1}\n$$\n\nDone.\n",
        )
        self.assertIn("TAG_IN_INLINE", _rule_ids(inline))
        self.assertIn("NON_STANDARD_TAG", _rule_ids(nonstandard))
        self.assertIn("TAG_INSIDE_ALIGNED", _rule_ids(aligned))
        self.assertIn("DUPLICATE_TAG", _rule_ids(duplicate))

    def test_wide_display_line_warning(self) -> None:
        wide = "x = " + ("a" * 240)
        self.assertGreater(len(wide), 240)
        report = self.audit("scratch.md", f"# Note\n\n$$\n{wide}\n$$\n\nDone.\n")
        self.assertIn("WIDE_DISPLAY_LINE", _rule_ids(report))
        self.assertEqual(_findings_for(report, "WIDE_DISPLAY_LINE")[0].severity, "warning")

    def test_heading_math(self) -> None:
        report = self.audit("scratch.md", "# Energy $E$\n\nBody text.\n")
        self.assertIn("MATH_IN_HEADING", _rule_ids(report))

    def test_odd_dollar_and_escaped_dollar(self) -> None:
        odd = self.audit("odd.md", "# Note\n\nThe value is $x.\n")
        escaped = self.audit("escaped.md", "# Note\n\nThe cost is \\$5 and \\$6.\n")
        self.assertIn("ODD_DOLLAR", _rule_ids(odd))
        self.assertNotIn("ODD_DOLLAR", _rule_ids(escaped))
        self.assertEqual(escaped.error_count, 0, escaped.findings)

    def test_spaces_inside_inline_math(self) -> None:
        report = self.audit("scratch.md", "# Note\n\nThe value is $ x$.\n")
        self.assertIn("SPACE_INSIDE_INLINE_MATH", _rule_ids(report))

    def test_ascii_alnum_touching_dollar(self) -> None:
        report = self.audit("scratch.md", "# Note\n\nThe token x$y$ is glued.\n")
        self.assertIn("ASCII_ALNUM_TOUCHING_DOLLAR", _rule_ids(report))

    def test_italic_wrapping_math(self) -> None:
        report = self.audit("scratch.md", "# Note\n\nThe *energy $E$* is wrapped.\n")
        self.assertIn("ITALIC_WRAPPING_MATH", _rule_ids(report))

    def test_cjk_bold_flanking_collision(self) -> None:
        report = self.audit("scratch.md", "# Note\n\n这是**（重点）**内容。\n")
        self.assertIn("BOLD_FLANK_COLLISION", _rule_ids(report))

    def test_clean_note_has_zero_findings(self) -> None:
        report = self.audit("scratch.md", CLEAN_NOTE)
        self.assertEqual(report.findings, [])
        self.assertEqual(report.tier, "note")
        self.assertEqual(report.tier_source, "default_note")


class KatexWhitelistTests(AmcMarkdownTestCase):
    def test_unwhitelisted_operator_macros_fail_with_hint(self) -> None:
        for cmd in ("Tr", "tr", "erf", "erfc", "diag", "Var", "Cov"):
            with self.subTest(cmd=cmd):
                report = self.audit(f"{cmd}.md", f"# Note\n\nThe op is $\\{cmd}(x)$.\n")
                hits = _findings_for(report, "UNWHITELISTED_KATEX_CMD")
                self.assertTrue(hits, report.findings)
                self.assertIn(f"\\operatorname{{{cmd}}}", hits[0].message)

    def test_whitelisted_commands_pass(self) -> None:
        samples = (
            r"$\argmin_x f$",
            r"$\argmax_x f$",
            r"$\bra{\phi}$",
            r"$\ket{\psi}$",
            r"$\braket{\phi \mid \psi}$",
            r"$a \coloneqq b$",
            r"$a \eqqcolon b$",
            r"$a \triangleq b$",
            r"$\bm{x}$",
            r"$\bigoplus_i x_i$",
            r"$\bigotimes_i x_i$",
            r"$\dddot{x}$",
            r"$\hslash$",
            r"$A \rightleftharpoons B$",
            r"$x \longmapsto y$",
            r"$\operatorname{Tr}(A)$",
            r"$\operatorname{erf}(x)$",
        )
        for idx, sample in enumerate(samples):
            with self.subTest(sample=sample):
                report = self.audit(f"ok{idx}.md", f"# Note\n\nThe form is {sample}.\n")
                self.assertEqual(report.error_count, 0, report.findings)
                self.assertNotIn("UNWHITELISTED_KATEX_CMD", _rule_ids(report))

    def test_inline_star_fails_display_star_passes(self) -> None:
        inline = self.audit("inline.md", "# Note\n\nThe max is $\\operatorname*{max}_x f$.\n")
        display = self.audit(
            "display.md",
            "# Note\n\n$$\n\\operatorname*{arg\\,min}_x f(x)\n$$\n\nDone.\n",
        )
        self.assertIn("BARE_STAR_INLINE", _rule_ids(inline))
        self.assertEqual(display.error_count, 0, display.findings)
        self.assertEqual(display.warning_count, 0, display.findings)


class TierAndContractTests(AmcMarkdownTestCase):
    def test_undeclared_scratch_note_defaults_to_note(self) -> None:
        report = self.audit("scratch.md", CLEAN_NOTE)
        self.assertEqual(report.tier, "note")
        self.assertEqual(report.tier_source, "default_note")
        self.assertEqual(report.findings, [])

    def test_undeclared_docs_file_warns_or_errors(self) -> None:
        report = self.audit("docs/page.md", CLEAN_NOTE)
        hits = _findings_for(report, "TIER_UNDECLARED")
        self.assertTrue(hits)
        self.assertEqual(hits[0].severity, "warning")

        strict_cli = self.audit("docs/page.md", CLEAN_NOTE, require_docs_tier=True)
        self.assertEqual(_findings_for(strict_cli, "TIER_UNDECLARED")[0].severity, "error")

        self.write(
            ".amc/config.json",
            json.dumps({"schema": "amc.config/v1", "require_docs_tier": True}) + "\n",
        )
        via_config = self.audit("docs/page.md", CLEAN_NOTE)
        self.assertEqual(_findings_for(via_config, "TIER_UNDECLARED")[0].severity, "error")

    def test_theory_conventions_and_authority(self) -> None:
        missing = self.audit("theory.md", _theory_doc(conventions=None))
        self.assertIn("THEORY_CONVENTIONS_MISSING", _rule_ids(missing))

        valid = self.audit("theory_ok.md", _theory_doc(conventions=VALID_THEORY_FENCE["conventions"]))
        self.assertEqual(valid.error_count, 0, valid.findings)
        self.assertIn("CITATION_UNVERIFIED", _rule_ids(valid))
        self.assertEqual(_findings_for(valid, "CITATION_UNVERIFIED")[0].severity, "warning")
        self.assertEqual(valid.citation_metadata_status, "unchecked (offline)")

        self.write_ledger(SONG_LEDGER_RECORD)
        verified = self.audit("theory_ok.md", _theory_doc(conventions=VALID_THEORY_FENCE["conventions"]))
        self.assertEqual(verified.error_count, 0, verified.findings)
        self.assertEqual(verified.warning_count, 0, verified.findings)
        self.assertEqual(verified.citation_metadata_status, "ledger-verified (1/1)")

        executable = self.audit(
            "theory_exec.md",
            _theory_doc(conventions=VALID_THEORY_FENCE["conventions"], authority="executable"),
        )
        self.assertIn("THEORY_EXECUTABLE_AUTHORITY", _rule_ids(executable))

    def test_spec_python_ast_callables(self) -> None:
        self.write_dt_module(
            "src/score.py",
            "class ScoreNet:\n    def forward(self):\n        return None\n\n\ndef score_step():\n    return None\n",
        )
        body = "The network updates the state.\n"
        passing = self.audit(
            "spec.md",
            _spec_doc(
                _spec_contract(module_path="src/score.py", callables=["ScoreNet.forward", "score_step"]),
                body,
            ),
        )
        self.assertEqual(passing.error_count, 0, passing.findings)

        missing = self.audit(
            "spec_missing.md",
            _spec_doc(
                _spec_contract(module_path="src/score.py", callables=["ScoreNet.missing"]),
                body,
            ),
        )
        self.assertIn("CONTRACT_MISSING_CALLABLE", _rule_ids(missing))

        self.write("src/broken.py", "def broken(\n")
        unparsable = self.audit(
            "spec_broken.md",
            _spec_doc(_spec_contract(module_path="src/broken.py", callables=["broken"]), body),
        )
        hits = _findings_for(unparsable, "CONTRACT_UNPARSEABLE_MODULE")
        self.assertTrue(hits)
        self.assertEqual(hits[0].severity, "warning")

        traversal = self.audit(
            "spec_trav.md",
            _spec_doc(_spec_contract(module_path="../outside.py", callables=["run"]), body),
        )
        self.assertIn("CONTRACT_MISSING_MODULE", _rule_ids(traversal))

    def test_spec_non_python_kernel_scan(self) -> None:
        self.write("kernels/score.cu", "#define DT 0.001\n__global__ void launch_score(float* x) { }\n")
        body = "The device entry launches the score kernel.\n"
        passing = self.audit(
            "cuda.md",
            _spec_doc(_spec_contract(module_path="kernels/score.cu", callables=["launch_score"]), body),
        )
        self.assertEqual(passing.error_count, 0, passing.findings)
        self.assertEqual(passing.warning_count, 0, passing.findings)

        missing = self.audit(
            "cuda_missing.md",
            _spec_doc(_spec_contract(module_path="kernels/score.cu", callables=["missing_kernel"]), body),
        )
        self.assertIn("CONTRACT_MISSING_CALLABLE", _rule_ids(missing))

    def test_spec_optional_tensors(self) -> None:
        self.write_dt_module("src/model.py", "def forward_step():\n    return None\n")
        mentioned = self.audit(
            "tensor_ok.md",
            _spec_doc(
                _spec_contract(
                    module_path="src/model.py",
                    callables=["forward_step"],
                    tensors=[{"name": "x_t", "shape": "[B, D]", "dtype": "float32", "code": "x_t"}],
                ),
                "The state $x_{t}$ is updated in place.\n",
            ),
        )
        self.assertEqual(mentioned.error_count, 0, mentioned.findings)
        self.assertEqual(mentioned.warning_count, 0, mentioned.findings)

        hidden = self.audit(
            "tensor_hidden.md",
            _spec_doc(
                _spec_contract(
                    module_path="src/model.py",
                    callables=["forward_step"],
                    tensors=[{"name": "z_hidden", "shape": "[B, D]", "dtype": "float32", "code": "z_hidden"}],
                ),
                "The state is updated in place.\n",
            ),
        )
        hits = _findings_for(hidden, "CONTRACT_TENSOR_UNMENTIONED")
        self.assertTrue(hits)
        self.assertEqual(hits[0].severity, "warning")

        missing_shape = self.audit(
            "tensor_shape.md",
            _spec_doc(
                _spec_contract(
                    module_path="src/model.py",
                    callables=["forward_step"],
                    tensors=[{"name": "x_t", "dtype": "float32", "code": "x_t"}],
                ),
                "The state $x_t$ is updated in place.\n",
            ),
        )
        self.assertIn("SPEC_FIELD_MISSING", _rule_ids(missing_shape))

    def test_archive_authority_rules(self) -> None:
        executable = {
            "schema": "amc.spec/v1",
            "tier": "archive",
            "authority": "executable",
        }
        banana = {
            "schema": "amc.spec/v1",
            "tier": "archive",
            "authority": "banana",
        }
        exec_report = self.audit("archive_exec.md", "# Archive\n\nRetained text.\n\n" + _fence(executable))
        banana_report = self.audit("archive_banana.md", "# Archive\n\nRetained text.\n\n" + _fence(banana))
        self.assertIn("ARCHIVE_AUTHORITY", _rule_ids(exec_report))
        self.assertIn("INVALID_AUTHORITY", _rule_ids(banana_report))

    def test_html_comment_metadata_rejected(self) -> None:
        only_comment = self.audit(
            "comment.md",
            "# Note\n\n<!-- amc-doc: {\"tier\": \"note\"} -->\n\nBody text.\n",
        )
        self.assertIn("UNSUPPORTED_COMMENT_METADATA", _rule_ids(only_comment))

        both = self.audit(
            "conflict.md",
            "# Index\n\n<!-- amc-doc: {\"tier\": \"index\"} -->\n\nBody text.\n\n"
            + _fence({"schema": "amc.spec/v1", "tier": "index", "authority": "navigation"}),
        )
        self.assertIn("CONFLICTING_METADATA", _rule_ids(both))


class CitationAndArxivTests(AmcMarkdownTestCase):
    def _audit_refs(self, name: str, body: str, refs: str):
        text = _manuscript_doc(body + "\n## References\n\n" + refs)
        return self.audit(name, text)

    def test_doi_match_mismatch_and_urlencoded(self) -> None:
        match = self._audit_refs(
            "doi_ok.md",
            "See ([Author, 2021](#ref-1)).\n",
            '<a id="ref-1"></a>[1] [Author, Title, *Journal* **1**, 1-2 (2021), doi:10.1000/xyz](https://doi.org/10.1000/xyz)\n',
        )
        self.assertEqual(match.error_count, 0, match.findings)

        mismatch = self._audit_refs(
            "doi_bad.md",
            "See ([Author, 2021](#ref-1)).\n",
            '<a id="ref-1"></a>[1] [Author, Title, *Journal* **1**, 1-2 (2021), doi:10.1000/xyz](https://doi.org/10.1000/abc)\n',
        )
        self.assertIn("DOI_MISMATCH", _rule_ids(mismatch))

        decoded = self._audit_refs(
            "doi_dec.md",
            "See ([Author, 2021](#ref-1)).\n",
            '<a id="ref-1"></a>[1] [Author, Title, *Journal* **1**, 1-2 (2021), doi:10.1038/s41586-021-0001-0](https://doi.org/10.1038%2Fs41586-021-0001-0)\n',
        )
        self.assertEqual(decoded.error_count, 0, decoded.findings)

        paren_doi = self._audit_refs(
            "doi_paren.md",
            "See ([Torrie & Valleau, 1977](#ref-1)).\n",
            '<a id="ref-1"></a>[1] [Torrie, G. M. & Valleau, J. P. Nonphysical sampling distributions in Monte Carlo free-energy estimation: Umbrella sampling. *J. Comput. Phys.* **23**, 187–199 (1977), doi:10.1016/0021-9991(77)90121-8](https://doi.org/10.1016/0021-9991(77)90121-8)\n',
        )
        self.assertEqual(paren_doi.error_count, 0, paren_doi.findings)

    def test_non_doi_https_software_url(self) -> None:
        report = self._audit_refs(
            "https.md",
            "See ([Python, 2024](#ref-1)).\n",
            '<a id="ref-1"></a>[1] [Python Software Foundation, Python 3 Documentation (2024)](https://docs.python.org/3/)\n',
        )
        self.assertEqual(report.error_count, 0, report.findings)

    def test_contiguity_orphans_broken_jumps_and_missing_year(self) -> None:
        gap = self._audit_refs(
            "gap.md",
            "See ([Author, 2021](#ref-1)) and ([Author, 2022](#ref-3)).\n",
            (
                '<a id="ref-1"></a>[1] [Author, Title, *Journal* (2021)](https://docs.python.org/3/)\n'
                '<a id="ref-3"></a>[3] [Author, Title, *Journal* (2022)](https://docs.python.org/3/tutorial/)\n'
            ),
        )
        self.assertIn("REF_NOT_CONTIGUOUS", _rule_ids(gap))

        orphan = self._audit_refs(
            "orphan.md",
            "See ([Author, 2021](#ref-1)).\n",
            (
                '<a id="ref-1"></a>[1] [Author, Title, *Journal* (2021)](https://docs.python.org/3/)\n'
                '<a id="ref-2"></a>[2] [Author, Title, *Journal* (2022)](https://docs.python.org/3/tutorial/)\n'
            ),
        )
        self.assertIn("UNCITED_ORPHAN_REF", _rule_ids(orphan))

        broken = self._audit_refs(
            "broken.md",
            "See ([Author, 2021](#ref-2)).\n",
            '<a id="ref-1"></a>[1] [Author, Title, *Journal* (2021)](https://docs.python.org/3/)\n',
        )
        self.assertIn("BROKEN_REF_JUMP", _rule_ids(broken))

        missing_year = self._audit_refs(
            "year.md",
            "See ([Author](#ref-1)).\n",
            '<a id="ref-1"></a>[1] [Author, Title, *Journal* (2021)](https://docs.python.org/3/)\n',
        )
        self.assertIn("INTEXT_MISSING_YEAR", _rule_ids(missing_year))

        missing_ref_year = self._audit_refs(
            "refyear.md",
            "See ([Author, 2021](#ref-1)).\n",
            '<a id="ref-1"></a>[1] [Author, Title, *Journal*](https://docs.python.org/3/)\n',
        )
        self.assertIn("REF_MISSING_YEAR", _rule_ids(missing_ref_year))

    def test_arxiv_urls_and_mismatch(self) -> None:
        abs_v2 = self._audit_refs(
            "arxiv_abs.md",
            "See ([Song, et al. 2021](#ref-1)).\n",
            '<a id="ref-1"></a>[1] [Song et al., Score-Based Generative Modeling, *ICLR* (2021), arXiv:2011.13456](https://arxiv.org/abs/2011.13456v2)\n',
        )
        pdf = self._audit_refs(
            "arxiv_pdf.md",
            "See ([Song, et al. 2021](#ref-1)).\n",
            '<a id="ref-1"></a>[1] [Song et al., Score-Based Generative Modeling, *ICLR* (2021), arXiv:2011.13456](https://arxiv.org/pdf/2011.13456.pdf)\n',
        )
        mismatch = self._audit_refs(
            "arxiv_bad.md",
            "See ([Song, et al. 2021](#ref-1)).\n",
            '<a id="ref-1"></a>[1] [Song et al., Score-Based Generative Modeling, *ICLR* (2021), arXiv:2011.13456](https://arxiv.org/abs/2106.00000)\n',
        )
        oldstyle = self._audit_refs(
            "arxiv_old.md",
            "See ([Author, 1999](#ref-1)).\n",
            '<a id="ref-1"></a>[1] [Author, Title, *Journal* (1999), arXiv:hep-th/9901001](https://arxiv.org/abs/hep-th/9901001v1)\n',
        )
        self.assertEqual(abs_v2.error_count, 0, abs_v2.findings)
        self.assertEqual(pdf.error_count, 0, pdf.findings)
        self.assertIn("ARXIV_MISMATCH", _rule_ids(mismatch))
        self.assertEqual(oldstyle.error_count, 0, oldstyle.findings)

    def test_citation_cue_precision(self) -> None:
        self.write_dt_module("src/model.py", "def forward_step():\n    return None\n")
        quiet = self.audit(
            "quiet.md",
            _spec_doc(
                _spec_contract(module_path="src/model.py", callables=["forward_step"]),
                "We discuss the Nature of the bound and AI for Science.\n",
            ),
        )
        self.assertNotIn("CITATION_DEBT", _rule_ids(quiet))

        song = self.audit(
            "song.md",
            _spec_doc(
                _spec_contract(module_path="src/model.py", callables=["forward_step"]),
                "The construction follows Song et al., ICLR 2021.\n",
            ),
        )
        nature = self.audit(
            "nature.md",
            _spec_doc(
                _spec_contract(module_path="src/model.py", callables=["forward_step"]),
                "The bound was reported in Nature (2023).\n",
            ),
        )
        self.assertIn("CITATION_DEBT", _rule_ids(song))
        self.assertIn("CITATION_DEBT", _rule_ids(nature))


class InvariantAndConfigTests(AmcMarkdownTestCase):
    def test_empty_default_invariants_ignore_synthetic_tokens(self) -> None:
        report = self.audit(
            "scratch.md",
            "# Note\n\nThe cutoff is 4.06 nm on the Ising lattice.\n",
        )
        self.assertEqual(report.error_count, 0, report.findings)
        self.assertNotIn("INVALID_CONFIG", _rule_ids(report))

    def test_custom_invariant_context_and_negation_guards(self) -> None:
        config = {
            "schema": "amc.config/v1",
            "invariants": [
                {
                    "id": "FORBIDDEN_CUTOFF",
                    "match_regex": r"4\.06\s*nm",
                    "context_regex": r"cutoff|radius",
                    "negation_guards": ["not", "never"],
                    "message": "Do not hardcode the synthetic cutoff.",
                    "scope": "both",
                }
            ],
        }
        self.write(".amc/config.json", json.dumps(config, indent=2) + "\n")

        fired = self.audit("fired.md", "# Note\n\nThe cutoff radius is 4.06 nm.\n")
        self.assertIn("FORBIDDEN_CUTOFF", _rule_ids(fired))

        no_context = self.audit("nocontext.md", "# Note\n\nThe length is 4.06 nm.\n")
        self.assertNotIn("FORBIDDEN_CUTOFF", _rule_ids(no_context))

        guarded = self.audit("guarded.md", "# Note\n\nThe cutoff radius is not 4.06 nm.\n")
        self.assertNotIn("FORBIDDEN_CUTOFF", _rule_ids(guarded))

        display_fire = self.audit(
            "display_fire.md",
            "# Note\n\nSee the definition.\n\n$$\ncutoff = 4.06 nm\n$$\n\nDone.\n",
        )
        self.assertIn("FORBIDDEN_CUTOFF", _rule_ids(display_fire))

        display_guard = self.audit(
            "display_guard.md",
            "# Note\n\nThis is never the production value.\n\n$$\ncutoff = 4.06 nm\n$$\n\nDone.\n",
        )
        self.assertNotIn("FORBIDDEN_CUTOFF", _rule_ids(display_guard))

    def test_invalid_config_json_schema_and_regex(self) -> None:
        self.write(".amc/config.json", "{not json\n")
        bad_json = self.audit("a.md", CLEAN_NOTE)
        self.assertIn("INVALID_CONFIG", _rule_ids(bad_json))

        self.write(".amc/config.json", json.dumps({"schema": "wrong.schema"}) + "\n")
        bad_schema = self.audit("b.md", CLEAN_NOTE)
        self.assertIn("INVALID_CONFIG", _rule_ids(bad_schema))

        self.write(
            ".amc/config.json",
            json.dumps(
                {
                    "schema": "amc.config/v1",
                    "invariants": [
                        {
                            "id": "BAD_REGEX",
                            "match_regex": "[",
                            "message": "broken",
                        }
                    ],
                }
            )
            + "\n",
        )
        bad_regex = self.audit("c.md", CLEAN_NOTE)
        self.assertIn("INVALID_CONFIG", _rule_ids(bad_regex))


class AdvisoryWritingTests(AmcMarkdownTestCase):
    SAMPLE = (
        "# Note\n\n"
        "It is important to note that we delve into XYZF and XYZF.\n"
        "The budget is \\$100. The ELBO of the SDE is defined (XYZF).\n"
    )

    def test_advisory_default_silent(self) -> None:
        report = self.audit("scratch.md", self.SAMPLE)
        writing = {rule for rule in _rule_ids(report) if rule.startswith("WRITING_")}
        self.assertEqual(writing, set())

    def test_advisory_emits_warnings_and_respects_allowlist(self) -> None:
        report = self.audit("scratch.md", self.SAMPLE, advisory=True)
        ids = _rule_ids(report)
        self.assertIn("WRITING_THROAT_CLEARING", ids)
        self.assertIn("WRITING_VAGUE_INTENSIFIER", ids)
        self.assertNotIn("WRITING_UNDEFINED_ACRONYM", ids)
        for finding in report.findings:
            if finding.rule_id.startswith("WRITING_"):
                self.assertEqual(finding.severity, "warning")

        undefined = self.audit(
            "undef.md",
            "# Note\n\nThe XYZF residual uses XYZF twice.\n",
            advisory=True,
        )
        self.assertIn("WRITING_UNDEFINED_ACRONYM", _rule_ids(undefined))


class HygieneCliAndLeakTests(AmcMarkdownTestCase):
    def test_secret_redaction_across_rules(self) -> None:
        secret = "supersecret99"
        report = self.audit(
            "secret.md",
            f"# Note\n\npassword = \"{secret}\" and the value is $x\n",
        )
        self.assertTrue(report.findings)
        blob = " ".join(finding.message for finding in report.findings)
        self.assertNotIn(secret, blob)
        self.assertIn("SECRET_ASSIGNED_TOKEN", _rule_ids(report))
        self.assertIn("ODD_DOLLAR", _rule_ids(report))

    def test_crlf_mermaid_and_invalid_utf8(self) -> None:
        crlf_path = self.write_bytes("crlf.md", b"# Note\r\n\r\nBody text.\r\n")
        crlf = audit_file(crlf_path, repo_root=self.root)
        self.assertIn("CRLF", _rule_ids(crlf))

        mermaid = self.audit(
            "mermaid.md",
            "# Note\n\n```mermaid\ngraph TD\nA[Label (info)]\n```\n",
        )
        self.assertIn("MERMAID_UNQUOTED_PAREN", _rule_ids(mermaid))

        bad = self.write_bytes("bad.md", b"# Note\n\n\xff\xfe not utf-8\n")
        utf = audit_file(bad, repo_root=self.root)
        self.assertIn("INVALID_UTF8", _rule_ids(utf))

    def test_init_templates_are_lf_and_lint_clean(self) -> None:
        for tier in ("note", "index", "manuscript", "archive"):
            with self.subTest(tier=tier):
                output = self.root / f"{tier}.md"
                code, _, err = self.run_cli(["init", "--tier", tier, "--output", str(output)])
                self.assertEqual(code, 0, err)
                raw = output.read_bytes()
                self.assertNotIn(b"\r", raw)
                raw.decode("utf-8")
                lint_code, stdout, lint_err = self.run_cli(
                    [
                        "lint",
                        str(output),
                        "--strict",
                        "--json",
                        "--repo-root",
                        str(self.root),
                    ]
                )
                payload = json.loads(stdout)
                self.assertEqual(lint_code, 0, stdout + lint_err)
                self.assertTrue(payload["ok"], payload)

        theory_out = self.root / "theory.md"
        code, _, err = self.run_cli(["init", "--tier", "theory", "--output", str(theory_out)])
        self.assertEqual(code, 0, err)
        self.assertNotIn(b"\r", theory_out.read_bytes())
        lint_code, stdout, lint_err = self.run_cli(
            ["lint", str(theory_out), "--json", "--repo-root", str(self.root)]
        )
        payload = json.loads(stdout)
        self.assertEqual(lint_code, 0, stdout + lint_err)
        self.assertEqual(payload["summary"]["errors"], 0, payload)
        self.assertGreaterEqual(payload["summary"]["warnings"], 1, payload)
        self.assertEqual(payload["summary"]["citation_metadata"], "unchecked (offline)")
        self.assertTrue(any(item["rule_id"] == "CITATION_UNVERIFIED" for item in payload["findings"]))

        self.write_ledger(NIST_LEDGER_RECORD)
        strict_code, strict_out, strict_err = self.run_cli(
            ["lint", str(theory_out), "--strict", "--json", "--repo-root", str(self.root)]
        )
        strict_payload = json.loads(strict_out)
        self.assertEqual(strict_code, 0, strict_out + strict_err)
        self.assertTrue(strict_payload["ok"], strict_payload)
        self.assertEqual(strict_payload["summary"]["errors"], 0, strict_payload)
        self.assertEqual(strict_payload["summary"]["warnings"], 0, strict_payload)
        self.assertEqual(strict_payload["summary"]["citation_metadata"], "ledger-verified (1/1)")

    def test_init_spec_with_temp_module_lints_clean(self) -> None:
        self.write("src/mod.py", "dt = 1.0e-3\n\ndef run_step():\n    return None\n")
        output = self.root / "spec.md"
        code, _, err = self.run_cli(
            [
                "init",
                "--tier",
                "spec",
                "--module",
                "src/mod.py",
                "--callable",
                "run_step",
                "--output",
                str(output),
            ]
        )
        self.assertEqual(code, 0, err)
        self.assertNotIn(b"\r", output.read_bytes())
        lint_code, stdout, lint_err = self.run_cli(
            ["lint", str(output), "--strict", "--json", "--repo-root", str(self.root)]
        )
        payload = json.loads(stdout)
        self.assertEqual(lint_code, 0, stdout + lint_err)
        self.assertTrue(payload["ok"], payload)

    def test_init_config_writes_lf_json(self) -> None:
        output = self.root / ".amc" / "config.json"
        code, _, err = self.run_cli(["init", "--config", "--output", str(output)])
        self.assertEqual(code, 0, err)
        raw = output.read_bytes()
        self.assertNotIn(b"\r", raw)
        payload = json.loads(raw.decode("utf-8"))
        self.assertEqual(payload["schema"], "amc.config/v1")
        self.assertEqual(payload["excludes"], ["docs/references"])
        self.assertEqual(payload["invariants"], [])
        rendered = render_project_config()
        self.assertTrue(rendered.endswith("\n"))
        self.assertNotIn("\r", rendered)

    def test_init_refuses_overwrite_without_force(self) -> None:
        output = self.root / "note.md"
        first, _, _ = self.run_cli(["init", "--tier", "note", "--output", str(output)])
        second, _, err = self.run_cli(["init", "--tier", "note", "--output", str(output)])
        self.assertEqual(first, 0)
        self.assertEqual(second, 2)
        self.assertIn("error:", err)

    def test_doctor_json_ok(self) -> None:
        code, stdout, err = self.run_cli(["doctor", "--json", "--repo-root", str(self.root)])
        self.assertEqual(code, 0, stdout + err)
        payload = json.loads(stdout)
        self.assertTrue(payload["ok"], payload)
        self.assertIn("python", payload)
        self.assertIn("os", payload)
        self.assertIn("stdio", payload)
        self.assertIn("skill_root", payload)
        self.assertIn("config", payload)

    def test_check_markdown_wrapper_matches_lint(self) -> None:
        path = self.write("scratch.md", CLEAN_NOTE)
        lint_code, lint_out, _ = self.run_cli(
            ["lint", str(path), "--json", "--repo-root", str(self.root)]
        )
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            wrap_code = check_markdown.run(
                [str(path), "--json", "--repo-root", str(self.root)]
            )
        wrap_payload = json.loads(stdout.getvalue())
        lint_payload = json.loads(lint_out)
        self.assertEqual(wrap_code, lint_code)
        self.assertEqual(set(wrap_payload), set(lint_payload))
        self.assertEqual(wrap_payload["ok"], lint_payload["ok"])
        self.assertEqual(wrap_payload["summary"], lint_payload["summary"])

    def test_lint_missing_path_exits_two(self) -> None:
        code, _, err = self.run_cli(["lint", str(self.root / "missing.md")])
        self.assertEqual(code, 2)
        self.assertIn("does not exist", err)

    def test_write_lf_and_unknown_tier(self) -> None:
        target = self.root / "nested" / "out.md"
        write_lf(target, "hello\r\nworld\r\n")
        self.assertEqual(target.read_bytes(), b"hello\nworld\n")
        with self.assertRaises(FileExistsError):
            write_lf(target, "again\n")
        with self.assertRaises(ValueError):
            render_template("unknown")

    def test_scripts_have_zero_forbidden_tokens(self) -> None:
        py_files = [
            path
            for base in (SCRIPTS_DIR, REPO_ROOT / "polaris_cli")
            for path in base.rglob("*.py")
            if "__pycache__" not in path.parts
        ]
        self.assertTrue(py_files)
        md_files = sorted(
            path
            for path in REPO_ROOT.rglob("*.md")
            if "__pycache__" not in path.parts and ".git" not in path.parts
        )
        self.assertGreaterEqual(len(md_files), 18)
        for path in [*py_files, *md_files]:
            text = path.read_text(encoding="utf-8")
            for token in FORBIDDEN_SCRIPT_TOKENS:
                self.assertNotIn(token, text, f"{token} leaked into {path}")
        skill_text = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
        readme_text = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        combined = skill_text + "\n" + readme_text
        for token in STEM_POSITIONING_TOKENS:
            self.assertIn(token, combined, f"Missing STEM positioning token {token}")
            self.assertTrue(
                token in skill_text or token in readme_text,
                f"{token} missing from SKILL.md and README.md",
            )

    def test_cross_directory_repo_root_auto_detection(self) -> None:
        (self.root / ".amc").mkdir(parents=True, exist_ok=True)
        (self.root / ".amc" / "config.json").write_text(
            render_project_config(require_docs_tier=True),
            encoding="utf-8",
            newline="\n",
        )
        self.write("src/model.py", "dt = 1.0e-3\n\ndef forward_step(x):\n    return x\n")
        spec_path = self.root / "docs" / "spec.md"
        code_init, _, err_init = self.run_cli(
            [
                "init",
                "--tier",
                "spec",
                "--module",
                "src/model.py",
                "--callable",
                "forward_step",
                "--output",
                str(spec_path),
            ]
        )
        self.assertEqual(code_init, 0, err_init)
        # Invoke without --repo-root from a different CWD; must auto-detect self.root
        code_lint, out_lint, err_lint = self.run_cli(["lint", str(spec_path), "--json", "--strict"])
        self.assertEqual(code_lint, 0, out_lint + err_lint)
        payload = json.loads(out_lint)
        self.assertTrue(payload["ok"], payload)
        self.assertEqual(payload["files"][0]["file"], "docs/spec.md")

    def test_skill_docs_self_lint_strict(self) -> None:
        candidates = sorted(
            path
            for path in REPO_ROOT.rglob("*.md")
            if "__pycache__" not in path.parts
            and ".git" not in path.parts
            and "examples" not in path.parts
        )
        references = SKILL_ROOT / "references"
        self.assertTrue(references.is_dir(), "references/ directory must exist")
        self.assertTrue((references / "domain-fluency.md").is_file())
        self.assertTrue((references / "story-framing.md").is_file())
        self.assertGreaterEqual(len(candidates), 18, f"Expected full POLARIS docs set, got {len(candidates)}")
        for path in candidates:
            self.assertTrue(path.is_file(), f"Missing skill doc: {path}")
            with self.subTest(path=path.relative_to(REPO_ROOT).as_posix()):
                report = audit_file(
                    path,
                    repo_root=REPO_ROOT,
                    tier_override="index",
                    skip_invariants=True,
                )
                self.assertEqual(report.error_count, 0, report.findings)
                self.assertEqual(report.warning_count, 0, report.findings)


class V2CitationGrammarTests(AmcMarkdownTestCase):
    def _audit_refs(self, name: str, body: str, refs: str | None = None):
        refs = refs or DOI_REF_LINE
        return self.audit(name, _manuscript_doc(body + "\n## References\n\n" + refs))

    def test_parenthetical_forms_pass(self) -> None:
        cases = {
            "zh.md": ("见（[Author，et al. 2021](#ref-1)）。\n", '<a id="ref-1"></a>[1] [Author et al., Title, *Journal* (2021), doi:10.1000/xyz](https://doi.org/10.1000/xyz)\n'),
            "zh_ascii_comma.md": ("见（[Author, et al. 2021](#ref-1)）。\n", '<a id="ref-1"></a>[1] [Author et al., Title, *Journal* (2021), doi:10.1000/xyz](https://doi.org/10.1000/xyz)\n'),
            "en.md": ("See ([Author, et al. 2021](#ref-1)).\n", '<a id="ref-1"></a>[1] [Author et al., Title, *Journal* (2021), doi:10.1000/xyz](https://doi.org/10.1000/xyz)\n'),
            "single.md": ("See ([Simmons, 1963](#ref-1)).\n", '<a id="ref-1"></a>[1] [Simmons, Title, *Journal* (1963), doi:10.1000/xyz](https://doi.org/10.1000/xyz)\n'),
            "amp.md": ("See ([Kingma & Ba, 2015](#ref-1)).\n", '<a id="ref-1"></a>[1] [Kingma, Title, *Journal* (2015), doi:10.1000/xyz](https://doi.org/10.1000/xyz)\n'),
            "and.md": ("See ([Kingma and Ba, 2015](#ref-1)).\n", '<a id="ref-1"></a>[1] [Kingma, Title, *Journal* (2015), doi:10.1000/xyz](https://doi.org/10.1000/xyz)\n'),
        }
        for name, (body, refs) in cases.items():
            with self.subTest(name=name):
                report = self._audit_refs(name, body, refs)
                self.assertEqual(report.error_count, 0, report.findings)
                self.assertNotIn("INTEXT_ETAL_STYLE", _rule_ids(report))

        multi = self._audit_refs(
            "multi.md",
            "见（[A，2021](#ref-1); [B，et al. 2022](#ref-2)）。\n",
            (
                '<a id="ref-1"></a>[1] [A, Title, *Journal* (2021), doi:10.1000/xyz](https://doi.org/10.1000/xyz)  \n'
                '<a id="ref-2"></a>[2] [B et al., Title, *Journal* (2022), doi:10.1000/abc](https://doi.org/10.1000/abc)\n'
            ),
        )
        self.assertEqual(multi.error_count, 0, multi.findings)
        self.assertNotIn("INTEXT_ETAL_STYLE", _rule_ids(multi))

    def test_reference_tight_line_breaks_and_fixer(self) -> None:
        ref1 = '<a id="ref-1"></a>[1] [Alpha, A. First Paper, *Journal* **1**, 1–5 (2021), doi:10.1000/aaa](https://doi.org/10.1000/aaa)'
        ref2 = '<a id="ref-2"></a>[2] [Beta, B. Second Paper, *Journal* **2**, 6–10 (2022), doi:10.1000/bbb](https://doi.org/10.1000/bbb)'
        ref3 = '<a id="ref-3"></a>[3] [Gamma, C. Third Paper, *Journal* **3**, 11–15 (2023), doi:10.1000/ccc](https://doi.org/10.1000/ccc)'
        body = "See ([Alpha, 2021](#ref-1); [Beta, 2022](#ref-2); [Gamma, 2023](#ref-3)).\n"

        # 1. Adjacent lines without hard break -> REF_LINE_BREAK_MISSING (error)
        clumped = self._audit_refs("clumped.md", body, f"{ref1}\n{ref2}\n{ref3}\n")
        self.assertEqual(len(_findings_for(clumped, "REF_LINE_BREAK_MISSING")), 2, clumped.findings)
        self.assertTrue(all(f.severity == "error" for f in _findings_for(clumped, "REF_LINE_BREAK_MISSING")))

        # 2. Single trailing space, trailing `\ `, and escaped `\\` are NOT CommonMark hard breaks
        for label, bad_suffix in (("one_space", " "), ("bs_space", "\\ "), ("double_bs", "\\\\")):
            with self.subTest(bad_suffix=label):
                bad = self._audit_refs(
                    f"bad_{label}.md",
                    "See ([Alpha, 2021](#ref-1); [Beta, 2022](#ref-2)).\n",
                    f"{ref1}{bad_suffix}\n{ref2}\n",
                )
                self.assertTrue(
                    _findings_for(bad, "REF_LINE_BREAK_MISSING") or _findings_for(bad, "REF_FORMAT_INVALID"),
                    bad.findings,
                )

        # 3. Blank line(s) between consecutive refs -> REF_BLANK_LINE_GAP (error)
        loose = self._audit_refs("loose.md", body, f"{ref1}\n\n{ref2}\n\n\n{ref3}\n")
        self.assertEqual(len(_findings_for(loose, "REF_BLANK_LINE_GAP")), 2, loose.findings)
        self.assertTrue(all(f.severity == "error" for f in _findings_for(loose, "REF_BLANK_LINE_GAP")))

        # 4. Valid hard break styles: two trailing spaces, trailing backslash, and <br> / <br />
        for label, suffix in (("two_spaces", "  "), ("backslash", "\\"), ("br", "<br>"), ("br_self", "<br />")):
            with self.subTest(valid_suffix=label):
                doc_rel = f"valid_{label}.md"
                valid_rep = self._audit_refs(
                    doc_rel,
                    body,
                    f"{ref1}{suffix}\n{ref2}{suffix}\n{ref3}\n",
                )
                self.assertEqual(valid_rep.error_count, 0, valid_rep.findings)
                # export-bib must also parse every entry cleanly without URL pollution.
                bib_code, bib_out, bib_err = self.run_cli(
                    ["export-bib", str(self.root / doc_rel), "--repo-root", str(self.root)]
                )
                self.assertEqual(bib_code, 0, bib_out + bib_err)
                self.assertEqual(bib_out.count("@article"), 3, bib_out)
                self.assertIn("https://doi.org/10.1000/aaa", bib_out)
                self.assertNotIn("<br", bib_out)
                self.assertNotIn("aaa\\", bib_out)

        # 5. Non-blank structural subheading between ref groups does NOT false-positive REF_BLANK_LINE_GAP
        grouped = self._audit_refs(
            "grouped.md",
            "See ([Alpha, 2021](#ref-1); [Beta, 2022](#ref-2)).\n",
            f"{ref1}\n\n### Additional Sources\n\n{ref2}\n",
        )
        self.assertNotIn("REF_BLANK_LINE_GAP", _rule_ids(grouped))
        self.assertNotIn("REF_LINE_BREAK_MISSING", _rule_ids(grouped))

        # 6. `polaris fix --write` collapses blank-line gaps, adds `  ` on non-final lines, and is idempotent
        fix_path = self.write(
            "fix_refs.md",
            _manuscript_doc(
                body
                + "\n## 参考文献\n\n"
                + f"{ref1}\n\n{ref2}\n{ref3}\n"
            ),
        )
        fix_code, fix_out, fix_err = self.run_cli(["fix", str(fix_path), "--write", "--json"])
        self.assertEqual(fix_code, 0, fix_out + fix_err)
        fix_payload = json.loads(fix_out)["files"][0]
        self.assertTrue(fix_payload["changed"])
        change_ids = {item["rule_id"] for item in fix_payload["changes"]}
        self.assertIn("REF_BLANK_LINE_GAP", change_ids)
        self.assertIn("REF_LINE_BREAK_MISSING", change_ids)

        fixed_text = fix_path.read_text(encoding="utf-8")
        self.assertIn(f"{ref1}  \n{ref2}  \n{ref3}\n\n```amc-spec", fixed_text)

        fixed_report = audit_file(fix_path, repo_root=self.root)
        self.assertEqual(fixed_report.error_count, 0, fixed_report.findings)

        # Idempotent second run
        fix2_code, fix2_out, fix2_err = self.run_cli(["fix", str(fix_path), "--write", "--json"])
        self.assertEqual(fix2_code, 0, fix2_out + fix2_err)
        self.assertFalse(json.loads(fix2_out)["files"][0]["changed"])

        # Preserves existing CommonMark trailing backslash without adding duplicate spaces
        bs_path = self.write(
            "keep_bs.md",
            _manuscript_doc(
                "See ([Alpha, 2021](#ref-1); [Beta, 2022](#ref-2)).\n\n## References\n\n"
                + f"{ref1}\\\n{ref2}\n"
            ),
        )
        bs_code, bs_out, bs_err = self.run_cli(["fix", str(bs_path), "--write", "--json"])
        self.assertEqual(bs_code, 0, bs_out + bs_err)
        self.assertFalse(json.loads(bs_out)["files"][0]["changed"])

    def test_bare_jump_requires_parentheses(self) -> None:
        report = self._audit_refs("bare.md", "See [Author, 2021](#ref-1).\n")
        self.assertIn("INTEXT_PAREN_REQUIRED", _rule_ids(report))

    def test_forbidden_multi_ref_separators(self) -> None:
        refs = (
            '<a id="ref-1"></a>[1] [A, Title, *Journal* (2021), doi:10.1000/xyz](https://doi.org/10.1000/xyz)\n'
            '<a id="ref-2"></a>[2] [B, Title, *Journal* (2022), doi:10.1000/abc](https://doi.org/10.1000/abc)\n'
        )
        for name, body in (
            ("comma.md", "See ([A, 2021](#ref-1), [B, 2022](#ref-2)).\n"),
            ("ideo.md", "见（[A, 2021](#ref-1)、[B, 2022](#ref-2)）。\n"),
            ("fullwidth.md", "见（[A, 2021](#ref-1)；[B, 2022](#ref-2)）。\n"),
        ):
            with self.subTest(name=name):
                report = self._audit_refs(name, body, refs)
                self.assertIn("INTEXT_SEPARATOR", _rule_ids(report))

    def test_author_year_and_form_mismatches(self) -> None:
        author = self._audit_refs("author.md", "See ([Simmons, 2021](#ref-1)).\n")
        year = self._audit_refs("year.md", "See ([Author, 2020](#ref-1)).\n")
        form = self._audit_refs("form.md", "See ([2021, 2021](#ref-1)).\n")
        self.assertIn("INTEXT_AUTHOR_MISMATCH", _rule_ids(author))
        self.assertIn("INTEXT_YEAR_MISMATCH", _rule_ids(year))
        self.assertIn("INTEXT_AUTHOR_FORM", _rule_ids(form))

    def test_names_match_precision(self) -> None:
        self.assertTrue(names_match("Perdew", "Perdew, J. P."))
        self.assertTrue(names_match("Perdew", "J. P. Perdew"))
        self.assertFalse(names_match("Ho", "Hoffman"))
        self.assertFalse(names_match("Li", "Lin"))

    def test_placeholder_and_insecure_http(self) -> None:
        placeholders = (
            ("todo.md", '<a id="ref-1"></a>[1] [Author, TODO title, *Journal* (2021)](https://docs.python.org/3/)\n'),
            ("xxxx.md", '<a id="ref-1"></a>[1] [Author, XXXX title, *Journal* (2021)](https://docs.python.org/3/)\n'),
            ("doi0.md", '<a id="ref-1"></a>[1] [Author, Title, *Journal* (2021), doi:10.0000/xyz](https://doi.org/10.0000/xyz)\n'),
            ("arxiv0.md", '<a id="ref-1"></a>[1] [Author, Title, *Journal* (2021), arXiv:0000.00000](https://arxiv.org/abs/0000.00000)\n'),
            ("example.md", '<a id="ref-1"></a>[1] [Author, Title, *Journal* (2021)](https://example.com/paper)\n'),
        )
        for name, refs in placeholders:
            with self.subTest(name=name):
                report = self._audit_refs(name, "See ([Author, 2021](#ref-1)).\n", refs)
                self.assertIn("REF_PLACEHOLDER_ID", _rule_ids(report))

        real_doi = self._audit_refs("realdoi.md", "See ([Author, 2021](#ref-1)).\n")
        self.assertNotIn("REF_PLACEHOLDER_ID", _rule_ids(real_doi))

        insecure = self._audit_refs(
            "http.md",
            "See ([Author, 2021](#ref-1)).\n",
            '<a id="ref-1"></a>[1] [Author, Title, *Journal* (2021)](http://docs.python.org/3/)\n',
        )
        self.assertIn("REF_HTTP_INSECURE", _rule_ids(insecure))

    def test_ieee_semiconductor_venue_cues(self) -> None:
        self.write_dt_module("src/model.py", "def forward_step():\n    return None\n")
        for cue in ("IEDM 2024", "ISSCC 2025", "IEEE TED 2023", "Nat. Electron. 2024"):
            with self.subTest(cue=cue):
                report = self.audit(
                    f"{cue.replace(' ', '_').replace('.', '')}.md",
                    _spec_doc(
                        _spec_contract(module_path="src/model.py", callables=["forward_step"]),
                        f"The device result was reported at {cue}.\n",
                    ),
                )
                self.assertIn("CITATION_DEBT", _rule_ids(report))


class V2LedgerAndClaimAuditTests(AmcMarkdownTestCase):
    def _doi_record(self, **overrides) -> dict:
        record = {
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
        record.update(overrides)
        return record

    def test_ledger_match_mismatch_retracted_stale_and_published_doi(self) -> None:
        path = self.write("paper.md", _doi_manuscript())
        self.write_ledger(self._doi_record())
        matched = audit_file(path, repo_root=self.root)
        self.assertEqual(matched.error_count, 0, matched.findings)
        self.assertEqual(matched.warning_count, 0, matched.findings)
        self.assertEqual(matched.citation_metadata_status, "ledger-verified (1/1)")

        self.write_ledger(self._doi_record(year=1999))
        mismatch = audit_file(path, repo_root=self.root)
        self.assertIn("CITATION_METADATA_MISMATCH", _rule_ids(mismatch))

        self.write_ledger(self._doi_record(retracted=True))
        retracted = audit_file(path, repo_root=self.root)
        self.assertIn("CITATION_RETRACTED", _rule_ids(retracted))

        stale = dict(self._doi_record())
        stale["verified_at"] = _stale_verified_at()
        self.write(".amc/citations.json", json.dumps({"schema": "amc.citations/v1", "records": [stale]}, indent=2) + "\n")
        stale_report = audit_file(path, repo_root=self.root)
        self.assertIn("REF_CACHE_STALE", _rule_ids(stale_report))

        arxiv_doc = self.write(
            "arxiv.md",
            _manuscript_doc(
                "See ([Song, et al. 2021](#ref-1)).\n\n## References\n\n"
                '<a id="ref-1"></a>[1] [Song et al., Score-Based Generative Modeling through Stochastic Differential Equations, *ICLR* (2021), arXiv:2011.13456](https://arxiv.org/abs/2011.13456)\n'
            ),
        )
        published = dict(SONG_LEDGER_RECORD)
        published["published_doi"] = "10.1000/xyz"
        self.write_ledger(published)
        published_report = audit_file(arxiv_doc, repo_root=self.root)
        self.assertIn("CITATION_PUBLISHED_DOI_AVAILABLE", _rule_ids(published_report))

        self.write(".amc/citations.json", "{not json\n")
        malformed = audit_file(path, repo_root=self.root)
        self.assertIn("INVALID_CITATION_LEDGER", _rule_ids(malformed))

    def test_require_verified_citations_cli_and_config(self) -> None:
        path = self.write("paper.md", _doi_manuscript())
        default_code, default_out, _ = self.run_cli(
            ["lint", str(path), "--json", "--repo-root", str(self.root)]
        )
        default_payload = json.loads(default_out)
        self.assertEqual(default_code, 0, default_out)
        unverified = [item for item in default_payload["findings"] if item["rule_id"] == "CITATION_UNVERIFIED"]
        self.assertTrue(unverified)
        self.assertEqual(unverified[0]["severity"], "warning")

        req_code, req_out, _ = self.run_cli(
            [
                "lint",
                str(path),
                "--json",
                "--repo-root",
                str(self.root),
                "--require-verified-citations",
            ]
        )
        req_payload = json.loads(req_out)
        self.assertEqual(req_code, 1, req_out)
        req_hits = [item for item in req_payload["findings"] if item["rule_id"] == "CITATION_UNVERIFIED"]
        self.assertTrue(req_hits)
        self.assertEqual(req_hits[0]["severity"], "error")

        self.write(
            ".amc/config.json",
            json.dumps({"schema": "amc.config/v1", "require_verified_citations": True}) + "\n",
        )
        cfg_report = audit_file(path, repo_root=self.root)
        self.assertEqual(_findings_for(cfg_report, "CITATION_UNVERIFIED")[0].severity, "error")

    def test_lint_outputs_always_report_citation_metadata(self) -> None:
        path = self.write("scratch.md", CLEAN_NOTE)
        human_code, human_out, _ = self.run_cli(["lint", str(path), "--repo-root", str(self.root)])
        json_code, json_out, _ = self.run_cli(["lint", str(path), "--json", "--repo-root", str(self.root)])
        self.assertEqual(human_code, 0, human_out)
        self.assertEqual(json_code, 0, json_out)
        self.assertIn("citation_metadata:", human_out)
        payload = json.loads(json_out)
        self.assertIn("citation_metadata", payload["summary"])

        paper = self.write("paper.md", _doi_manuscript())
        paper_code, paper_out, _ = self.run_cli(["lint", str(paper), "--repo-root", str(self.root)])
        self.assertEqual(paper_code, 0, paper_out)
        self.assertIn("citation_metadata: unchecked (offline)", paper_out)

    def test_claim_audit_is_opt_in(self) -> None:
        path = self.write("paper.md", _doi_manuscript())
        self.write_ledger(self._doi_record())
        default = audit_file(path, repo_root=self.root)
        strict_code, strict_out, _ = self.run_cli(
            ["lint", str(path), "--strict", "--json", "--repo-root", str(self.root)]
        )
        self.assertNotIn("CLAIM_AUDIT_MISSING", _rule_ids(default))
        self.assertEqual(strict_code, 0, strict_out)

        required = audit_file(path, repo_root=self.root, require_claim_audit=True)
        self.assertIn("CLAIM_AUDIT_MISSING", _rule_ids(required))

        cli_code, cli_out, _ = self.run_cli(
            [
                "lint",
                str(path),
                "--json",
                "--repo-root",
                str(self.root),
                "--require-claim-audit",
            ]
        )
        cli_payload = json.loads(cli_out)
        self.assertEqual(cli_code, 1, cli_out)
        self.assertTrue(any(item["rule_id"] == "CLAIM_AUDIT_MISSING" for item in cli_payload["findings"]))

        self.write(
            ".amc/config.json",
            json.dumps({"schema": "amc.config/v1", "require_claim_audit": True}) + "\n",
        )
        via_config = audit_file(path, repo_root=self.root)
        self.assertIn("CLAIM_AUDIT_MISSING", _rule_ids(via_config))

        covered = self.write(
            "paper.md",
            _doi_manuscript(
                "See ([Author, 2021](#ref-1)).\n\n"
                "## Claim Audit\n\n"
                "| Ref | Verdict | Locator |\n"
                "| --- | --- | --- |\n"
                "| 1 | supported | abstract |\n"
            ),
        )
        passing = audit_file(covered, repo_root=self.root, require_claim_audit=True)
        self.assertNotIn("CLAIM_AUDIT_MISSING", _rule_ids(passing))
        self.assertEqual(passing.error_count, 0, passing.findings)


class V2OfflineVerifierFormatterFixerTests(AmcMarkdownTestCase):
    def test_lint_is_socket_isolated_and_does_not_load_verifier(self) -> None:
        path = self.write("scratch.md", CLEAN_NOTE)
        original = socket.create_connection
        sys.modules.pop("amc_mdspec.verify_citations", None)

        def _boom(*_args, **_kwargs):
            raise AssertionError("lint must not open a network socket")

        socket.create_connection = _boom  # type: ignore[assignment]
        try:
            code, stdout, stderr = self.run_cli(
                ["lint", str(path), "--json", "--repo-root", str(self.root)]
            )
        finally:
            socket.create_connection = original
        self.assertEqual(code, 0, stdout + stderr)
        payload = json.loads(stdout)
        self.assertTrue(payload["ok"], payload)
        self.assertNotIn("amc_mdspec.verify_citations", sys.modules)

    def _crossref_bytes(self, *, year: int = 2021, family: str = "Author", title: str = "Title of the work", retracted: bool = False) -> bytes:
        message = {
            "title": [title],
            "author": [{"family": family, "given": "A."}],
            "issued": {"date-parts": [[year]]},
            "container-title": ["Journal"],
            "short-container-title": ["J."],
            "volume": "1",
            "page": "1-2",
        }
        if retracted:
            message["update-to"] = [{"type": "retraction"}]
        return json.dumps({"message": message}).encode("utf-8")

    def _openalex_bytes(self, *, year: int = 2021, family: str = "Author", title: str = "Title of the work", retracted: bool = False) -> bytes:
        payload = {
            "title": title,
            "display_name": title,
            "publication_year": year,
            "is_retracted": retracted,
            "authorships": [{"author": {"display_name": f"A. {family}"}}],
            "primary_location": {"source": {"display_name": "Journal"}},
        }
        return json.dumps(payload).encode("utf-8")

    def test_mocked_verify_document_citations(self) -> None:
        from amc_mdspec.verify_citations import verify_document_citations

        paper = self.write("paper.md", _doi_manuscript())
        requested: list[str] = []

        def http_get(url: str, **_kwargs):
            requested.append(url)
            self.assertNotIn("?search=", url)
            if "api.crossref.org" in url:
                return self._crossref_bytes()
            if "api.openalex.org" in url:
                return self._openalex_bytes()
            raise AssertionError(f"unexpected URL {url}")

        result = verify_document_citations(
            paper,
            repo_root=self.root,
            online=True,
            write_ledger=True,
            http_get=http_get,
        )
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["results"][0]["status"], "ok")
        self.assertTrue(any("api.crossref.org" in url for url in requested))
        self.assertTrue(any("api.openalex.org" in url for url in requested))
        self.assertTrue((self.root / ".amc" / "citations.json").is_file())

        requested.clear()

        def http_get_fallback(url: str, **_kwargs):
            requested.append(url)
            self.assertNotIn("?search=", url)
            if "api.crossref.org" in url:
                raise HTTPError(url, 404, "Not Found", hdrs=None, fp=io.BytesIO())
            if "api.openalex.org" in url:
                return self._openalex_bytes()
            raise AssertionError(f"unexpected URL {url}")

        fallback = verify_document_citations(
            paper,
            repo_root=self.root,
            online=True,
            write_ledger=False,
            http_get=http_get_fallback,
        )
        self.assertEqual(fallback["results"][0]["status"], "ok")

        def http_get_retracted(url: str, **_kwargs):
            if "api.crossref.org" in url:
                return self._crossref_bytes(retracted=True)
            if "api.openalex.org" in url:
                return self._openalex_bytes(retracted=True)
            raise AssertionError(url)

        retracted = verify_document_citations(
            paper,
            repo_root=self.root,
            online=True,
            write_ledger=False,
            http_get=http_get_retracted,
        )
        self.assertEqual(retracted["results"][0]["status"], "retracted")

        def http_get_mismatch(url: str, **_kwargs):
            if "api.crossref.org" in url:
                return self._crossref_bytes(year=1999, family="Other", title="Unrelated title about widgets")
            if "api.openalex.org" in url:
                return self._openalex_bytes(year=1999, family="Other", title="Unrelated title about widgets")
            raise AssertionError(url)

        mismatch = verify_document_citations(
            paper,
            repo_root=self.root,
            online=True,
            write_ledger=False,
            http_get=http_get_mismatch,
        )
        self.assertEqual(mismatch["results"][0]["status"], "mismatch")

        arxiv_doc = self.write(
            "arxiv.md",
            _manuscript_doc(
                "See ([Song, et al. 2021](#ref-1)).\n\n## References\n\n"
                '<a id="ref-1"></a>[1] [Song et al., Score-Based Generative Modeling, *ICLR* (2021), arXiv:2011.13456](https://arxiv.org/abs/2011.13456)\n'
            ),
        )
        atom = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
  <entry>
    <title>Score-Based Generative Modeling</title>
    <author><name>Yang Song</name></author>
    <published>2021-11-26T00:00:00Z</published>
    <arxiv:doi>10.1000/xyz</arxiv:doi>
  </entry>
</feed>
"""

        def http_get_arxiv(url: str, **_kwargs):
            self.assertIn("export.arxiv.org", url)
            return atom.encode("utf-8")

        arxiv_result = verify_document_citations(
            arxiv_doc,
            repo_root=self.root,
            online=True,
            write_ledger=True,
            http_get=http_get_arxiv,
        )
        self.assertEqual(arxiv_result["results"][0]["remote"]["published_doi"], "10.1000/xyz")
        self.assertIn("published_doi_available", arxiv_result["results"][0]["issues"])

        url_doc = self.write(
            "url.md",
            _manuscript_doc(
                "See ([Python, 2024](#ref-1)).\n\n## References\n\n"
                '<a id="ref-1"></a>[1] [Python Software Foundation, Python 3 Documentation (2024)](https://docs.python.org/3/)\n'
            ),
        )

        def probe(status: int):
            def http_request(url: str, **_kwargs):
                return status, {}

            return verify_document_citations(
                url_doc,
                repo_root=self.root,
                online=True,
                write_ledger=False,
                http_request=http_request,
            )

        self.assertEqual(probe(200)["results"][0]["status"], "ok")
        self.assertEqual(probe(404)["results"][0]["status"], "error")
        self.assertEqual(probe(403)["results"][0]["status"], "error")
        self.assertEqual(probe(403)["results"][0]["issues"], ["paywall_or_blocked"])

        ledger_path = self.root / ".amc" / "citations.json"
        if ledger_path.exists():
            ledger_path.unlink()

        def http_get_fail(url: str, **_kwargs):
            raise URLError("offline mock")

        failed = verify_document_citations(
            paper,
            repo_root=self.root,
            online=True,
            write_ledger=True,
            http_get=http_get_fail,
        )
        self.assertFalse(failed["ok"])
        self.assertEqual(failed["results"][0]["status"], "error")
        self.assertFalse(ledger_path.exists())

    def test_cite_format_cli_and_round_trip(self) -> None:
        record = {
            "id": "doi:10.1000/xyz",
            "doi": "10.1000/xyz",
            "arxiv": None,
            "url": "https://doi.org/10.1000/xyz",
            "title": "Title of the work",
            "first_author": "Author",
            "authors": ["Author, A."],
            "year": 2021,
            "venue": "Journal",
            "volume": "1",
            "pages": "1-2",
            "retracted": False,
            "published_doi": None,
            "source": "manual",
            "aliases": [],
            "claims": [],
        }
        self.write_ledger(record)
        zh_code, zh_out, zh_err = self.run_cli(
            ["cite-format", "--id", "10.1000/xyz", "--lang", "zh", "--repo-root", str(self.root)]
        )
        en_code, en_out, en_err = self.run_cli(
            ["cite-format", "--id", "10.1000/xyz", "--lang", "en", "--repo-root", str(self.root)]
        )
        sup_code, sup_out, sup_err = self.run_cli(
            [
                "cite-format",
                "--id",
                "10.1000/xyz",
                "--lang",
                "zh",
                "--superscript",
                "--repo-root",
                str(self.root),
            ]
        )
        self.assertEqual(zh_code, 0, zh_out + zh_err)
        self.assertEqual(en_code, 0, en_out + en_err)
        self.assertEqual(sup_code, 2, sup_out + sup_err)
        self.assertIn("（[Author，2021](#ref-1)）", zh_out)
        self.assertIn("([Author, 2021](#ref-1))", en_out)
        self.assertIn("forbidden", sup_err.lower())

        arxiv_record = dict(SONG_LEDGER_RECORD)
        self.write_ledger(arxiv_record)
        legacy_code, legacy_out, legacy_err = self.run_cli(
            [
                "cite-format",
                "--id",
                "https://arxiv.org/abs/2011.13456",
                "--lang",
                "en",
                "--repo-root",
                str(self.root),
            ]
        )
        self.assertEqual(legacy_code, 0, legacy_out + legacy_err)

        unknown_code, _, unknown_err = self.run_cli(
            ["cite-format", "--id", "10.9999/missing", "--repo-root", str(self.root)]
        )
        self.assertEqual(unknown_code, 2)
        self.assertIn("error:", unknown_err)

        self.write_ledger(record)
        fmt_code, fmt_out, fmt_err = self.run_cli(
            ["cite-format", "--id", "10.1000/xyz", "--lang", "en", "--json", "--repo-root", str(self.root)]
        )
        self.assertEqual(fmt_code, 0, fmt_out + fmt_err)
        formatted = json.loads(fmt_out)
        page = self.write(
            "roundtrip.md",
            _manuscript_doc(
                f"See {formatted['intext']}.\n\n## References\n\n{formatted['reference_line']}\n"
            ),
        )
        report = audit_file(page, repo_root=self.root)
        self.assertEqual(report.error_count, 0, report.findings)

    def test_export_bib_cli(self) -> None:
        paper = self.write("paper.md", _doi_manuscript())
        stdout_code, stdout_out, stdout_err = self.run_cli(
            ["export-bib", str(paper), "--repo-root", str(self.root)]
        )
        self.assertEqual(stdout_code, 0, stdout_out + stdout_err)
        self.assertIn("@", stdout_out)
        self.assertTrue(stdout_out.endswith("\n"))
        self.assertNotIn("\r", stdout_out)

        out_path = self.root / "refs.bib"
        file_code, _, file_err = self.run_cli(
            ["export-bib", str(paper), "--output", str(out_path), "--repo-root", str(self.root)]
        )
        self.assertEqual(file_code, 0, file_err)
        raw = out_path.read_bytes()
        self.assertNotIn(b"\r", raw)
        raw.decode("utf-8")

        self.write_ledger(
            {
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
                "source": "manual",
                "aliases": [],
                "claims": [],
            }
        )
        ledger_code, ledger_out, ledger_err = self.run_cli(
            ["export-bib", str(paper), "--repo-root", str(self.root)]
        )
        self.assertEqual(ledger_code, 0, ledger_out + ledger_err)
        self.assertIn("Title of the work", ledger_out)

    def test_fix_cli_dry_run_write_and_style_refs(self) -> None:
        original = (
            "# Note\r\n"
            "\r\n"
            "The length is $1\\,\\mathrm{\\AA}$.\r\n"
            "The trace is $\\Tr(A)$.\r\n"
            "The derivative is $f'$.\r\n"
            "Keep `$\\\\Tr(A)$` and `$f'$` untouched.\r\n"
            "The range is \\$100 to \\$200.\r\n"
            "See doi:10.1000/xyz for the record.\r\n"
            "\r\n"
            "```python\r\n"
            "value = '\\\\Tr'\r\n"
            "```\r\n"
            "\r\n"
            "```mermaid\r\n"
            "flowchart LR\r\n"
            "n1[Model (v2)] --> n2[Gate]\r\n"
            "```\r\n"
            "\r\n"
            "Body range 1-2 stays hyphenated.\r\n"
            "\r\n"
            "## References\r\n"
            "\r\n"
            '<a id="ref-1"></a>[1] [Author, Title, *Journal* **1**, 1-2 (2021)](https://docs.python.org/3/)\r\n'
        )
        path = self.write_bytes("fixme.md", original.encode("utf-8"))
        dry_code, dry_out, dry_err = self.run_cli(["fix", str(path), "--dry-run"])
        self.assertEqual(dry_code, 0, dry_out + dry_err)
        self.assertEqual(path.read_bytes(), original.encode("utf-8"))

        write_code, write_out, write_err = self.run_cli(["fix", str(path), "--write"])
        self.assertEqual(write_code, 0, write_out + write_err)
        repaired = path.read_text(encoding="utf-8")
        self.assertNotIn("\r", repaired)
        self.assertIn(r"\text{\AA}", repaired)
        self.assertIn(r"\operatorname{Tr}", repaired)
        self.assertIn(r"f^{\prime}", repaired)
        self.assertIn('n1["Model (v2)"]', repaired)
        self.assertIn("`$\\\\Tr(A)$`", repaired)
        self.assertIn("`$f'$`", repaired)
        self.assertIn(r"\$100 to \$200", repaired)
        self.assertIn("doi:10.1000/xyz", repaired)
        self.assertIn("value = '\\\\Tr'", repaired)
        self.assertIn("Body range 1-2 stays hyphenated.", repaired)
        self.assertIn("1-2 (2021)", repaired)

        style_code, style_out, style_err = self.run_cli(["fix", str(path), "--write", "--style-refs"])
        self.assertEqual(style_code, 0, style_out + style_err)
        styled = path.read_text(encoding="utf-8")
        self.assertIn("1–2 (2021)", styled)
        self.assertIn("Body range 1-2 stays hyphenated.", styled)


class V2KatexAndCrossStackTests(AmcMarkdownTestCase):
    def test_array_environment_and_broken_eq_ref(self) -> None:
        array_ok = self.audit(
            "array.md",
            "# Note\n\n$$\n\\begin{array}{cc}\nI_{D} & V_{GS} \\\\\ng_{m} & r_{o}\n\\end{array}\n$$\n\nDone.\n",
        )
        self.assertEqual(array_ok.error_count, 0, array_ok.findings)
        self.assertNotIn("DISALLOWED_ENV", _rule_ids(array_ok))

        tagged = (
            "# Note\n\n"
            "See Eq. (2) for the broken jump and Eq. (1) for the matching jump.\n\n"
            "$$\n"
            "x = 1 \\tag{1}\n"
            "$$\n\n"
            "Done.\n"
        )
        broken = self.audit("eq_broken.md", tagged)
        self.assertIn("BROKEN_EQ_REF", _rule_ids(broken))

        matching = self.audit(
            "eq_ok.md",
            "# Note\n\nSee Eq. (1) for the identity.\n\n$$\nx = 1 \\tag{1}\n$$\n\nDone.\n",
        )
        self.assertNotIn("BROKEN_EQ_REF", _rule_ids(matching))
        self.assertEqual(matching.error_count, 0, matching.findings)

        untagged = self.audit("eq_skip.md", "# Note\n\nSee Eq. (2) without any local tag.\n")
        self.assertNotIn("BROKEN_EQ_REF", _rule_ids(untagged))

        external_cite = self.audit(
            "eq_ext.md",
            _manuscript_doc(
                "See Eq. (3) of ([Author, 2021](#ref-1)) and Eq. (3) in Author et al.\n\n"
                "$$\n"
                "x = 1 \\tag{1}\n"
                "$$\n\n"
                "## References\n\n" + DOI_REF_LINE
            ),
        )
        self.assertNotIn("BROKEN_EQ_REF", _rule_ids(external_cite))

    def test_python_import_alias_and_symbol_drift(self) -> None:
        self.write(
            "src/alias.py",
            "import math as m\nDT = 0.001\n\ndef run_step():\n    return m.pi\n",
        )
        alias_ok = self.audit(
            "alias.md",
            _spec_doc(_spec_contract(module_path="src/alias.py", callables=["m", "run_step"]), "The alias binds.\n"),
        )
        self.assertEqual(alias_ok.error_count, 0, alias_ok.findings)

        self.write("src/drift.py", "DT = 0.002\n\ndef run_step():\n    return None\n")
        numeric = self.audit(
            "drift.md",
            _spec_doc(_spec_contract(module_path="src/drift.py", callables=["run_step"]), "The step uses DT.\n"),
        )
        hits = _findings_for(numeric, "CONTRACT_SYMBOL_DRIFT")
        self.assertTrue(hits)
        self.assertEqual(hits[0].severity, "error")

        self.write("src/cls.py", "DT = 0.001\n\nclass ScoreNet:\n    def forward(self):\n        return None\n")
        missing_member = self.audit(
            "cls.md",
            _spec_doc(
                _spec_contract(
                    module_path="src/cls.py",
                    callables=["ScoreNet.forward"],
                    extra={"symbols": [{"name": "k", "value": "1", "unit": "1", "code": "ScoreNet.MISSING"}]},
                ),
                "The class binds.\n",
            ),
        )
        member_hits = _findings_for(missing_member, "CONTRACT_SYMBOL_DRIFT")
        self.assertTrue(member_hits)
        self.assertEqual(member_hits[0].severity, "error")

        skipped = self.audit(
            "skip.md",
            _spec_doc(
                _spec_contract(
                    module_path="src/cls.py",
                    callables=["ScoreNet.forward"],
                    extra={"symbols": [{"name": "k", "value": "1", "unit": "J/K", "code": "scipy.constants.k"}]},
                ),
                "The class binds.\n",
            ),
        )
        self.assertNotIn("CONTRACT_SYMBOL_DRIFT", _rule_ids(skipped))

        self.write("src/bare.py", "DT = 0.001\n\ndef run_step():\n    return None\n")
        bare = self.audit(
            "bare.md",
            _spec_doc(
                _spec_contract(
                    module_path="src/bare.py",
                    callables=["run_step"],
                    extra={"symbols": [{"name": "alpha", "value": "1", "unit": "1", "code": "ALPHA"}]},
                ),
                "The bare identifier is unbound.\n",
            ),
        )
        bare_hits = _findings_for(bare, "CONTRACT_SYMBOL_DRIFT")
        self.assertTrue(bare_hits)
        self.assertEqual(bare_hits[0].severity, "warning")

    def test_signs_entry_and_empty_signs_warning(self) -> None:
        self.write_dt_module("src/mod.py", "TIME_SIGN = 1\n\ndef run_step():\n    return None\n")
        bad_sign = self.audit(
            "sign_bad.md",
            _spec_doc(
                _spec_contract(
                    module_path="src/mod.py",
                    callables=["run_step"],
                    extra={"signs": [{"name": "forward_time"}]},
                ),
                "The update proceeds.\n",
            ),
        )
        self.assertIn("SPEC_FIELD_MISSING", _rule_ids(bad_sign))

        empty = self.audit(
            "sign_empty.md",
            _spec_doc(
                _spec_contract(
                    module_path="src/mod.py",
                    callables=["run_step"],
                    extra={"signs": []},
                ),
                "The sign convention is recorded only in prose.\n",
            ),
        )
        self.assertIn("SPEC_SIGNS_EMPTY", _rule_ids(empty))

    def test_acceptance_test_path_checks(self) -> None:
        self.write_dt_module("src/mod.py", "def run_step():\n    return None\n")
        self.write("tests/ok.py", "def test_a():\n    return None\n")
        for test_value in (
            "tests/ok.py::test_a",
            "pytest tests/ok.py::test_a",
            "python -m unittest",
        ):
            with self.subTest(test=test_value):
                report = self.audit(
                    "acc.md",
                    _spec_doc(
                        _spec_contract(
                            module_path="src/mod.py",
                            callables=["run_step"],
                            extra={"acceptance": [{"id": "gate", "criterion": "The test exists.", "test": test_value}]},
                        ),
                        "The gate is named.\n",
                    ),
                )
                self.assertNotIn("CONTRACT_MISSING_TEST", _rule_ids(report))
                self.assertEqual(report.error_count, 0, report.findings)

        missing = self.audit(
            "acc_missing.md",
            _spec_doc(
                _spec_contract(
                    module_path="src/mod.py",
                    callables=["run_step"],
                    extra={"acceptance": [{"id": "gate", "criterion": "The test exists.", "test": "tests/nope.py"}]},
                ),
                "The gate is named.\n",
            ),
        )
        self.assertIn("CONTRACT_MISSING_TEST", _rule_ids(missing))

    def test_cross_stack_comment_stripped_extractors(self) -> None:
        cases = (
            (
                "rtl/mac.sv",
                "module mac_unit;\nendmodule\nfunction integer add1;\nendfunction\ntask reset_state;\nendtask\n",
                ["mac_unit", "add1", "reset_state"],
                "// module hidden_mod;\n",
                "hidden_mod",
            ),
            (
                "rtl/alu.vhd",
                "entity alu is\nend alu;\n",
                ["alu"],
                "-- entity hidden_ent is\n",
                "hidden_ent",
            ),
            (
                "netlists/inv.sp",
                ".subckt inv in out\n.ends\n.model nmos nmos\n",
                ["inv", "nmos"],
                "* .subckt hidden_sub\n",
                "hidden_sub",
            ),
            (
                "flows/run.tcl",
                "proc run_flow {} { return 0 }\n",
                ["run_flow"],
                "# proc hidden_proc {} { return 0 }\n",
                "hidden_proc",
            ),
            (
                "kernels/score.cu",
                "__global__ void launch_score(float* x) { }\n",
                ["launch_score"],
                "/* void hidden_kernel() {} */\n// void also_hidden() {}\n",
                "hidden_kernel",
            ),
        )
        for path, source, callables, comment_prefix, hidden in cases:
            with self.subTest(path=path):
                self.write(path, "DT 0.001\n" + source if path.endswith(".sp") else source + "\n#define DT 0.001\n")
                if path.endswith(".sp"):
                    self.write(path, ".param DT 0.001\n" + source)
                elif path.endswith(".tcl"):
                    self.write(path, "set DT 0.001\n" + source)
                elif path.endswith(".vhd"):
                    self.write(path, source + "constant DT : real := 0.001;\n")
                elif path.endswith(".sv"):
                    self.write(path, source + "localparam DT = 0.001;\n")
                passing = self.audit(
                    f"{Path(path).stem}.md",
                    _spec_doc(_spec_contract(module_path=path, callables=callables), "The bound names exist.\n"),
                )
                self.assertEqual(passing.error_count, 0, passing.findings)

                self.write(path, comment_prefix)
                rejected = self.audit(
                    f"{Path(path).stem}_hidden.md",
                    _spec_doc(_spec_contract(module_path=path, callables=[hidden]), "The comment-only name is absent.\n"),
                )
                self.assertIn("CONTRACT_MISSING_CALLABLE", _rule_ids(rejected))

    def test_optional_signals_ports_artifacts_results(self) -> None:
        self.write(
            "rtl/mac.sv",
            "module mac_unit;\n  output logic [31:0] acc;\n  input logic clk;\nendmodule\nlocalparam DT = 0.001;\n",
        )
        self.write("reports/sta.rpt", "slack 0.1\n")
        self.write("logs/table1.json", "{}\n")
        spec_ok = self.audit(
            "hw.md",
            _spec_doc(
                _spec_contract(
                    module_path="rtl/mac.sv",
                    callables=["mac_unit"],
                    extra={
                        "signals": [{"name": "acc", "width": 32, "direction": "output", "code": "acc"}],
                        "ports": [{"name": "clk", "unit": "1", "code": "clk"}],
                        "artifacts": ["reports/sta.rpt"],
                        "results": [{"id": "slack", "metric": "WNS", "unit": "ns", "path": "logs/table1.json"}],
                    },
                ),
                "The MAC binds acc and clk.\n",
            ),
        )
        self.assertEqual(spec_ok.error_count, 0, spec_ok.findings)

        spec_bad = self.audit(
            "hw_bad.md",
            _spec_doc(
                _spec_contract(
                    module_path="rtl/mac.sv",
                    callables=["mac_unit"],
                    extra={
                        "signals": [{"name": "missing", "width": 1, "direction": "input", "code": "missing_sig"}],
                        "ports": [{"name": "missing", "unit": "1", "code": "missing_port"}],
                        "artifacts": ["reports/missing.rpt"],
                        "results": [{"id": "gone", "metric": "MAE", "unit": "1", "path": "logs/missing.json"}],
                    },
                ),
                "The MAC binds acc and clk.\n",
            ),
        )
        ids = _rule_ids(spec_bad)
        self.assertIn("CONTRACT_MISSING_SIGNAL", ids)
        self.assertIn("CONTRACT_MISSING_PORT", ids)
        self.assertIn("CONTRACT_MISSING_ARTIFACT", ids)
        self.assertIn("CONTRACT_MISSING_RESULT", ids)

        self.write("figures/fig1.svg", "<svg></svg>\n")
        manuscript_ok = self.audit(
            "ms.md",
            _manuscript_doc(
                "The reported MAE is bound to a saved file.\n",
                extra={
                    "results": [{"id": "main-mae", "metric": "MAE", "unit": "1", "path": "logs/table1.json"}],
                    "artifacts": ["figures/fig1.svg"],
                },
            ),
        )
        self.assertEqual(manuscript_ok.error_count, 0, manuscript_ok.findings)

        manuscript_bad = self.audit(
            "ms_bad.md",
            _manuscript_doc(
                "The reported MAE is unbound.\n",
                extra={
                    "results": [{"id": "main-mae", "metric": "MAE", "unit": "1", "path": "logs/missing.json"}],
                    "artifacts": ["figures/missing.svg"],
                },
            ),
        )
        self.assertIn("CONTRACT_MISSING_RESULT", _rule_ids(manuscript_bad))
        self.assertIn("CONTRACT_MISSING_ARTIFACT", _rule_ids(manuscript_bad))

    def test_advisory_stem_acronym_allowlist(self) -> None:
        tokens = (
            "MOSFET",
            "CMOS",
            "TCAD",
            "RTL",
            "STA",
            "DRC",
            "LVS",
            "PPA",
            "SPICE",
            "HDL",
            "FPGA",
            "ASIC",
            "SRAM",
            "EDA",
            "PVT",
            "AGI",
            "RLHF",
        )
        body = "# Note\n\n" + " ".join(f"{token} appears as {token}." for token in tokens) + "\n"
        report = self.audit("acronyms.md", body, advisory=True)
        self.assertNotIn("WRITING_UNDEFINED_ACRONYM", _rule_ids(report))

    def test_doctor_strict_config_and_ledger(self) -> None:
        ok_code, ok_out, ok_err = self.run_cli(
            ["doctor", "--strict", "--json", "--repo-root", str(self.root)]
        )
        self.assertEqual(ok_code, 0, ok_out + ok_err)
        self.assertTrue(json.loads(ok_out)["ok"])

        self.write(".amc/config.json", "{not json\n")
        bad_cfg, bad_cfg_out, _ = self.run_cli(
            ["doctor", "--strict", "--json", "--repo-root", str(self.root)]
        )
        self.assertEqual(bad_cfg, 1, bad_cfg_out)
        self.assertFalse(json.loads(bad_cfg_out)["ok"])

        self.write(".amc/config.json", render_project_config())
        self.write(".amc/citations.json", "{not json\n")
        bad_led, bad_led_out, _ = self.run_cli(
            ["doctor", "--strict", "--json", "--repo-root", str(self.root)]
        )
        self.assertEqual(bad_led, 1, bad_led_out)
        self.assertFalse(json.loads(bad_led_out)["ok"])


_THEORY_CONVENTIONS = {
    "units_or_domain": "Declared SI or natural units for the governing symbols.",
    "exact_identities": ["The recorded identity holds on the declared domain."],
    "approximations": ["A finite step may replace a continuous derivative."],
    "failure_regimes": ["The identity is not claimed outside the declared domain."],
}


def _deriv_doc(contract: dict, body: str) -> str:
    payload = {
        "schema": "amc.spec/v1",
        "tier": "theory",
        "authority": "theory",
        "conventions": dict(_THEORY_CONVENTIONS),
    }
    payload.update(contract)
    return _lf("# Derivation Page\n\n" + body + "\n" + _fence(payload))


_HARMONIC_BODY = _lf(
    """
The harmonic identities follow ([NIST, 2024](#ref-1)).

$$
U(x) = \\frac{1}{2} k x^{2} \\tag{1}
$$

$$
F = -\\frac{\\mathrm{d} U}{\\mathrm{d} x} = -k x \\tag{2}
$$

## References

<a id="ref-1"></a>[1] [NIST. Digital Library of Mathematical Functions (2024)](https://dlmf.nist.gov/)
"""
)


def _harmonic_contract(*, rhs: str = "-k * x", extra: dict | None = None) -> dict:
    contract = {
        "symbols": [
            {"name": "k", "unit": "N/m", "domain": "pos"},
            {"name": "x", "unit": "m", "domain": "real"},
        ],
        "assumptions": [{"id": "A_harmonic", "text": "The potential is quadratic."}],
        "derivation": {
            "steps": [
                {
                    "id": "S1",
                    "kind": "definition",
                    "tag": "1",
                    "from": [],
                    "uses_assumptions": ["A_harmonic"],
                    "exactness": "exact",
                },
                {
                    "id": "S2",
                    "kind": "identity",
                    "tag": "2",
                    "from": ["S1"],
                    "uses_assumptions": ["A_harmonic"],
                    "lhs": "-diff(0.5 * k * x**2, x)",
                    "rhs": rhs,
                    "exactness": "exact",
                },
            ],
            "claims": [{"id": "C_force", "depends_on": ["S2"], "exactness": "exact"}],
        },
    }
    if extra:
        contract.update(extra)
    return contract


class Phase1DerivationVerificationTests(AmcMarkdownTestCase):
    def test_unit_compiler_si_natural_and_fail_closed(self) -> None:
        from amc_mdspec.derivation import compile_si_tuple, compile_unit_expr, dim_map_to_si_tuple

        self.assertEqual(compile_si_tuple("1/J"), (-1, -2, 2, 0, 0, 0, 0))
        self.assertEqual(compile_si_tuple("eV"), (1, 2, -2, 0, 0, 0, 0))
        self.assertEqual(compile_si_tuple("m^2/s"), (0, 2, -1, 0, 0, 0, 0))
        self.assertEqual(compile_si_tuple("1"), (0, 0, 0, 0, 0, 0, 0))
        self.assertEqual(compile_si_tuple("E^-1"), (-1, -2, 2, 0, 0, 0, 0))

        custom = compile_unit_expr("E", custom_bases={"E"})
        self.assertIsNone(dim_map_to_si_tuple(custom))
        natural_doc = _deriv_doc(
            {
                "conventions": {
                    **_THEORY_CONVENTIONS,
                    "natural_units": ["E"],
                },
                "symbols": [{"name": "eps", "unit": "E", "domain": "pos"}],
                "derivation": {
                    "steps": [
                        {
                            "id": "S1",
                            "kind": "definition",
                            "tag": "1",
                            "from": [],
                            "lhs": "eps",
                            "rhs": "eps",
                            "exactness": "exact",
                        }
                    ],
                    "claims": [{"id": "C_nat", "depends_on": ["S1"], "exactness": "exact"}],
                },
            },
            _HARMONIC_BODY,
        )
        natural_report = self.audit("natural.md", natural_doc)
        self.assertNotIn("DERIVATION_UNIT_INVALID", _rule_ids(natural_report), natural_report.findings)

        for token in ("c", "foo", "M", "k"):
            with self.subTest(token=token):
                with self.assertRaises(ValueError):
                    compile_unit_expr(token)
                bad = _deriv_doc(
                    {
                        "symbols": [{"name": "q", "unit": token, "domain": "real"}],
                        "derivation": {
                            "steps": [
                                {
                                    "id": "S1",
                                    "kind": "definition",
                                    "tag": "1",
                                    "from": [],
                                    "exactness": "exact",
                                }
                            ],
                            "claims": [{"id": "C1", "depends_on": ["S1"], "exactness": "exact"}],
                        },
                    },
                    _HARMONIC_BODY,
                )
                report = self.audit(f"unit-{token}.md", bad)
                self.assertIn("DERIVATION_UNIT_INVALID", _rule_ids(report), report.findings)

        mismatch = _deriv_doc(
            {
                "symbols": [
                    {
                        "name": "inv_j",
                        "unit": "1/J",
                        "dim": [0, 2, -1, 0, 0, 0, 0],
                        "domain": "real",
                    }
                ],
                "derivation": {
                    "steps": [
                        {
                            "id": "S1",
                            "kind": "definition",
                            "tag": "1",
                            "from": [],
                            "exactness": "exact",
                        }
                    ],
                    "claims": [{"id": "C1", "depends_on": ["S1"], "exactness": "exact"}],
                },
            },
            _HARMONIC_BODY,
        )
        mismatch_report = self.audit("mismatch.md", mismatch)
        self.assertIn("DERIVATION_UNIT_MISMATCH", _rule_ids(mismatch_report), mismatch_report.findings)

    def test_per_id_taint_algebra_and_dag_integrity(self) -> None:
        taint_body = _HARMONIC_BODY
        taint_contract = {
            "assumptions": [{"id": "A_harmonic", "text": "Harmonic restoring force."}],
            "derivation": {
                "steps": [
                    {"id": "S1", "kind": "definition", "tag": "1", "from": [], "exactness": "exact"},
                    {
                        "id": "S2",
                        "kind": "approximation",
                        "from": ["S1"],
                        "approx_id": "P_dt",
                        "small_parameter": "dt",
                        "introduces_approx": ["P_dt"],
                        "exactness": "approximate",
                    },
                    {
                        "id": "S3",
                        "kind": "approximation",
                        "from": ["S2"],
                        "approx_id": "P_gauss",
                        "small_parameter": "sigma",
                        "introduces_approx": ["P_gauss"],
                        "exactness": "approximate",
                    },
                    {
                        "id": "S5",
                        "kind": "limit",
                        "tag": "2",
                        "from": ["S3"],
                        "discharges_approx": ["P_dt"],
                        "exactness": "approximate",
                    },
                ],
                "claims": [{"id": "C_exact", "depends_on": ["S5"], "exactness": "exact"}],
            },
        }
        silent = self.audit("taint.md", _deriv_doc(taint_contract, taint_body))
        self.assertIn("DERIVATION_SILENT_APPROXIMATION", _rule_ids(silent), silent.findings)

        discharged = json.loads(json.dumps(taint_contract))
        discharged["derivation"]["steps"].append(
            {
                "id": "S6",
                "kind": "lemma",
                "from": ["S5"],
                "discharges_approx": ["P_gauss"],
                "exactness": "exact",
            }
        )
        discharged["derivation"]["claims"] = [{"id": "C_exact", "depends_on": ["S6"], "exactness": "exact"}]
        clean = self.audit("taint-ok.md", _deriv_doc(discharged, taint_body))
        self.assertNotIn("DERIVATION_SILENT_APPROXIMATION", _rule_ids(clean), clean.findings)
        self.assertEqual(clean.derivation_status, "struct-pass")

        cycle = _deriv_doc(
            {
                "derivation": {
                    "steps": [
                        {"id": "S1", "kind": "identity", "from": ["S2"], "exactness": "exact"},
                        {"id": "S2", "kind": "identity", "from": ["S1"], "exactness": "exact"},
                    ],
                    "claims": [{"id": "C1", "depends_on": ["S2"], "exactness": "exact"}],
                }
            },
            _HARMONIC_BODY,
        )
        self.assertIn("DERIVATION_CYCLE", _rule_ids(self.audit("cycle.md", cycle)))

        dangling = _deriv_doc(
            {
                "derivation": {
                    "steps": [
                        {"id": "S1", "kind": "definition", "tag": "1", "from": [], "exactness": "exact"},
                        {"id": "S2", "kind": "identity", "tag": "2", "from": ["S9"], "exactness": "exact"},
                    ],
                    "claims": [{"id": "C1", "depends_on": ["S2"], "exactness": "exact"}],
                }
            },
            _HARMONIC_BODY,
        )
        self.assertIn("DERIVATION_DANGLING_DEP", _rule_ids(self.audit("dangling.md", dangling)))

        broken = _deriv_doc(
            {
                "derivation": {
                    "steps": [
                        {"id": "S1", "kind": "definition", "tag": "9", "from": [], "exactness": "exact"},
                    ],
                    "claims": [{"id": "C1", "depends_on": ["S1"], "exactness": "exact"}],
                }
            },
            _HARMONIC_BODY,
        )
        self.assertIn("DERIVATION_BROKEN_TAG_LINK", _rule_ids(self.audit("broken-tag.md", broken)))

        backward = _deriv_doc(
            {
                "derivation": {
                    "steps": [
                        {"id": "S1", "kind": "definition", "tag": "2", "from": [], "exactness": "exact"},
                        {"id": "S2", "kind": "identity", "tag": "1", "from": ["S1"], "exactness": "exact"},
                    ],
                    "claims": [{"id": "C1", "depends_on": ["S2"], "exactness": "exact"}],
                }
            },
            _HARMONIC_BODY,
        )
        self.assertIn("DERIVATION_BACKWARD_TAG_DEP", _rule_ids(self.audit("backward.md", backward)))

        bad_discharge = _deriv_doc(
            {
                "derivation": {
                    "steps": [
                        {
                            "id": "S1",
                            "kind": "lemma",
                            "tag": "1",
                            "from": [],
                            "discharges_approx": ["P_dt"],
                            "exactness": "exact",
                        }
                    ],
                    "claims": [{"id": "C1", "depends_on": ["S1"], "exactness": "exact"}],
                }
            },
            _HARMONIC_BODY,
        )
        self.assertIn("DERIVATION_INVALID_DISCHARGE", _rule_ids(self.audit("discharge.md", bad_discharge)))

        laundered = _deriv_doc(
            {
                "assumptions": [{"id": "A_harmonic", "text": "Harmonic restoring force."}],
                "derivation": {
                    "steps": [
                        {
                            "id": "S1",
                            "kind": "definition",
                            "tag": "1",
                            "from": [],
                            "uses_assumptions": ["A_harmonic"],
                            "exactness": "exact",
                        }
                    ],
                    "claims": [
                        {
                            "id": "C1",
                            "depends_on": ["S1"],
                            "exactness": "exact",
                            "assumptions": [],
                        }
                    ],
                },
            },
            _HARMONIC_BODY,
        )
        self.assertIn("DERIVATION_ASSUMPTION_LAUNDERED", _rule_ids(self.audit("launder.md", laundered)))

        stoch_body = _lf(
            """
The reverse-time SDE and Fokker-Planck density follow ([NIST, 2024](#ref-1)).

$$
U(x) = \\frac{1}{2} k x^{2} \\tag{1}
$$

## References

<a id="ref-1"></a>[1] [NIST. Digital Library of Mathematical Functions (2024)](https://dlmf.nist.gov/)
"""
        )
        stoch = _deriv_doc(
            {
                "derivation": {
                    "steps": [
                        {"id": "S1", "kind": "definition", "tag": "1", "from": [], "exactness": "exact"},
                    ],
                    "claims": [{"id": "C1", "depends_on": ["S1"], "exactness": "exact"}],
                }
            },
            stoch_body,
        )
        self.assertIn(
            "DERIVATION_MISSING_STOCHASTIC_CONVENTION",
            _rule_ids(self.audit("stoch.md", stoch)),
        )

    def test_static_l1_dim_rank_and_lint_no_subprocess(self) -> None:
        dim_doc = _deriv_doc(
            {
                "symbols": [
                    {"name": "beta", "unit": "1/J", "domain": "pos"},
                    {"name": "U", "unit": "J", "domain": "real"},
                    {"name": "v", "unit": "m", "domain": "real"},
                    {"name": "E", "unit": "J", "domain": "real"},
                    {"name": "a", "unit": "1", "rank": 1, "domain": "real"},
                    {"name": "b", "unit": "1", "rank": 2, "domain": "real"},
                ],
                "derivation": {
                    "steps": [
                        {
                            "id": "S_dim",
                            "kind": "identity",
                            "from": [],
                            "lhs": "beta * U + v",
                            "rhs": "U",
                            "exactness": "exact",
                        },
                        {
                            "id": "S_exp",
                            "kind": "identity",
                            "from": [],
                            "lhs": "exp(E)",
                            "rhs": "1",
                            "exactness": "exact",
                        },
                        {
                            "id": "S_rank",
                            "kind": "identity",
                            "from": [],
                            "lhs": "a + b",
                            "rhs": "a",
                            "exactness": "exact",
                        },
                    ],
                    "claims": [{"id": "C1", "depends_on": ["S_dim"], "exactness": "exact"}],
                },
            },
            _HARMONIC_BODY,
        )
        path = self.write("l1.md", dim_doc)
        code, stdout, stderr = self.run_cli(["lint", str(path), "--json", "--repo-root", str(self.root)])
        payload = json.loads(stdout)
        rule_ids = {item["rule_id"] for item in payload["findings"]}
        self.assertNotEqual(code, 0, stdout + stderr)
        self.assertIn("DERIVATION_DIM_MISMATCH", rule_ids, payload)
        self.assertIn("DERIVATION_RANK_MISMATCH", rule_ids, payload)

        original_popen = subprocess.Popen

        def _boom(*_args, **_kwargs):
            raise AssertionError("amc.py lint must not spawn subprocesses")

        subprocess.Popen = _boom  # type: ignore[assignment]
        try:
            lint_code, lint_out, lint_err = self.run_cli(
                ["lint", str(self.write("note.md", CLEAN_NOTE)), "--json", "--repo-root", str(self.root)]
            )
        finally:
            subprocess.Popen = original_popen
        self.assertEqual(lint_code, 0, lint_out + lint_err)

        probe = (
            "import sys\n"
            f"sys.path.insert(0, {str(SCRIPTS_DIR)!r})\n"
            "import amc\n"
            f"code = amc.main(['lint', {str(path)!r}, '--repo-root', {str(self.root)!r}])\n"
            "assert 'amc_mdspec.verify_derivation' not in sys.modules\n"
            "raise SystemExit(code)\n"
        )
        fresh = subprocess.run(
            [sys.executable, "-c", probe],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotIn("amc_mdspec.verify_derivation", fresh.stderr)
        self.assertEqual(fresh.returncode, 1, fresh.stdout + fresh.stderr)

    def test_bare_stdlib_verify_derivation_and_reverify_after_fix(self) -> None:
        bad_path = self.write("force.md", _deriv_doc(_harmonic_contract(rhs="+k * x"), _HARMONIC_BODY))
        fail_code, fail_out, fail_err = self.run_cli(
            [
                "verify-derivation",
                str(bad_path),
                "--json",
                "--repo-root",
                str(self.root),
            ]
        )
        fail_payload = json.loads(fail_out)
        self.assertEqual(fail_code, 1, fail_out + fail_err)
        self.assertEqual(fail_payload["status"], "fail")
        self.assertTrue(
            fail_payload.get("checks")
            and any(item.get("counterexample") or item.get("status") == "fail" for item in fail_payload["checks"])
            or fail_payload.get("l0_l1_findings"),
            fail_payload,
        )

        good_path = self.write("force.md", _deriv_doc(_harmonic_contract(rhs="-k * x"), _HARMONIC_BODY))
        ok_code, ok_out, ok_err = self.run_cli(
            [
                "verify-derivation",
                str(good_path),
                "--json",
                "--repo-root",
                str(self.root),
                "--seed",
                "42",
                "--samples",
                "64",
            ]
        )
        ok_payload = json.loads(ok_out)
        self.assertEqual(ok_code, 0, ok_out + ok_err)
        self.assertEqual(ok_payload["status"], "falsify-pass")
        self.assertEqual(ok_payload["seed"], 42)
        self.assertEqual(ok_payload["samples"], 64)
        self.assertIn("h", ok_payload)
        self.assertIn("tol", ok_payload)
        ledger = json.loads((self.root / ".amc" / "derivations.json").read_text(encoding="utf-8"))
        record = ledger["records"][0]
        self.assertEqual(record["status"], "falsify-pass")
        self.assertEqual(record["seed"], 42)
        self.assertEqual(record["samples"], 64)

        open_doc = _deriv_doc(
            {
                "symbols": [{"name": "x", "unit": "1", "domain": "real"}],
                "derivation": {
                    "steps": [
                        {
                            "id": "S1",
                            "kind": "identity",
                            "from": [],
                            "lhs": "sqrt(-x**2 - 1)",
                            "rhs": "0",
                            "exactness": "exact",
                        }
                    ],
                    "claims": [{"id": "C1", "depends_on": ["S1"], "exactness": "exact"}],
                },
            },
            _HARMONIC_BODY,
        )
        open_path = self.write("open.md", open_doc)
        open_code, open_out, open_err = self.run_cli(
            ["verify-derivation", str(open_path), "--json", "--repo-root", str(self.root)]
        )
        open_payload = json.loads(open_out)
        self.assertNotEqual(open_payload["status"], "falsify-pass", open_out + open_err)
        self.assertEqual(open_payload["status"], "open")
        self.assertEqual(open_code, 1)

    def test_dual_hash_drift_binding(self) -> None:
        path = self.write("hash.md", _deriv_doc(_harmonic_contract(), _HARMONIC_BODY))
        verify_code, verify_out, verify_err = self.run_cli(
            ["verify-derivation", str(path), "--json", "--repo-root", str(self.root)]
        )
        self.assertEqual(verify_code, 0, verify_out + verify_err)
        self.assertEqual(json.loads(verify_out)["status"], "falsify-pass")

        edited_eq = _HARMONIC_BODY.replace(
            "U(x) = \\frac{1}{2} k x^{2} \\tag{1}",
            "U(x) = \\frac{1}{3} k x^{2} \\tag{1}",
        )
        eq_path = self.write("hash.md", _deriv_doc(_harmonic_contract(), edited_eq))
        eq_report = audit_file(eq_path, repo_root=self.root)
        self.assertIn("DERIVATION_WITNESS_STALE", _rule_ids(eq_report), eq_report.findings)
        self.assertEqual(eq_report.derivation_status, "stale")

        path = self.write("hash.md", _deriv_doc(_harmonic_contract(), _HARMONIC_BODY))
        self.run_cli(["verify-derivation", str(path), "--json", "--repo-root", str(self.root)])
        expr_path = self.write(
            "hash.md",
            _deriv_doc(_harmonic_contract(rhs="-1 * k * x"), _HARMONIC_BODY),
        )
        expr_report = audit_file(expr_path, repo_root=self.root)
        self.assertIn("DERIVATION_WITNESS_STALE", _rule_ids(expr_report), expr_report.findings)
        self.assertEqual(expr_report.derivation_status, "stale")
        self.assertNotEqual(expr_report.derivation_status, "falsify-pass")

    def test_isolation_power_bound_sidecar_opt_in_and_tree_kill_timeout(self) -> None:
        unsafe = _deriv_doc(
            {
                "symbols": [{"name": "x", "unit": "1", "domain": "real"}],
                "derivation": {
                    "steps": [
                        {
                            "id": "S1",
                            "kind": "identity",
                            "from": [],
                            "lhs": "9**9**9",
                            "rhs": "x",
                            "exactness": "exact",
                        }
                    ],
                    "claims": [{"id": "C1", "depends_on": ["S1"], "exactness": "exact"}],
                },
            },
            _HARMONIC_BODY,
        )
        unsafe_path = self.write("unsafe.md", unsafe)
        lint_code, lint_out, lint_err = self.run_cli(
            ["lint", str(unsafe_path), "--json", "--repo-root", str(self.root)]
        )
        lint_payload = json.loads(lint_out)
        self.assertNotEqual(lint_code, 0, lint_out + lint_err)
        self.assertTrue(any(item["rule_id"] == "DERIVATION_EXPR_UNSAFE" for item in lint_payload["findings"]))

        from amc_mdspec.verify_derivation import run_isolated_subprocess

        worker = run_isolated_subprocess(
            [sys.executable, "-I", str(SCRIPTS_DIR / "amc_mdspec" / "verify_derivation.py"), "--stdlib-worker"],
            stdin_text=json.dumps(
                {
                    "steps": [{"id": "S1", "lhs": "9**9**9", "rhs": "1"}],
                    "symbols": [{"name": "x", "domain": "real"}],
                    "seed": 42,
                    "samples": 4,
                    "h": 1e-6,
                    "tol": 1e-5,
                }
            ),
            timeout=2.0,
        )
        self.assertFalse(worker.get("timed_out"), worker)
        worker_payload = json.loads(worker.get("stdout") or "{}")
        self.assertEqual(worker_payload.get("status"), "fail", worker_payload)
        self.assertIn("exponent", str(worker_payload.get("error", "")).lower() + json.dumps(worker_payload).lower())

        sidecar = self.write(
            "sleep_sidecar.py",
            "import subprocess, sys, time\n"
            "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'], stdout=sys.stdout)\n"
            "time.sleep(30)\n",
        )
        sleep_contract = _harmonic_contract()
        sleep_contract["derivation"]["sidecar"] = sidecar.name
        sleep_path = self.write("sleep.md", _deriv_doc(sleep_contract, _HARMONIC_BODY))
        started = time.monotonic()
        sleep_code, sleep_out, sleep_err = self.run_cli(
            [
                "verify-derivation",
                str(sleep_path),
                "--json",
                "--repo-root",
                str(self.root),
                "--sidecar",
                str(sidecar),
                "--exec-sidecar",
                "--timeout",
                "0.4",
            ]
        )
        elapsed = time.monotonic() - started
        sleep_payload = json.loads(sleep_out)
        self.assertEqual(sleep_code, 1, sleep_out + sleep_err)
        self.assertLess(elapsed, 3.5, elapsed)
        sidecar_info = sleep_payload.get("sidecar") or {}
        timed_out = bool(sidecar_info.get("timed_out")) or any(
            item.get("timed_out") for item in sleep_payload.get("checks") or []
        )
        self.assertTrue(timed_out, sleep_payload)

        good_sidecar = self.write(
            "ok_sidecar.py",
            "import json\n"
            "print(json.dumps({'checks': [{'obligation': 'equivariance', 'status': 'falsify-pass'}]}))\n",
        )
        eq_contract = _harmonic_contract()
        eq_contract["derivation"]["obligations"] = ["equivariance"]
        eq_contract["derivation"]["sidecar"] = good_sidecar.name
        eq_path = self.write("equiv.md", _deriv_doc(eq_contract, _HARMONIC_BODY))
        skip_code, skip_out, skip_err = self.run_cli(
            [
                "verify-derivation",
                str(eq_path),
                "--json",
                "--repo-root",
                str(self.root),
                "--sidecar",
                str(good_sidecar),
            ]
        )
        skip_payload = json.loads(skip_out)
        self.assertEqual((skip_payload.get("sidecar") or {}).get("status"), "skipped", skip_payload)
        self.assertIn(skip_payload["status"], {"skipped", "open"}, skip_payload)
        self.assertNotEqual(skip_payload["status"], "falsify-pass")
        self.assertEqual(skip_code, 1, skip_out + skip_err)

        exec_code, exec_out, exec_err = self.run_cli(
            [
                "verify-derivation",
                str(eq_path),
                "--json",
                "--repo-root",
                str(self.root),
                "--sidecar",
                str(good_sidecar),
                "--exec-sidecar",
            ]
        )
        exec_payload = json.loads(exec_out)
        self.assertEqual(exec_code, 0, exec_out + exec_err)
        self.assertEqual(exec_payload["status"], "falsify-pass")

    def test_claim_ceiling_init_config_and_doctor_strict(self) -> None:
        tensor_doc = _deriv_doc(
            {
                "symbols": [
                    {"name": "k", "unit": "N/m", "domain": "pos"},
                    {"name": "x", "unit": "m", "domain": "real"},
                    {"name": "T", "unit": "1", "rank": 1, "domain": "real"},
                ],
                "derivation": {
                    "steps": [
                        {
                            "id": "S1",
                            "kind": "identity",
                            "tag": "1",
                            "from": [],
                            "lhs": "T",
                            "rhs": "T",
                            "exactness": "exact",
                        }
                    ],
                    "claims": [
                        {
                            "id": "C_eq",
                            "depends_on": ["S1"],
                            "exactness": "exact",
                            "obligations": ["equivariance"],
                        }
                    ],
                    "obligations": ["equivariance"],
                },
            },
            _HARMONIC_BODY,
        )
        tensor_path = self.write("tensor.md", tensor_doc)
        tensor_code, tensor_out, tensor_err = self.run_cli(
            ["verify-derivation", str(tensor_path), "--json", "--repo-root", str(self.root)]
        )
        tensor_payload = json.loads(tensor_out)
        self.assertEqual(tensor_payload["status"], "open", tensor_out + tensor_err)
        self.assertNotEqual(tensor_payload["status"], "falsify-pass")
        self.assertEqual(tensor_code, 1)

        output = self.root / "theory-deriv.md"
        init_code, _, init_err = self.run_cli(
            ["init", "--tier", "theory", "--with-derivation", "--output", str(output)]
        )
        self.assertEqual(init_code, 0, init_err)
        raw = output.read_bytes()
        self.assertNotIn(b"\r", raw)
        self.assertIn(b"\\tag{1}", raw)
        self.assertIn(b"-diff(0.5 * k * x**2, x)", raw)
        lint_code, lint_out, lint_err = self.run_cli(
            ["lint", str(output), "--json", "--repo-root", str(self.root)]
        )
        lint_payload = json.loads(lint_out)
        self.assertEqual(lint_payload["summary"]["errors"], 0, lint_out + lint_err)
        self.assertEqual(lint_payload["files"][0]["derivation_status"], "struct-pass")
        self.assertEqual(lint_payload["summary"]["derivation_chain"], "struct-pass")

        self.write_ledger(NIST_LEDGER_RECORD)
        verified_code, verified_out, verified_err = self.run_cli(
            ["lint", str(output), "--strict", "--json", "--repo-root", str(self.root)]
        )
        verified_payload = json.loads(verified_out)
        self.assertEqual(verified_code, 0, verified_out + verified_err)
        self.assertEqual(verified_payload["summary"]["citation_metadata"], "ledger-verified (1/1)")

        deriv_code, deriv_out, deriv_err = self.run_cli(
            ["verify-derivation", str(output), "--json", "--repo-root", str(self.root)]
        )
        deriv_payload = json.loads(deriv_out)
        self.assertEqual(deriv_code, 0, deriv_out + deriv_err)
        self.assertEqual(deriv_payload["status"], "falsify-pass")

        bare_theory = self.root / "bare-theory.md"
        self.run_cli(["init", "--tier", "theory", "--output", str(bare_theory)])
        chain_code, chain_out, _ = self.run_cli(
            [
                "lint",
                str(bare_theory),
                "--json",
                "--repo-root",
                str(self.root),
                "--require-derivation-chain",
            ]
        )
        self.assertEqual(chain_code, 1, chain_out)
        self.assertTrue(
            any(item["rule_id"] == "DERIVATION_CHAIN_MISSING" for item in json.loads(chain_out)["findings"])
        )

        unverified = self.write("need-ledger.md", _deriv_doc(_harmonic_contract(), _HARMONIC_BODY))
        ver_code, ver_out, _ = self.run_cli(
            [
                "lint",
                str(unverified),
                "--json",
                "--repo-root",
                str(self.root),
                "--require-verified-derivations",
            ]
        )
        self.assertEqual(ver_code, 1, ver_out)
        self.assertTrue(
            any(item["rule_id"] == "DERIVATION_UNVERIFIED" for item in json.loads(ver_out)["findings"])
        )

        cfg_path = self.root / ".amc" / "config.json"
        cfg_code, _, cfg_err = self.run_cli(
            [
                "init",
                "--config",
                "--output",
                str(cfg_path),
                "--require-derivation-chain",
                "--require-verified-derivations",
                "--force",
            ]
        )
        self.assertEqual(cfg_code, 0, cfg_err)
        cfg_payload = json.loads(cfg_path.read_text(encoding="utf-8"))
        self.assertTrue(cfg_payload["require_derivation_chain"])
        self.assertTrue(cfg_payload["require_verified_derivations"])
        cfg_lint, cfg_out, _ = self.run_cli(
            ["lint", str(bare_theory), "--json", "--repo-root", str(self.root)]
        )
        self.assertEqual(cfg_lint, 1, cfg_out)
        self.assertTrue(
            any(item["rule_id"] == "DERIVATION_CHAIN_MISSING" for item in json.loads(cfg_out)["findings"])
        )

        doctor_ok, doctor_out, doctor_err = self.run_cli(
            ["doctor", "--strict", "--json", "--repo-root", str(self.root)]
        )
        doctor_payload = json.loads(doctor_out)
        self.assertEqual(doctor_ok, 0, doctor_out + doctor_err)
        self.assertIn("derivation_ledger", doctor_payload)
        self.assertIn("backends", doctor_payload)
        self.assertTrue(doctor_payload["ok"])

        self.write(".amc/derivations.json", "{not json\n")
        doctor_bad, doctor_bad_out, _ = self.run_cli(
            ["doctor", "--strict", "--json", "--repo-root", str(self.root)]
        )
        self.assertEqual(doctor_bad, 1, doctor_bad_out)
        self.assertFalse(json.loads(doctor_bad_out)["ok"])
        self.assertTrue(json.loads(doctor_bad_out)["derivation_ledger"]["present"])
        self.assertFalse(json.loads(doctor_bad_out)["derivation_ledger"]["valid"])


class CitationV3AndRedBoxEquationTests(AmcMarkdownTestCase):
    def _audit_refs(self, name: str, body: str, refs: str | None = None):
        refs = refs or DOI_REF_LINE
        return self.audit(name, _manuscript_doc(body + "\n## References\n\n" + refs))

    def test_sub_sup_citations_forbidden(self) -> None:
        refs = '<a id="ref-1"></a>[1] [Author et al., Title, *Journal* (2021), doi:10.1000/xyz](https://doi.org/10.1000/xyz)\n'
        for name, body in (
            ("sup_zh.md", "见<sup>（[Author，et al. 2021](#ref-1)）</sup>。\n"),
            ("sub_en.md", "See <sub>([Author, et al. 2021](#ref-1))</sub>.\n"),
            ("sup_inner.md", "See (<sup>[Author, et al. 2021](#ref-1)</sup>).\n"),
            ("sup_unclosed.md", "见<sup>（[Author，et al. 2021](#ref-1)）。\n"),
        ):
            with self.subTest(name=name):
                report = self._audit_refs(name, body, refs)
                self.assertIn("INTEXT_SUB_SUP_FORBIDDEN", _rule_ids(report))

        # Chemistry/unit <sub>/<sup> around a citation must NOT false-positive.
        for name, body in (
            ("chem_sub.md", "H<sub>2</sub>O follows ([Author, et al. 2021](#ref-1)) and CO<sub>2</sub>.\n"),
            ("unit_sup.md", "Units m<sup>2</sup> follow （[Author，et al. 2021](#ref-1)） and s<sup>-1</sup>.\n"),
        ):
            with self.subTest(name=name):
                report = self._audit_refs(name, body, refs)
                self.assertNotIn("INTEXT_SUB_SUP_FORBIDDEN", _rule_ids(report))
                self.assertEqual(report.error_count, 0, report.findings)

    def test_etal_comma_order_style_and_author_extract(self) -> None:
        refs = '<a id="ref-1"></a>[1] [Martyna, G. J., Tobias, D. J. & Klein, M. L. Title. *J. Chem. Phys.* **101** (1994), doi:10.1063/1.467468](https://doi.org/10.1063/1.467468)\n'
        good_zh = self._audit_refs("good_zh.md", "见（[Martyna，et al. 1994](#ref-1)）。\n", refs)
        good_en = self._audit_refs("good_en.md", "See ([Martyna, et al. 1994](#ref-1)).\n", refs)
        legacy = self._audit_refs("legacy.md", "见（[Martyna et al., 1994](#ref-1)）。\n", refs)
        self.assertEqual(good_zh.error_count, 0, good_zh.findings)
        self.assertNotIn("INTEXT_ETAL_STYLE", _rule_ids(good_zh))
        self.assertNotIn("INTEXT_AUTHOR_MISMATCH", _rule_ids(good_zh))
        self.assertEqual(good_en.error_count, 0, good_en.findings)
        self.assertNotIn("INTEXT_ETAL_STYLE", _rule_ids(good_en))
        self.assertIn("INTEXT_ETAL_STYLE", _rule_ids(legacy))

    def test_cite_format_multi_author_and_plain_text_mode(self) -> None:
        multi_record = {
            "id": "doi:10.1063/1.467468",
            "doi": "10.1063/1.467468",
            "arxiv": None,
            "url": "https://doi.org/10.1063/1.467468",
            "title": "Constant pressure molecular dynamics algorithms",
            "first_author": "Martyna",
            "authors": ["Martyna, G. J.", "Tobias, D. J.", "Klein, M. L."],
            "year": 1994,
            "venue": "The Journal of Chemical Physics",
            "volume": "101",
            "pages": "4177-4189",
            "retracted": False,
            "published_doi": None,
            "source": "crossref",
            "aliases": [],
            "claims": [],
        }
        self.write_ledger(multi_record)
        md_zh_rc, md_zh_out, md_zh_err = self.run_cli(
            ["cite-format", "--id", "10.1063/1.467468", "--lang", "zh", "--format", "md", "--json", "--repo-root", str(self.root)]
        )
        self.assertEqual(md_zh_rc, 0, md_zh_out + md_zh_err)
        md_zh = json.loads(md_zh_out)
        self.assertEqual(md_zh["intext"], "（[Martyna，et al. 1994](#ref-1)）")
        self.assertTrue(md_zh["reference_line"].startswith('<a id="ref-1"></a>[1] ['))
        self.assertTrue(md_zh["reference_line"].endswith("](https://doi.org/10.1063/1.467468)"))

        txt_en_rc, txt_en_out, txt_en_err = self.run_cli(
            ["cite-format", "--id", "10.1063/1.467468", "--lang", "en", "--format", "text", "--json", "--repo-root", str(self.root)]
        )
        self.assertEqual(txt_en_rc, 0, txt_en_out + txt_en_err)
        txt_en = json.loads(txt_en_out)
        self.assertEqual(txt_en["intext"], "(Martyna, et al. 1994)")
        self.assertTrue(txt_en["reference_line"].startswith("[1] Martyna, G. J."))
        self.assertNotIn("<a id=", txt_en["reference_line"])
        self.assertNotIn("](https://", txt_en["reference_line"])

        # URL-only record (e.g. NIST standard) must retain canonical URL in --format text.
        url_only_record = {
            "id": "url:https://dlmf.nist.gov/",
            "doi": None,
            "arxiv": None,
            "url": "https://dlmf.nist.gov/",
            "title": "Digital Library of Mathematical Functions",
            "first_author": "NIST",
            "authors": ["NIST"],
            "year": 2024,
            "venue": "",
            "volume": None,
            "pages": None,
            "retracted": False,
            "published_doi": None,
            "source": "url",
            "aliases": [],
            "claims": [],
        }
        self.write_ledger(url_only_record)
        url_rc, url_out, url_err = self.run_cli(
            ["cite-format", "--id", "https://dlmf.nist.gov/", "--lang", "en", "--format", "text", "--json", "--repo-root", str(self.root)]
        )
        self.assertEqual(url_rc, 0, url_out + url_err)
        url_payload = json.loads(url_out)
        self.assertIn("https://dlmf.nist.gov/", url_payload["reference_line"])
        self.assertTrue(url_payload["reference_line"].startswith("[1] NIST."))

    def test_fixer_repairs_sup_and_legacy_etal_citations(self) -> None:
        from amc_mdspec.fixer import fix_markdown_text

        raw = (
            "见<sup>（[Martyna et al., 1994](#ref-1)）</sup>与 ([Klein et al., 2023](#ref-2))。\n"
            "多篇：<sup>（[Simmons，1963](#ref-1); [Dennard et al., 1974](#ref-2)）</sup>。\n"
            "内嵌：(<sup>[Author et al., 2021](#ref-1)</sup>)。\n"
            "保留化学 H<sub>2</sub>O 与行内代码 `<sup>（[Martyna et al., 1994](#ref-1)）</sup>` 不动。\n"
        )
        repaired, changes = fix_markdown_text(raw)
        rule_ids = {c.rule_id for c in changes}
        self.assertIn("INTEXT_SUB_SUP_FORBIDDEN", rule_ids)
        self.assertIn("INTEXT_ETAL_STYLE", rule_ids)
        self.assertIn("见（[Martyna，et al. 1994](#ref-1)）与 ([Klein, et al. 2023](#ref-2))。", repaired)
        self.assertIn("多篇：（[Simmons，1963](#ref-1); [Dennard，et al. 1974](#ref-2)）。", repaired)
        self.assertIn("内嵌：([Author, et al. 2021](#ref-1))。", repaired)
        self.assertIn("H<sub>2</sub>O", repaired)
        self.assertIn("`<sup>（[Martyna et al., 1994](#ref-1)）</sup>`", repaired)

    def test_katex_red_boxed_core_equations_and_guards(self) -> None:
        from amc_mdspec.fixer import fix_markdown_text

        good_doc = (
            "# Red Box Note\n\n"
            "Core governing equation:\n\n"
            "$$\n"
            "{\\color{#e53935}\\boxed{\\color{black}\n"
            "\\begin{aligned}\n"
            "F &= -\\nabla U\n"
            "\\end{aligned}\n"
            "}} \\tag{1}\n"
            "$$\n\n"
            "Single-line core equation:\n\n"
            "$$\n"
            "{\\color{#e53935}\\boxed{\\color{black} E = m c^{2}}} \\tag{2}\n"
            "$$\n"
        )
        good_rep = self.audit("redbox_ok.md", good_doc)
        self.assertEqual(good_rep.error_count, 0, good_rep.findings)
        self.assertEqual(good_rep.warning_count, 0, good_rep.findings)

        # Red box without inner \color{black} renders all-red text and must warn.
        all_red = self.audit(
            "redbox_allred.md",
            "# All Red\n\n$$\n{\\color{#e53935}\\boxed{\\begin{aligned}\nF &= -\\nabla U\n\\end{aligned}}} \\tag{1}\n$$\n",
        )
        self.assertIn("RED_BOX_MISSING_BLACK_TEXT", _rule_ids(all_red))

        # Later non-black color override inside \boxed must still warn (prefix check alone is insufficient).
        later_override = self.audit(
            "redbox_later_override.md",
            "# Later Override\n\n$$\n{\\color{#e53935}\\boxed{\\color{black} a + \\color{#e53935} b}} \\tag{1}\n$$\n",
        )
        self.assertIn("RED_BOX_MISSING_BLACK_TEXT", _rule_ids(later_override))

        # Malformed \textcolor{black} without second braced group must warn.
        bad_textcolor = self.audit(
            "redbox_bad_textcolor.md",
            "# Bad Textcolor\n\n$$\n{\\color{#e53935}\\boxed{\\textcolor{black} F = -\\nabla U}} \\tag{1}\n$$\n",
        )
        self.assertIn("RED_BOX_MISSING_BLACK_TEXT", _rule_ids(bad_textcolor))

        # Extra braces around \boxed and empty display blocks preserve cleanly through fixer.
        raw_allred = (
            "# Fix Red Box\n\n"
            "$$\n"
            "{\\color{#e53935}\\boxed{\n"
            "\\begin{aligned}\n"
            "F &= -\\nabla U\n"
            "\\end{aligned}\n"
            "}} \\tag{1}\n"
            "$$\n\n"
            "$$\n"
            "{\\color{#e53935}{\\boxed{E = m c^{2}}}} \\tag{2}\n"
            "$$\n"
        )
        fixed_once, fix_changes = fix_markdown_text(raw_allred)
        self.assertIn("RED_BOX_MISSING_BLACK_TEXT", {c.rule_id for c in fix_changes})
        self.assertIn("{\\color{#e53935}\\boxed{\\color{black}\n", fixed_once)
        self.assertIn("{\\color{#e53935}{\\boxed{\\color{black} E = m c^{2}}}} \\tag{2}", fixed_once)
        empty_src = "# Empty\n\n$$\n$$\n"
        empty_fixed, empty_changes = fix_markdown_text(empty_src)
        self.assertEqual(empty_fixed, empty_src)
        self.assertEqual(empty_changes, [])
        fixed_twice, fix_changes_2 = fix_markdown_text(fixed_once)
        self.assertEqual(fixed_twice, fixed_once)
        self.assertEqual(fix_changes_2, [])
        good_unchanged, good_changes = fix_markdown_text(good_doc)
        self.assertEqual(good_unchanged, good_doc)
        self.assertEqual(good_changes, [])
        fixed_rep = self.audit("redbox_fixed.md", fixed_once)
        self.assertEqual(fixed_rep.error_count, 0, fixed_rep.findings)
        self.assertEqual(fixed_rep.warning_count, 0, fixed_rep.findings)

        # Fixer must NOT mask an inner non-black color override such as \color{white}.
        white_inner_src = "# Unsafe White\n\n$$\n{\\color{#e53935}\\boxed{\\color{white} F = -\\nabla U}} \\tag{1}\n$$\n"
        white_fixed, white_changes = fix_markdown_text(white_inner_src)
        self.assertEqual(white_fixed, white_inner_src)
        self.assertEqual(white_changes, [])
        white_rep = self.audit("unsafe_white_inner.md", white_fixed)
        self.assertIn("MATH_THEME_UNSAFE_COLOR", _rule_ids(white_rep))
        self.assertIn("RED_BOX_MISSING_BLACK_TEXT", _rule_ids(white_rep))

        tag_inside = self.audit(
            "tag_boxed.md",
            "# Tag Boxed\n\n$$\n{\\color{#e53935}\\boxed{\\color{black} F = -\\nabla U \\tag{1}}}\n$$\n",
        )
        self.assertIn("TAG_INSIDE_BOXED", _rule_ids(tag_inside))

        tag_inside_aligned_boxed = self.audit(
            "tag_boxed_aligned.md",
            "# Tag Boxed Aligned\n\n$$\n{\\color{#e53935}\\boxed{\\color{black} \\begin{aligned} F &= -\\nabla U \\end{aligned} \\tag{1}}}\n$$\n",
        )
        self.assertIn("TAG_INSIDE_BOXED", _rule_ids(tag_inside_aligned_boxed))

        fcolorbox_rep = self.audit(
            "fcolorbox.md",
            "# Fcolorbox\n\n$$\n\\fcolorbox{red}{white}{F = -\\nabla U}\n$$\n",
        )
        self.assertIn("UNWHITELISTED_KATEX_CMD", _rule_ids(fcolorbox_rep))
        self.assertTrue(any("\\boxed" in f.message for f in fcolorbox_rep.findings))

        # Standalone \color{black} outside a colored \boxed and any \color{white} still warn.
        unsafe_black_outer = self.audit(
            "unsafe_black_outer.md",
            "# Unsafe Outer Black\n\n$$\n{\\color{black}\\boxed{F = -\\nabla U}}\n$$\n",
        )
        self.assertIn("MATH_THEME_UNSAFE_COLOR", _rule_ids(unsafe_black_outer))

        unsafe_black_plain = self.audit(
            "unsafe_black_plain.md",
            "# Unsafe Plain Black\n\n$$\n{\\color{#e53935}\\boxed{\\color{black} F = 1}} + {\\color{black} g}\n$$\n",
        )
        unsafe_black_hits = [f for f in unsafe_black_plain.findings if f.rule_id == "MATH_THEME_UNSAFE_COLOR"]
        self.assertEqual(len(unsafe_black_hits), 1, unsafe_black_plain.findings)


if __name__ == "__main__":
    unittest.main()
