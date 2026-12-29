# POLARIS Public Examples

This directory hosts compact, reproducible, domain-neutral public STEM demonstrations that exercise the full `POLARIS` research loop (`.amc/research/` divergent artifacts -> fail-closed promotion gates -> governed `docs/` with live-verified citations, OTDV derivations, and `amc-spec` code contracts).

| Example | Domain | What It Verifies |
| --- | --- | --- |
| [fused-ring-organic-semiconductors](./fused-ring-organic-semiconductors/) | Semiconductor Physics & Organic Electronics | End-to-end 5-theme review (**categories, properties, deposition methods, applications, future vision**), 9 live-verified landmark DOIs, Marcus-Einstein OTDV L0/L1/L2 derivation with red-bordered core equation and negative-control sidecar, pure-stdlib `amc-spec` kernel, and all 4 provenance tags (`EXTRACTED` / `INFERRED` / `AMBIGUOUS` / `UNKNOWN`). Feeds `README.md` Figure 2 directly. |

## Quick Reproduction

```bash
cd examples/fused-ring-organic-semiconductors
python3 ../../skills/polaris-compose/scripts/polaris.py doctor --profile research --strict
python3 ../../skills/polaris-compose/scripts/polaris.py verify-derivation docs/theory.md --exec-sidecar --strict
python3 ../../skills/polaris-compose/scripts/polaris.py lint docs/ --strict --require-verified-citations --require-claim-audit --require-verified-derivations
python3 ../../skills/polaris-compose/scripts/polaris.py graph --serve --open
```

*(On native Windows PowerShell, use `python ..\..\skills\polaris-compose\scripts\polaris.py ...`, or run `polaris ...` directly after `pip install .`.)*
