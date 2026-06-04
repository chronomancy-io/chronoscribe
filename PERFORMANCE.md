# Performance Analysis: Chronoscribe

> **Honesty note.** Every number in this document was reproduced on this machine against
> the repository's own fixture. The commands used are shown inline so they can be re-run.
> Where a property is a derivable guarantee it is labeled *(Guarantee)*; where it is an
> assumption or has not been measured it is labeled *(Assumption / Unknown)*. **Accuracy
> (CER / WER) is unmeasured** — there is no ground-truth corpus and no error-rate code in
> this repository, so no accuracy claim is made.

## 1. Complexity Classification

**Per-token CDE decision: O(1) — measured + derivable.** The Stage 5 decision table is a
finite dictionary keyed by a 5-axis signature; each token's action is a single dict lookup.

**Full pipeline: O(n).** The layout stage's header filter used to call an O(n) scan once per
token, which made it O(n²) and dominated end-to-end time. That scan is now memoized
(computed once over the immutable token list), so the stage and the pipeline are linear in
token count. See §3 for the before/after measurement.

| Component | Operation | Complexity | Source |
|-----------|-----------|------------|--------|
| Parser | hOCR traversal | O(n) | `stages/parse.py`, lxml single pass |
| Layout | Header detection | O(n) | `detect()` memoized; computed once, reused per token (see §3) |
| Layout | Paragraph grouping | O(n) | `stages/layout.py:ParagraphGrouper.group` |
| Hyphenation | Word rejoining | O(n) | `stages/hyphenation.py` |
| Typography | Normalization | O(c) | `stages/typography.py`, c = total chars |
| CDE Lookup | Decision table | O(1) | `cde/decision_table.py:lookup` |
| Domain (patterns) | Per-token correction | O(n) | `stages/domain.py` |
| Domain (phrases) | Boundary-aware string scan per phrase | O(n × p) | `stages/domain.py:_fix_paragraph`, p ≈ 17 |
| Context | wordfreq inflection fix | O(n) | `stages/context.py` |

### CDE Decision Table — size verified

```python
# command: see below
from hocr_clean.cde.decision_table import CDEDecisionTable
print(CDEDecisionTable(dict_set=set()).table_size)
```

```text
96
```

The table is exactly 3 × 2 × 2 × 4 × 2 = **96 entries** (confidence bin × visual confusion ×
in-dictionary × layout context × domain status). This converts an unbounded correction
decision space into a finite, pre-computable lookup table — the core CDE property.
*(Guarantee — derivable from the dimension cardinalities; the 96-entry count is measured.)*

## 2. Benchmarking Methodology

### Test Configuration (this run)

- **Hardware:** developer workstation, x86-64 (Linux 6.12)
- **Runtime:** Python 3.13.5, package installed via `pip install -e ".[dev]"` in a venv
- **Fixture:** `tests/fixtures/ashby_intro_cybernetics.hocr.html` — Ashby, *An Introduction
  to Cybernetics* (1956), an Internet Archive hOCR scan. The file contains ~322 hOCR page
  divs; the parser emits **117,145 word tokens** across **301 non-empty page indices**.
- **Configuration:** default CLI behavior, i.e. **no dictionary** (no `--dict`, no
  `data/dict.txt`, no `/usr/share/dict/words`). With an empty dictionary the hyphenation and
  CDE-confidence stages are skipped; the dominant layout stage is unaffected by the
  dictionary.

### Reproduce the end-to-end timing

```bash
python -c "
from pathlib import Path
from hocr_clean.cli import process_file, load_dictionary
md, stats = process_file(Path('tests/fixtures/ashby_intro_cybernetics.hocr.html'),
                         load_dictionary(None))
for k in ['parse_time','layout_time','typography_time','domain_time',
          'context_time','render_time','total_time']:
    print(f'{k:18s} {stats[k]:.3f}s')
print('tokens', int(stats['token_count']), 'paragraphs', int(stats['paragraph_count']))
"
```

### Observed results (median of 3 steady-state runs)

| Metric | Measured value |
|--------|----------------|
| Tokens parsed | 117,145 |
| Paragraphs | 3,666 |
| **Total end-to-end** | **~2.9 s** |
| Parse | ~1.13 s |
| Render | ~0.88 s |
| Context | ~0.33 s |
| Typography | ~0.26 s |
| Layout | ~0.16 s |
| Domain | ~0.11 s |

Per-page: ~2.9 s / 301 non-empty pages ≈ **9.5 ms/page** (≈8.9 ms/page over the ~322 hOCR
page divs). The first cold run of a fresh process is ~3.4 s; the steady-state median above is
the representative figure.

> The end-to-end run on the repo's own 322-page fixture is now **~2.9 s**, after the layout
> stage was changed from O(n²) to O(n) (§3). Before that fix it was ~56 s, roughly an order
> of magnitude over the "2–5 seconds per 300-page book" that `docs/pipeline-spec.md` set as a
> target. The measured figure now lands inside that range, but it is a measurement, not a
> target, and accuracy (CER / WER) remains unmeasured.

### Error-rate benchmarks: NOT MEASURED

There is **no** CER/WER measurement code, no edit-distance/Levenshtein implementation, and
no ground-truth corpus anywhere in this repository (`grep -rin 'cer\|wer\|levenshtein\|
ground.truth' hocr_clean/ tests/` finds only an unrelated code comment). Any character- or
word-error-rate figure for this pipeline would be unsubstantiated, so **none is reported
here.** *(Unknown.)*

## 3. Layout Header Detection: O(n²) → O(n)

Header/footer removal in the layout stage used to be the dominant cost. The CLI removes
headers with:

```python
# cli.py: process_file, Stage 2
detector = HeaderFooterDetector(tokens)
headers = detector.detect()
tokens = [t for t in tokens if not detector.is_header_footer(t)]
```

`HeaderFooterDetector.is_header_footer()` calls `self.detect()`, and `detect()` scans every
margin token. Calling that inside an n-element comprehension recomputed the entire header
set for every token, making the stage **O(n²)**.

`detect()` depends only on the token list, which is fixed at construction, so its result is
now **memoized**: computed once and reused. The stage is O(n).

### Measured scaling, before and after (layout stage alone)

Before (header set recomputed per token), doubling the token count roughly quadrupled layout
time — the signature of O(n²):

```text
  14643 tokens     0.84s
  29286 tokens     3.20s  (2x -> 3.80x)
  58572 tokens    14.81s  (2x -> 4.63x)
 117145 tokens    54.08s  (2x -> 3.65x)
```

After (memoized), doubling the token count roughly doubles layout time — linear:

```text
  14643 tokens    0.009s
  29286 tokens    0.017s  (2x -> 2.00x)
  58572 tokens    0.035s  (2x -> 2.09x)
 117145 tokens    0.076s  (2x -> 2.13x)
```

On the full fixture the layout stage dropped from **~53 s to ~0.16 s** and end-to-end from
**~56 s to ~2.9 s**, about **19x**, with byte-identical output (same 117,145 tokens, 3,666
paragraphs, 552,532 output characters). *(Measured.)*

## 4. Optimization Techniques (as implemented)

### Memoized header detection — implemented, makes layout O(n)

`HeaderFooterDetector.detect()` is computed once and cached, so the per-token
`is_header_footer` filter reuses it instead of rescanning every margin token. This is the
change that took the layout stage from O(n²) to O(n) (§3). *(Measured: ~53 s → ~0.16 s on
the fixture.)*

### Pre-computed CDE Decision Table — implemented, O(1) lookups

The decision logic is built once at initialization into the 96-entry table (§1); each
per-token decision is a single dict lookup rather than a runtime if-else chain. This is the
real CDE optimization in the codebase. *(Guarantee — table is finite and measured at 96
entries.)*

### Reading-order sort once — implemented

The parser sorts tokens into reading order a single time (`stages/parse.py`), and downstream
stages iterate in that order rather than re-sorting. *(Assumption — small effect relative to
the layout hotspot; not separately benchmarked.)*

### Phrase matching is an explicit string scan — no regex, no automaton

The domain stage applies ~17 phrase corrections, each a case-insensitive, boundary-aware
string scan over the text (O(n × p)). It uses **no regular expressions** and builds **no**
Aho-Corasick automaton; the unused `pyahocorasick` dependency has been removed. With p ≈ 17
the phrase pass is ~0.11 s and not a bottleneck. If the phrase set grew large, an
Aho-Corasick automaton (O(n + p + z)) would be the natural next step. *(Assumption — not
currently needed.)*

## 5. Memory Profile

Per-token and per-paragraph memory was **not separately profiled** in this audit, so the
fixed-size detailed table that previously appeared here has been removed as unsubstantiated.
What is structurally true: the pipeline holds the full token list in memory (117,145 `Token`
dataclass instances for the Ashby fixture) plus the derived paragraph list, so peak memory
scales O(n) with token count. *(Assumption — O(n) by construction; absolute byte figures
Unknown / unmeasured.)*

## 6. CDE Performance Characteristics

| Property | Value | Basis |
|----------|-------|-------|
| Per-token lookup | O(1) | Dict lookup on signature tuple — *(Guarantee)* |
| Table size | 96 entries | Measured: `CDEDecisionTable.table_size == 96` |
| Determinism | Deterministic | Same input + same table → same action — *(Guarantee, no randomness in the path)* |
| Auditability | Table is enumerable | `_build_table()` materializes all 96 entries |

## 7. Tests

The unit/integration suite is real and passes:

```bash
pytest -q tests/
```

```text
132 passed in 0.56s
```

There is **no** benchmark suite (`tests/benchmarks/` does not exist), **no** CER/WER
validation script (`hocr_clean/validate.py` does not exist), and **no** ground-truth corpus.
The CI workflow (`.github/workflows/ci.yml`) runs ruff, mypy, the pytest suite with
coverage, `pip-audit`, and Bandit — it does **not** run benchmarks and does **not** gate on
processing-time, CER, or WER regressions. Any earlier text describing such gates was
inaccurate and has been removed.

## References

1. Aho, A.V.; Corasick, M.J. (1975). "Efficient string matching: An aid to bibliographic
   search" — cited for the algorithm only; it is **not** used in this codebase.
2. Abbott, E.A. (1884). *Flatland: A Romance of Many Dimensions*
3. Ashby, W.R. (1956). *An Introduction to Cybernetics* — source of the test fixture and of
   "requisite variety"

---

*Standardized with [chronoboiler](https://github.com/the-chronomancer/chronoboiler) v1.0.0*
