# POLARIS End-to-End Demo: Fused-Ring Molecular Organic Semiconductors

This self-contained, zero-dependency public example runs the full `POLARIS` dual-engine research loop on **fused-ring molecular organic semiconductors** (**categories, properties, deposition methods, applications, and future vision**) and directly drives `assets/provenance-constellation.svg` (Figure 2 in the root `README.md`).

## Workspace Structure

- `.amc/research/` — **Divergent Sandbox** (`domain-brief.md`, graduated Good Question Card in `questions.json`, advisory `evidence.json` covering all 4 provenance tags `EXTRACTED` / `INFERRED` / `AMBIGUOUS` / `UNKNOWN`, and 6-beat `story.md`).
- `.amc/citations.json` — **Live-Verified Citation Ledger** (9 landmark DOIs verified via Crossref / OpenAlex).
- `.amc/derivations.json` — **OTDV Verification Ledger** (`falsify-pass` with isolated numeric checks + negative control).
- `src/marcus_kernel.py` — Pure-stdlib physical transport kernel bound to `docs/spec.md`.
- `scripts/falsify_marcus.py` — Isolated OTDV L2 falsification sidecar (including negative control).
- `docs/theory.md` — First-principles Marcus-Einstein hopping derivation with red-bordered black-text Eq. (2) and explicit qualitative weak-coupling validity regime ($\lvert J \rvert \ll \lambda$, guarded numerically at $\lvert J \rvert / \lambda < 0.25$).
- `docs/spec.md` — Executable `amc-spec` contract binding constants and callables in `src/marcus_kernel.py`.
- `docs/review.md` — Governed 5-theme manuscript with canonical `5×3` claim calibration, Layer-4 claim audit, and clickable Springer Nature jumps.

## Reproduce All POLARIS Gates Locally (100% Offline After Ledger Creation)

```bash
cd examples/fused-ring-organic-semiconductors

# 1. Verify divergent .amc/research/ workspace & research-profile posture
python3 ../../skills/polaris-compose/scripts/polaris.py doctor --profile research --strict

# 2. Verify OTDV derivation DAG + isolated executable sidecar (includes negative control)
python3 ../../skills/polaris-compose/scripts/polaris.py verify-derivation docs/theory.md --exec-sidecar --strict

# 3. Strict offline lint across all governed docs (citations + Layer-4 claim audit + OTDV + amc-spec)
python3 ../../skills/polaris-compose/scripts/polaris.py lint docs/ --strict --require-verified-citations --require-claim-audit --require-verified-derivations

# 4. Launch live local interactive constellation (127.0.0.1, ~0.5-1s hot-swap) or export offline graph.html
python3 ../../skills/polaris-compose/scripts/polaris.py graph --serve --open
python3 ../../skills/polaris-compose/scripts/polaris.py graph --out graph.html --check
```

*(On native Windows PowerShell, replace `python3 ../../skills/...` with `python ..\..\skills\polaris-compose\scripts\polaris.py ...`, or invoke `polaris ...` directly after `pip install .`. To refresh `.amc/citations.json` online via Crossref / OpenAlex, run `python3 ../../skills/polaris-compose/scripts/polaris.py verify-citations docs/review.md --online --strict`.)*
