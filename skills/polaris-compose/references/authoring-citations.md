# Clickable Citation Authoring

This manual is the v2 four-layer zero-hallucination citation authoring guide.
A governed page cites literature with clickable in-text jumps and a
centralized Springer Nature reference list. Rendering rules live in
[authoring-katex.md](./authoring-katex.md). Manuscript claim discipline lives
in [manuscript.md](./manuscript.md). Review of misattributed citations lives
in [review.md](./review.md). Domain venue cues live in
[domain-fluency.md](./domain-fluency.md).

Keep every citation syntax example inside a fenced code block. Do not add a
live reference heading to this index manual unless the page also carries
verified clickable entries.

## Four-Layer Anti-Hallucination Trust Stack

### Layer 1: Offline syntax and local consistency

`amc.py lint` checks parenthetical clickable jumps, the strict ASCII `;`
multi-ref separator, author and year consistency (`INTEXT_AUTHOR_MISMATCH`,
`INTEXT_YEAR_MISMATCH`), Springer Nature reference-line format, DOI and arXiv
shape and match, placeholder blocking, and insecure `http://` blocking. Venue
cues cover broad STEM literature, including physics, chemistry, materials,
semiconductor, VLSI/EDA, and machine-learning venues.

Layer 1 also applies two deterministic identifier rules:

- `DUPLICATE_REF_IDENTIFIER` (error): two reference entries in `## References`
  share the same normalized DOI or arXiv identifier.
- `DUPLICATE_WORK` (warning): an arXiv reference entry's ledger
  `published_doi` matches another entry's normalized DOI in the same
  reference list. That pairing is legitimate only when the draft explicitly
  contrasts preprint versus published versions. Default practice is one
  record per work.

### Layer 2: Offline verification ledger

The ledger path is `.amc/citations.json` with schema `amc.citations/v1`. Each
record stores `id`, `doi`, `arxiv`, `url`, `title`, `first_author`, `authors`,
`year`, `venue`, `retracted`, `published_doi`, `source`, `verified_at`,
`aliases`, and `claims`. Optional additive fields are `volume`, `pages`, and
`work_type`. `work_type` preserves Crossref `type` such as
`proceedings-article` or `journal-article`, or the OpenAlex `raw_type` /
`primary_location.source.type` mapping. Older records may omit these fields
with full backward compatibility. Lint matches governed references against
this ledger without opening the network.

`CITATION_UNVERIFIED` is a warning by default on `theory`, `spec`, and
`manuscript` pages. `--strict` fails the run on that warning.
`--require-verified-citations` or `require_verified_citations` in config
raises the finding itself to an error.
`CITATION_METADATA_MISMATCH` fires when year, first author, or title disagrees
with the ledger. `CITATION_RETRACTED` fires when the matched record is marked
retracted. `REF_CACHE_STALE` warns when `verified_at` is older than
`citation_cache_ttl_days`. `CITATION_PUBLISHED_DOI_AVAILABLE` warns when an
arXiv entry has a published DOI in the ledger. `INVALID_CITATION_LEDGER`
fires on a missing explicit path, invalid JSON, or a schema mismatch.

Every `lint` run reports `citation_metadata:` honestly as `none`,
`unchecked (offline)`, `partial-ledger (k/n)`, or `ledger-verified (n/n)`.

### Layer 3: Opt-in deterministic online verification and formatter

`amc.py verify-citations --online` uses the Python standard library only.
DOI records query Crossref at `/works/{doi}`. If Crossref is incomplete, a
single-record OpenAlex lookup uses `/works/https://doi.org/{doi}`. Keyless
OpenAlex `/works?search=` is never called, because a search hit is not a
deterministic identifier match. arXiv records query the Atom API with
`id_list`. When the Atom entry carries `<arxiv:doi>`, the ledger stores that
published DOI and lint can later warn that a published version exists.
Canonical `https://` URLs are probed with HEAD, falling back to a ranged GET.
A 404 or 410 is a dead-link error. A 401, 403, or 429 is a paywall or
anti-bot warning, not proof that the identifier is fake.

Ledger writes fail closed: a network failure never persists a partial ledger.
After verification, format a record with
`amc.py cite-format --id DOI --lang zh|en --format md|text`. Export LaTeX with
`amc.py export-bib`.

`export-bib` preserves full `volume` and `pages` metadata and never strips
bibliographic fields for a single venue style. It conservatively emits
`@inproceedings` with `booktitle` when `work_type == "proceedings-article"`,
when the Markdown reference uses `in *Proc.*`, or when the venue matches a
known STEM conference token. It emits `@article` with `journal` for
`journal-article` records and journals, and it avoids guessing on ambiguous
entries. It never silently substitutes `published_doi` for an arXiv citation
on export, preserving the rule to cite the version actually verified for
entailment; authors resolve `CITATION_PUBLISHED_DOI_AVAILABLE` explicitly.
It never silently drops duplicate DOI or arXiv entries on export.

A resolver hit proves that an identifier exists. Continue to Layer 4 before
attributing a method, a number, or a limitation.

### Layer 4: Claim-entailment audit & executable epistemic firewall

Existence is not claim support. `review` mode always requires a passage-level
check with Antigravity `citation-checker`, a local PDF, or `search_web`.
CLI enforcement is opt-in through `--require-claim-audit` or
`require_claim_audit` in `.amc/config.json`:

- `CLAIM_AUDIT_MISSING` (error): the Claim Audit table is absent or fails to
  cover every cited `#ref-N` entry on `theory` or `manuscript` pages.
- `CLAIM_AUDIT_FAILED` (error): the Claim Audit table is missing a `Locator` or
  `Status`/`Verdict` column, has an empty/placeholder locator or status, or
  records a failing entailment status (`unsupported`, `misattributed`,
  `contradicted`, `refuted`, or unrecognized verdict).
- `CLAIM_AUDIT_PROVISIONAL` (warning; fails `--strict`): a row is still marked
  `provisional` awaiting full-text entailment confirmation.
- `LOCATOR_DEPTH_INSUFFICIENT` (warning; fails `--strict`): a Claim Audit row
  (or an `EXTRACTED` entry in `.amc/research/evidence.json` not stamped
  `support: "provisional"`) cites only an `#abstract` locator instead of a
  full-text page, section, figure, table, equation, or block locator.
- `EVIDENCE_FIREWALL_VIOLATION` (error; active unconditionally on governed
  `theory`/`spec`/`manuscript` pages): fires if a governed `## References`
  entry or Claim Audit locator uses an advisory `.amc/research/` token
  (`synthesis:`, `note-graph:`, `graphify:`, `evidence:`, or bare `ev-N`), or
  if an unverified reference matches an identifier present only on `INFERRED`,
  `AMBIGUOUS`, or `UNKNOWN` entries in `.amc/research/evidence.json`. Ledger-verified
  DOIs that also appear in later `INFERRED` synthesis rows remain valid.
- **Promotion bridge (`polaris promote`)**: selects only `EXTRACTED` entries
  with resolvable DOI or arXiv identifiers and full-text (non-`#abstract`,
  non-`provisional`) locators, refuses `INFERRED`/`AMBIGUOUS`/`UNKNOWN` and
  abstract-only rows, optionally verifies identifiers online into
  `.amc/citations.json` (`--online`), and scaffolds pre-filled Layer-4 Claim
  Audit rows.

Never fabricate a DOI, an arXiv identifier, an author list, a year, or a
claim. If verification fails, omit the identifier and keep the sentence
qualitative, or stop and ask the author for the source.

## Exact In-Text Citation Syntax (No Superscript or Subscript)

In Markdown drafts, every in-text citation is an inline parenthetical link
whose target is a `#ref-N` fragment. Place the comma before `et al.` with a
space before the four-digit year. Never wrap citations in `<sup>` or `<sub>`.
Separate multiple citations in the same parenthesis group with ASCII `;`.

Markdown clickable form (Chinese):

```text
（[FirstAuthor，et al. Year](#ref-1)）
（[Simmons，1963](#ref-1)）
（[Kingma & Ba，2015](#ref-2)）
（[Simmons，1963](#ref-1); [Dennard，et al. 1974](#ref-2)）
```

Markdown clickable form (English):

```text
([FirstAuthor, et al. Year](#ref-1))
([Simmons, 1963](#ref-1))
([Kingma & Ba, 2015](#ref-2))
([Simmons, 1963](#ref-1); [Dennard, et al. 1974](#ref-2))
```

Non-Markdown plain-text form (produced by `amc.py cite-format --format text`):

```text
（FirstAuthor，et al. Year）
(FirstAuthor, et al. Year)
（Simmons，1963; Dennard，et al. 1974）
```

Exact lint rules:

- `INTEXT_SUB_SUP_FORBIDDEN`: wrapping any in-text citation in `<sup>` or
  `<sub>` is a hard error. Keep parenthetical citations inline.
- `INTEXT_PAREN_REQUIRED`: the jump is missing ASCII or fullwidth parentheses.
- `INTEXT_SEPARATOR`: multiple refs in one group must use ASCII `;`. A comma
  `,` or enumeration comma `、` is forbidden. A fullwidth `；` is flagged with
  a repair hint to ASCII `;`.
- `INTEXT_ETAL_STYLE`: warns (fails `--strict`) when `et al.` places the comma
  after `et al.` (`Author et al., Year`) instead of before `et al.` with a
  space before the year (`Author, et al. Year` / `Author，et al. Year`).
- `INTEXT_AUTHOR_FORM`: the label lacks a plausible author form.
- `INTEXT_MISSING_YEAR`: the label lacks a four-digit year.
- `INTEXT_AUTHOR_MISMATCH`: the in-text author disagrees with the reference.
- `INTEXT_YEAR_MISMATCH`: the in-text year disagrees with the reference.
- `BROKEN_REF_JUMP`: an in-text number has no matching reference entry.
- `UNCITED_ORPHAN_REF`: a reference entry is never cited in the body.
- `REF_NOT_CONTIGUOUS`: numbering is not `1..N`, or a number repeats.

Cite every listed entry at least once.

## Springer Nature End-of-Document Formats

The reference section begins with a level-2 References heading (`## References`
or `## 参考文献`). Place each reference entry on its own adjacent line with **no
blank lines between consecutive entries**. In Markdown, a bare single newline
is a soft break that collapses adjacent reference lines into one paragraph
block, whereas a blank line creates loose paragraph spacing. To keep every
reference on its own tightly packed line across CommonMark, GitHub, VS Code,
Obsidian, Typora, and Antigravity:

- End every **non-final** consecutive reference line with **two trailing spaces
  (`  `)** (the universal Markdown hard line break; CommonMark trailing `\` is
  also accepted if your editor trims trailing whitespace). Do not put blank
  lines between consecutive references.
- Leave the final reference entry without a required trailing break, and keep a
  normal blank line before any following block such as `<details>`.
- `REF_LINE_BREAK_MISSING` (error) fires when two adjacent reference lines lack
  a hard line break on the preceding entry.
- `REF_BLANK_LINE_GAP` (error) fires when blank line(s) separate two consecutive
  reference entries.
- `polaris fix --write` repairs both `REF_BLANK_LINE_GAP` and
  `REF_LINE_BREAK_MISSING` mechanically.

Markdown format (`amc.py cite-format --format md`, validated by `REF_FORMAT_INVALID`):

```text
<a id="ref-1"></a>[1] [Springer Nature bibliographic metadata](url-1)  
<a id="ref-2"></a>[2] [Springer Nature bibliographic metadata](url-2)
```

*(Line 1 above ends with two trailing spaces before `\n`; alternatively end
non-final lines with CommonMark `\`, e.g. `...](url-1)\`.)*

Non-Markdown plain-text format (`amc.py cite-format --format text`):

```text
[X] Springer Nature bibliographic metadata
```

`ANCHOR_BRACKET_MISMATCH` fires when the anchor number and the bracket number
differ. `REF_MISSING_YEAR` fires when the link text lacks a parenthetical
year in the Springer Nature position.

Author formatting:

```text
1 author:  Surname, A.
2-5 authors: A., B. & C.
6+ authors: First, A. et al.
```

`REF_MISSING_IDENTIFIER` fires when a `doi.org` URL has no `doi:` in the link
text, when an arXiv URL has neither `arXiv:` nor `doi:` in the link text, or
when a non-DOI non-arXiv URL is not a verified `https://` canonical URL and
also lacks `doi:` or `arXiv:`. `DOI_MISMATCH` and `ARXIV_MISMATCH` fire when
the identifier in the URL and the identifier in the link text differ after
normalization. Normalization ignores a trailing version suffix and a trailing
`.pdf`.

Journal article with DOI:

```text
<a id="ref-1"></a>[1] [Authors, Title, *Journal* **Vol**, pages (Year), doi:DOI](https://doi.org/DOI)
```

arXiv preprint:

```text
<a id="ref-2"></a>[2] [Authors, Title, arXiv:YYMM.NNNNN (Year)](https://arxiv.org/abs/YYMM.NNNNN)
```

IEEE or CS conference paper, including IEDM, ISSCC, NeurIPS, or ICLR:

```text
<a id="ref-3"></a>[3] [Authors, Title, in *Proc. Venue* pages (Year), doi:DOI](https://doi.org/DOI)
```

Standard, datasheet, or PDK technical specification:

```text
<a id="ref-4"></a>[4] [Organization, Document title (Year)](https://canonical.example/spec)
```

Software or official documentation:

```text
<a id="ref-5"></a>[5] [Project name, Official documentation (Year)](https://canonical.example/docs)
```

Replace every schematic token with a verified value. Identifier-shape
examples, not verified paper records:

```text
YYMM.NNNNN
hep-th/9901001
```

Placeholder policy hard-blocks `TODO`, `XXXX`, `10.0000/`, `0000.00000`,
`example.com`, `example.org`, and `placeholder` (`REF_PLACEHOLDER_ID`), plus
insecure `http://` (`REF_HTTP_INSECURE`). Real DOI or arXiv authenticity is
verified in Layer 2 and Layer 3.

## Tier Enforcement and v1-to-v2 Migration

Citation checking is tier-aware.

On `note` and `index` pages, citation rules stay off unless the page uses a
`#ref-` jump or a level-2 References heading. Once that markup appears, the
page is validated strictly.

On `theory` pages, a References heading is mandatory, and the body must
contain clickable in-text citations. Missing markup emits `CITATION_DEBT`.

On `spec` and `manuscript` pages, `CITATION_DEBT` triggers when external
literature cues appear without a centralized reference list. Cues include an
`et al.` attribution, an italic journal title, a named venue with a year, an
`arXiv:` identifier, or a year-bound mention of `Nature`, `Science`, or
`PNAS`.

On `archive` pages, a missing reference list is a warning only:
`CITATION_DEBT_ARCHIVE`. If a reference section exists, format validation is
strict.

```text
v1 bare jump:            [Author, Year](#ref-1)
v2 legacy comma order:   ([Author et al., Year](#ref-1))
v2 forbidden sub/sup:    <sup>（[Author，et al. Year](#ref-1)）</sup>
Current Markdown (en):   ([FirstAuthor, et al. Year](#ref-1))
Current Markdown (zh):   （[FirstAuthor，et al. Year](#ref-1)）
Current multi-ref:       （[Author，Year](#ref-1); [Other，et al. Year](#ref-2)）
Plain text (non-MD):     [1] Springer Nature bibliographic metadata
Verified workflow:       verify-citations --online, then cite-format --format md|text
```

After the list is written, lint the page. Repair every `REF_*`,
`REF_LINE_BREAK_MISSING`, `REF_BLANK_LINE_GAP`, `INTEXT_*`, `DOI_MISMATCH`,
`ARXIV_MISMATCH`, and jump finding before delivery (`polaris fix --write`
repairs `REF_LINE_BREAK_MISSING` and `REF_BLANK_LINE_GAP` automatically).
