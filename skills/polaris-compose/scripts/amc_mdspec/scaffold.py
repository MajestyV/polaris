"""Cross-platform Markdown template scaffolder for Academic Markdown Composer."""

from __future__ import annotations

import json
from pathlib import Path

VALID_TIERS: tuple[str, ...] = ("note", "index", "theory", "spec", "manuscript", "archive")

_DEFAULT_TITLES: dict[str, str] = {
    "note": "Working Derivation Note",
    "index": "Documentation Index",
    "theory": "Theoretical Conventions",
    "spec": "Executable Specification",
    "manuscript": "Manuscript Draft",
    "archive": "Archived Document",
}


def _normalize_lf(content: str) -> str:
    return content.replace("\r\n", "\n").replace("\r", "\n")


def _ensure_trailing_newline(content: str) -> str:
    text = _normalize_lf(content)
    if not text.endswith("\n"):
        text += "\n"
    return text


def _wrap_contract(markdown_body: str, contract: dict[str, object]) -> str:
    payload = json.dumps(contract, indent=2, ensure_ascii=False)
    fence = f"```amc-spec\n{payload}\n```"
    details = (
        "<details>\n"
        "<summary>Machine-Readable Contract (amc-spec)</summary>\n"
        "\n"
        f"{fence}\n"
        "\n"
        "</details>\n"
    )
    body = _ensure_trailing_newline(markdown_body).rstrip("\n")
    return f"{body}\n\n{details}"


def _note_template(title: str) -> str:
    return (
        f"# {title}\n"
        "\n"
        "Record the working identity, then isolate the display form.\n"
        "\n"
        "The residual is $r(\\theta) = y - f_{\\theta}(x)$.\n"
        "\n"
        "$$\n"
        "\\mathcal{L}(\\theta) = \\frac{1}{2} \\lVert r(\\theta) \\rVert^{2}\n"
        "$$\n"
        "\n"
        "Continue the derivation below this starter block.\n"
    )


def _index_template(title: str) -> str:
    body = (
        f"# {title}\n"
        "\n"
        "This index lists the documentation map for the repository.\n"
        "\n"
        "- Working notes stay undeclared until they graduate into `docs/`.\n"
        "- Theory pages declare conventions and clickable references.\n"
        "- Spec pages bind callables to source modules.\n"
    )
    contract = {
        "schema": "amc.spec/v1",
        "tier": "index",
        "authority": "navigation",
    }
    return _wrap_contract(body, contract)


def _theory_template(title: str, *, with_derivation: bool = False) -> str:
    if with_derivation:
        body = (
            f"# {title}\n"
            "\n"
            "This page records a two-step conservative-force derivation used by later specs.\n"
            "Canonical special-function conventions follow "
            "([NIST, 2024](#ref-1)).\n"
            "\n"
            "The harmonic potential $U$ depends on displacement $x$ and stiffness $k$.\n"
            "\n"
            "$$\n"
            "U(x) = \\frac{1}{2} k x^{2} \\tag{1}\n"
            "$$\n"
            "\n"
            "The conservative force is the negative gradient of that potential.\n"
            "\n"
            "$$\n"
            "{\\color{#e53935}\\boxed{\\color{black} F = -\\frac{\\mathrm{d} U}{\\mathrm{d} x} = -k x}} \\tag{2}\n"
            "$$\n"
            "\n"
            "## References\n"
            "\n"
            '<a id="ref-1"></a>[1] [NIST. Digital Library of Mathematical Functions (2024)]'
            "(https://dlmf.nist.gov/)\n"
        )
        contract = {
            "schema": "amc.spec/v1",
            "tier": "theory",
            "authority": "theory",
            "conventions": {
                "units_or_domain": "Stiffness k uses N/m; displacement x uses m; force F uses N.",
                "exact_identities": [
                    "The harmonic potential is U(x) = (1/2) k x^2.",
                    "The conservative force is F = -dU/dx = -k x.",
                ],
                "approximations": [
                    "A linearized spring model replaces a general restoring force.",
                ],
                "failure_regimes": [
                    "The identity is not claimed outside the declared harmonic domain.",
                ],
            },
            "symbols": [
                {"name": "k", "unit": "N/m", "domain": "pos"},
                {"name": "x", "unit": "m", "domain": "real"},
            ],
            "assumptions": [
                {
                    "id": "A_harmonic",
                    "text": "The restoring potential is quadratic in the declared displacement.",
                }
            ],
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
                        "rhs": "-k * x",
                        "exactness": "exact",
                    },
                ],
                "claims": [
                    {
                        "id": "C_force",
                        "depends_on": ["S2"],
                        "exactness": "exact",
                    }
                ],
            },
        }
        return _wrap_contract(body, contract)

    body = (
        f"# {title}\n"
        "\n"
        "This page records the identities used by later executable specs.\n"
        "Canonical special-function conventions follow "
        "([NIST, 2024](#ref-1)).\n"
        "\n"
        "The declared evolution uses a continuous time index $t$ and state $u$.\n"
        "\n"
        "$$\n"
        "\\frac{\\mathrm{d} u}{\\mathrm{d} t} = \\mathcal{F}(u, t)\n"
        "$$\n"
        "\n"
        "## References\n"
        "\n"
        '<a id="ref-1"></a>[1] [NIST. Digital Library of Mathematical Functions (2024)]'
        "(https://dlmf.nist.gov/)\n"
    )
    contract = {
        "schema": "amc.spec/v1",
        "tier": "theory",
        "authority": "theory",
        "conventions": {
            "units_or_domain": "State u and time t use the units declared by the governing model; dimensionless forms are allowed when a later spec binds scales.",
            "exact_identities": [
                "The continuous evolution identity is du/dt = F(u, t).",
            ],
            "approximations": [
                "Discrete solvers replace the continuous derivative with a finite step.",
            ],
            "failure_regimes": [
                "The identity is not claimed where F is discontinuous or the step leaves the declared domain.",
            ],
        },
    }
    return _wrap_contract(body, contract)


def _spec_template(title: str, module_path: str, callable_name: str) -> str:
    body = (
        f"# {title}\n"
        "\n"
        "This specification binds the executable update to a source callable.\n"
        "The state tensor $x_k$ is consumed by the declared module entry point.\n"
        "\n"
        "$$\n"
        "x_{k+1} = F(x_k)\n"
        "$$\n"
        "\n"
        "Acceptance requires the bound callable to exist and the tensor name to "
        "remain visible in the prose or display math.\n"
    )
    contract = {
        "schema": "amc.spec/v1",
        "tier": "spec",
        "authority": "executable",
        "modules": [
            {
                "path": module_path.replace("\\", "/"),
                "callables": [callable_name],
            }
        ],
        "symbols": [
            {
                "name": "dt",
                "value": "1.0e-3",
                "unit": "1",
                "code": "dt",
            }
        ],
        "signs": [
            {
                "name": "forward_step",
                "convention": "Step index k increases along the declared update direction.",
            }
        ],
        "acceptance": [
            {
                "id": "callable-bound",
                "criterion": "The declared module path resolves and the callable is present.",
            }
        ],
        "tensors": [
            {
                "name": "x_k",
                "shape": "[B, D]",
                "dtype": "float32",
                "code": "x_k",
            }
        ],
    }
    return _wrap_contract(body, contract)


def _manuscript_template(title: str) -> str:
    body = (
        f"# {title}\n"
        "\n"
        "This manuscript draft states the claim, the identity, and the evaluation gate.\n"
        "\n"
        "The reported residual uses the same tensor $x_k$ as the executable spec.\n"
        "\n"
        "$$\n"
        "\\hat{y} = f_{\\theta}(x_k)\n"
        "$$\n"
        "\n"
        "Citations use clickable parenthetical jumps `([Author, et al. Year](#ref-1))` "
        "with Springer Nature entries under `## References`.\n"
    )
    contract = {
        "schema": "amc.spec/v1",
        "tier": "manuscript",
        "authority": "manuscript",
    }
    return _wrap_contract(body, contract)


def _archive_template(title: str) -> str:
    body = (
        f"# {title}\n"
        "\n"
        "This page is retained for provenance. It is not an executable authority.\n"
        "\n"
        "The archived identity remains readable:\n"
        "\n"
        "$$\n"
        "z = x + y\n"
        "$$\n"
        "\n"
        "Do not treat this document as a live contract.\n"
    )
    contract = {
        "schema": "amc.spec/v1",
        "tier": "archive",
        "authority": "archive",
    }
    return _wrap_contract(body, contract)


def render_template(
    tier: str,
    *,
    title: str | None = None,
    module_path: str = "src/module.py",
    callable_name: str = "step_update",
    with_derivation: bool = False,
) -> str:
    """Render a UTF-8 LF Markdown starter for one of the six document tiers."""
    if tier not in VALID_TIERS:
        raise ValueError(f"Unknown tier {tier!r}; expected one of {list(VALID_TIERS)}.")
    resolved_title = title.strip() if title and title.strip() else _DEFAULT_TITLES[tier]
    if tier == "note":
        text = _note_template(resolved_title)
    elif tier == "index":
        text = _index_template(resolved_title)
    elif tier == "theory":
        text = _theory_template(resolved_title, with_derivation=with_derivation)
    elif tier == "spec":
        text = _spec_template(resolved_title, module_path, callable_name)
    elif tier == "manuscript":
        text = _manuscript_template(resolved_title)
    else:
        text = _archive_template(resolved_title)
    return _ensure_trailing_newline(text)


def render_project_config(
    *,
    require_docs_tier: bool = False,
    require_verified_citations: bool = False,
    require_claim_audit: bool = False,
    require_derivation_chain: bool = False,
    require_verified_derivations: bool = False,
) -> str:
    """Return pretty-printed `.amc/config.json` content with a trailing LF."""
    payload = {
        "schema": "amc.config/v1",
        "require_docs_tier": bool(require_docs_tier),
        "require_verified_citations": bool(require_verified_citations),
        "require_claim_audit": bool(require_claim_audit),
        "require_derivation_chain": bool(require_derivation_chain),
        "require_verified_derivations": bool(require_verified_derivations),
        "citation_cache_ttl_days": 180,
        "excludes": ["docs/references"],
        "invariants": [],
    }
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"


def write_lf(path: Path, content: str, *, force: bool = False) -> Path:
    """Write UTF-8 text with Unix LF endings, creating parent directories."""
    target = Path(path)
    if target.exists() and not force:
        raise FileExistsError(f"Refusing to overwrite existing file: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    normalized = _normalize_lf(content)
    target.write_text(normalized, encoding="utf-8", newline="\n")
    return target
