---
trigger: model_decision
description: >-
  Epistemic integrity gates for scientific research, literature synthesis,
  theoretical derivation, story framing, and manuscript drafting under POLARIS.
  Apply only when conducting STEM research, evaluating papers, framing research
  questions or stories, deriving equations, or writing governed docs/ pages.
---

# POLARIS Epistemic Gates

When performing scientific research, literature analysis, derivation, or
manuscript authoring:

1. **No Fabricated Identifiers or Fake Gaps**: Never invent DOIs, arXiv IDs,
   authors, years, or literature gaps from memory. Verify identifiers before
   writing governed citations, and label unretrieved domain claims as `UNKNOWN`.
2. **Separate Divergence from Promotion**: Keep speculative hypotheses,
   cross-field analogies, RAG excerpts, and `INFERRED`/`AMBIGUOUS` graph
   bridges inside `.amc/research/` until verified by primary sources or
   falsification checks. Never launder RAG prose or `INFERRED`/`AMBIGUOUS`
   edges into `## References` (`polaris lint` enforces
   `EVIDENCE_FIREWALL_VIOLATION`; use `polaris promote` for eligible full-text
   `EXTRACTED` entries).
3. **Source Depth Before Diagnosis**: Do not diagnose a paper's story or verify
   claim entailment from a title or abstract alone; read full-text locators or
   explicitly stamp the output `provisional (source-depth-limited)` (`polaris
   doctor --profile research --strict` and `polaris lint --require-claim-audit`
   enforce `LOCATOR_DEPTH_INSUFFICIENT` and `CLAIM_AUDIT_FAILED`).
4. **Calibrated Claim Strength**: Preserve the unified 5-verb strength scale
   plus 3 orthogonal qualifiers (`Mechanism`, `Generality`, `Application`).
   Never inflate verb strength or drop scope caveats during polishing.
5. **Legal & Offline-First Defaults**: Keep core verification offline and
   stdlib-only. Default all external paper acquisition to `legal_only`
   (OA/preprint/institutional entitlement); never enable grey-source defaults or
   expose local RAG services on `0.0.0.0` without authentication.
