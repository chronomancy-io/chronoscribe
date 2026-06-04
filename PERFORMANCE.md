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

**Full pipeline: O(n) was the design intent, but the implementation is currently O(n²)**
because the layout stage's header filter calls an O(n) scan once per token (see §3). The
layout stage dominates end-to-end time on book-scale input.

| Component | Operation | Complexity | Source |
|-----------|-----------|------------|--------|
| Parser | hOCR traversal | O(n) | `stages/parse.py`, lxml single pass |
| **Layout** | **Header detection (as called)** | **O(n²)** | `cli.py` filters with `is_header_footer` → `detect()` per token |
| Layout | Paragraph grouping | O(n) | `stages/layout.py:ParagraphGrouper.group` |
| Hyphenation | Word rejoining | O(n) | `stages/hyphenation.py` |
| Typography | Normalization | O(c) | `stages/typography.py`, c = total chars |
| CDE Lookup | Decision table | O(1) | `cde/decision_table.py:lookup` |
| Domain (patterns) | Per-token correction | O(n) | `stages/domain.py` |
| Domain (phrases) | Compiled-regex `.sub()` loop | O(n × p) | `stages/domain.py:_fix_paragraph`, p ≈ 17 |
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
| **Total end-to-end** | **~57 s** |
| **Layout stage** | **~54 s (≈96% of total)** |
| Parse | ~1.7 s |
| Typography | ~0.4 s |
| Domain | ~0.2 s |
| Context | ~0.5 s |
| Render | ~1.3 s |

Per-page: ~57 s / 301 non-empty pages ≈ **190 ms/page** (≈177 ms/page if normalized over the
~322 hOCR page divs). The first cold run of a fresh process was ~77 s; the steady-state
median above is the representative figure.

> **This refutes the previously documented "2–5 seconds per 300-page book."** That figure
> was an aspirational target copied from `docs/pipeline-spec.md`; the actual end-to-end run
> on the repo's own 322-page fixture is roughly **an order of magnitude slower** and is
> dominated by an O(n²) hotspot (§3).

### Error-rate benchmarks: NOT MEASURED

There is **no** CER/WER measurement code, no edit-distance/Levenshtein implementation, and
no ground-truth corpus anywhere in this repository (`grep -rin 'cer\|wer\|levenshtein\|
ground.truth' hocr_clean/ tests/` finds only an unrelated code comment). Any character- or
word-error-rate figure for this pipeline would be unsubstantiated, so **none is reported
here.** *(Unknown.)*

## 3. Known Hotspot: O(n²) Layout Header Detection

The dominant cost is **not** I/O or memory — it is header/footer detection in the layout
stage. The CLI removes headers with:

```python
# cli.py: process_file, Stage 2
detector = HeaderFooterDetector(tokens)
headers = detector.detect()
tokens = [t for t in tokens if not detector.is_header_footer(t)]   # <-- O(n) per token
```

`HeaderFooterDetector.is_header_footer()` calls `self.detect()` (layout.py:88), and
`detect()` scans every margin token. Running that inside an n-element comprehension makes
the stage **O(n²)**.

### Measured scaling (layout stage alone)

```bash
python -c "
from pathlib import Path; import time
from hocr_clean.stages.parse import HocrTokenizer
from hocr_clean.stages.layout import HeaderFooterDetector, ParagraphGrouper
toks = HocrTokenizer().parse(Path('tests/fixtures/ashby_intro_cybernetics.hocr.html').read_text())
def layout(ts):
    d = HeaderFooterDetector(ts); d.detect()
    ParagraphGrouper([t for t in ts if not d.is_header_footer(t)]).group()
prev=None
for frac in (0.125,0.25,0.5,1.0):
    n=int(len(toks)*frac); s=time.perf_counter(); layout(toks[:n]); el=time.perf_counter()-s
    print(f'{n:7d} tokens  {el:7.2f}s' + (f'  (2x->{el/prev:.2f}x)' if prev else ''))
    prev=el
"
```

```text
  14643 tokens     0.84s
  29286 tokens     3.20s  (2x->3.80x)
  58572 tokens    14.81s  (2x->4.63x)
 117145 tokens    54.08s  (2x->3.65x)
```

Doubling the token count multiplies layout time by roughly **4x** — the signature of O(n²).
Per-token cost grows from ~58 µs to ~462 µs as input quadruples. **Fix:** memoize
`detect()` (it is recomputed for every token) to make the stage O(n). *(Measured.)*

## 4. Optimization Techniques (as implemented)

### Pre-computed CDE Decision Table — implemented, O(1) lookups

The decision logic is built once at initialization into the 96-entry table (§1); each
per-token decision is a single dict lookup rather than a runtime if-else chain. This is the
real CDE optimization in the codebase. *(Guarantee — table is finite and measured at 96
entries.)*

### Reading-order sort once — implemented

The parser sorts tokens into reading order a single time (`stages/parse.py`), and downstream
stages iterate in that order rather than re-sorting. *(Assumption — small effect relative to
the layout hotspot; not separately benchmarked.)*

### Aho-Corasick phrase matching — NOT implemented

Despite the declared `pyahocorasick` dependency, **no Aho-Corasick automaton is built**.
The domain stage applies ~17 phrase corrections via a loop of compiled `re.sub()` calls
(O(n × p)). With p ≈ 17 this is not a measured bottleneck, but the previously claimed
O(n + p + z) automaton does not exist in the code. *(Removed claim.)*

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
