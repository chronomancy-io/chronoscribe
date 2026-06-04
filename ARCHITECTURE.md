# Architecture: Chronoscribe

## System Overview

Chronoscribe is a 7-stage OCR text restoration pipeline that applies Coleman
Dimensional Encoding (CDE) to transform heuristic OCR correction into
deterministic O(1) per-token table lookups. The pipeline processes hOCR HTML from
Internet Archive scans and outputs markdown. The seven stages, in the order
`hocr_clean/cli.py:process_file` runs them, are: Parse, Layout, Hyphenation,
Typography, CDE Confidence, Domain, and Context.

> **Accuracy is unmeasured.** There is no ground-truth corpus or CER/WER code in this
> repository; the pipeline's correction quality has not been quantified. The complexity
> and timing claims below *are* measured (see [PERFORMANCE.md](./PERFORMANCE.md)).

### Component Diagram

```mermaid
graph TB
    subgraph input["Input"]
        hocr["hOCR HTML<br/>Internet Archive"]
    end

    subgraph pipeline["Processing Pipeline"]
        parse["Stage 1: Parser<br/>Token Stream"]
        layout["Stage 2: Layout<br/>Paragraphs + Headers"]
        hyphen["Stage 3: Hyphenation<br/>Line-break Rejoining"]
        typo["Stage 4: Typography<br/>Ligatures + Quotes"]
        cde["Stage 5: CDE Correction<br/>5-axis (96-entry) Decision Table"]
        domain["Stage 6: Domain<br/>Regex .sub() Phrase Corrections"]
        context["Stage 7: Context<br/>wordfreq Inflection Fixes"]
    end

    subgraph output["Output"]
        markdown["Clean Markdown"]
    end

    hocr --> parse
    parse --> layout
    layout --> hyphen
    hyphen --> typo
    typo --> cde
    cde --> domain
    domain --> context
    context --> markdown
```

## Component Breakdown

### Component 1: hOCR Parser

**File Location:** `hocr_clean/stages/parse.py`
**Responsibility:** Parse hOCR HTML, emit confidence-annotated tokens in reading order
**Inputs:** hOCR HTML string
**Outputs:** List of Token objects with text, confidence, bbox, page
**Dependencies:** lxml

```python
class HocrTokenizer:
    def parse(self, hocr_html_string: str) -> list[Token]:
        """Parse hOCR HTML, return tokens sorted by reading order."""
        ...

@dataclass
class Token:
    text: str
    conf: float      # 0-100 confidence
    bbox: BBox       # x0, y0, x1, y1
    page: int
    kind: TokenKind  # Word, Punct, Space, Newline
```

**Complexity:** O(n) where n = number of word elements in hOCR

### Component 2: Layout Reconstruction

**File Location:** `hocr_clean/stages/layout.py`
**Responsibility:** Group tokens into paragraphs, detect repeating headers/footers
**Inputs:** Token list
**Outputs:** Paragraph list, header/footer text set
**Dependencies:** Token from parse stage

```python
class HeaderFooterDetector:
    def detect(self) -> set[str]:
        """Return text appearing in top/bottom 5% on 85%+ of pages."""
        ...

    def is_header_footer(self, token: Token) -> bool:
        """Per-token check; calls self.detect() internally (see hotspot note)."""
        ...

class ParagraphGrouper:
    def group(self) -> list[Paragraph]:
        """Group tokens into Paragraph objects by vertical gaps."""
        ...
```

**Complexity:** O(n). The CLI filters headers with
`[t for t in tokens if not detector.is_header_footer(t)]` (`cli.py:process_file`), and
`is_header_footer()` calls `detect()`. `detect()` depends only on the immutable token list,
so it is now memoized (computed once, reused per token). Previously it rescanned every
margin token on each call, which made the stage O(n²) and the dominant cost of the pipeline.
Memoizing it took the layout stage from ~53 s to ~0.16 s and end-to-end from ~56 s to ~2.9 s
on the 322-page Ashby fixture (measured in [PERFORMANCE.md](./PERFORMANCE.md)).

### Component 3: Hyphenation Fixer

**File Location:** `hocr_clean/stages/hyphenation.py`
**Responsibility:** Rejoin words split across line breaks
**Inputs:** Paragraph list, dictionary
**Outputs:** Paragraph list with merged tokens
**Dependencies:** Dictionary word set

```python
class HyphenationFixer:
    def fix(self, paragraphs: list[Paragraph]) -> list[Paragraph]:
        """Rejoin 'exam-' + 'ple' -> 'example' if in dictionary."""
        ...
```

**Complexity:** O(n) where n = tokens, O(1) dictionary lookup per hyphenated word

### Component 4: Typography Normalizer

**File Location:** `hocr_clean/stages/typography.py`
**Responsibility:** Fix ligatures, normalize quotes, balance punctuation
**Inputs:** Paragraph list
**Outputs:** Paragraph list with normalized text
**Dependencies:** None

```python
class TypographyNormalizer:
    LIGATURE_MAP = {'ﬁ': 'fi', 'ﬂ': 'fl', 'ﬀ': 'ff'}

    def normalize(self, paragraphs: list[Paragraph]) -> list[Paragraph]:
        """Apply character-level typography fixes."""
        ...
```

**Complexity:** O(n) where n = total characters

### Component 5: CDE Decision Table

**File Location:** `hocr_clean/stages/confidence.py`, `hocr_clean/cde/`
**Responsibility:** Apply Coleman Dimensional Encoding for deterministic correction
**Inputs:** Paragraph list, dictionary (domain terms are built into `OCRDimensions.DOMAIN_TERMS`)
**Outputs:** Corrected paragraph list
**Dependencies:** `OCRDimensions`, `CDEDecisionTable`

```python
class OCRDimensions:
    """Define the 5 axes used to build the CDE correction signature."""
    CONF_BINS = {'high': (85, 100), 'medium': (70, 84), 'low': (0, 69)}
    VISUAL_CONFUSIONS = {'1': ['l', 'I', '|'], '0': ['O', 'o', 'Q'], 'm': ['rn', ...], ...}
    LAYOUT_CONTEXT = ['end_of_line', 'start_para', 'mid_line', 'isolated']
    DOMAIN_TERMS = frozenset({'homeostat', 'variety', 'tesseract', ...})  # status: domain_core | generic

class CDEDecisionTable:
    def lookup(self, signature: CDESignature) -> Action:
        """O(1) lookup: (conf_bin, confusion, in_dict, context, domain) -> action"""
        ...
```

The table has exactly 3 × 2 × 2 × 4 × 2 = **96 entries** (verified at runtime via
`CDEDecisionTable.table_size`; an integration test asserts this). Domain status values are
`domain_core` / `generic` in the code (the term set covers the whole Coleman Collection, not
only Ashby).

**Complexity:** O(1) per-token lookup, O(n) total. *(Guarantee — derivable from finite
dimension cardinalities; the 96-entry size is measured.)*

### Component 6: Domain Phrase Corrector

**File Location:** `hocr_clean/stages/domain.py`, `hocr_clean/cde/ocr_patterns.py`
**Responsibility:** Per-token OCR-pattern correction plus multi-word phrase corrections
**Inputs:** Paragraph list, dictionary (corrections built into `get_minimal_corrections()`)
**Outputs:** Corrected paragraph list
**Dependencies:** `re` (standard library), `OCRPatternCorrector`

```python
class DomainPhraseFixer:
    def fix(self, paragraphs: list[Paragraph]) -> list[Paragraph]:
        """Apply per-token pattern corrections, then compiled-regex phrase .sub() loop."""
        ...
```

> **Not Aho-Corasick.** Despite earlier documentation and the unused `pyahocorasick`
> dependency, this stage does **not** build an Aho-Corasick automaton. It compiles each of
> the ~17 phrase corrections to a regex and applies them in a loop of `pattern.sub(...)`
> calls (`domain.py:_fix_paragraph`). Phrase matching is therefore O(n × p) over the
> paragraph text, where p = number of phrase patterns, not the O(n + p + z) an automaton
> would give.

**Complexity:** O(n × p) for the phrase pass (n = text length, p = patterns); per-token
pattern correction is O(n) over tokens. *(Assumption: p is small (~17), so this stage is a
minor share of end-to-end time; on the Ashby fixture it is ~0.11 s.)*

### Component 7: Context Corrector

**File Location:** `hocr_clean/stages/context.py`
**Responsibility:** Fix OCR errors that produced a valid-but-wrong inflected form
(e.g. "furthers" → "further") using corpus word frequencies
**Inputs:** Paragraph list
**Outputs:** Corrected paragraph list
**Dependencies:** `wordfreq`

```python
class ContextCorrector:
    def correct(self, paragraphs: list[Paragraph]) -> list[Paragraph]:
        """Score inflection candidates by frequency, prefer the more common form."""
        ...
```

**Complexity:** O(n) over tokens, with an O(1) `word_frequency()` lookup per candidate.

## SOLID Principles Applied

| Principle | Implementation |
|-----------|----------------|
| **S** (Single Responsibility) | Each stage handles one transformation concern |
| **O** (Open/Closed) | New stages added without modifying existing pipeline |
| **L** (Liskov Substitution) | All stages follow (paragraphs) -> (paragraphs) contract |
| **I** (Interface Segregation) | Stages expose minimal public APIs (fix/normalize/filter) |
| **D** (Dependency Inversion) | CLI depends on stage interfaces, not implementations |

## Dependency Graph

```mermaid
graph TD
    cli["cli.py<br/>Entry point"]
    render["render.py<br/>Markdown output"]

    subgraph stages["stages/"]
        parse["parse.py"]
        layout["layout.py"]
        hyphenation["hyphenation.py"]
        typography["typography.py"]
        confidence["confidence.py"]
        domain["domain.py"]
        context["context.py"]
    end

    subgraph cde["cde/"]
        dimensions["dimensions.py"]
        decision_table["decision_table.py"]
        ocr_patterns["ocr_patterns.py"]
    end

    subgraph external["External"]
        lxml["lxml"]
        wordfreq["wordfreq"]
        re["re (stdlib)"]
    end

    cli --> parse
    cli --> layout
    cli --> hyphenation
    cli --> typography
    cli --> confidence
    cli --> domain
    cli --> context
    cli --> render

    parse --> lxml
    confidence --> dimensions
    confidence --> decision_table
    domain --> ocr_patterns
    domain --> re
    context --> wordfreq
```

## CDE Dimensions

The core CDE application encodes each low-confidence token as a 5-dimensional signature:

| Dimension | Values | Purpose |
|-----------|--------|---------|
| Confidence Bin | high/medium/low | OCR engine certainty |
| Visual Confusion | true/false | Character has known lookalikes |
| Dictionary Status | in_dict/not_in_dict | Word validity check |
| Layout Context | end_of_line/start_para/mid_line/isolated | Position affects error likelihood |
| Domain Status | domain_core/generic | Coleman Collection terms get boosted confidence |

```mermaid
graph LR
    subgraph quantize["Dimension Quantization"]
        conf["conf=72 → medium"]
        visual["'l' → has_confusion"]
        dict["'homeostat' → in_dict"]
        layout["y_gap > 0 → end_of_line"]
        domain["in DOMAIN_TERMS → domain_core"]
    end

    subgraph signature["5-axis Signature"]
        sig["(medium, true, true, end_of_line, domain_core)"]
    end

    subgraph lookup["Decision Table"]
        action["action = keep_with_boost"]
    end

    conf --> sig
    visual --> sig
    dict --> sig
    layout --> sig
    domain --> sig
    sig --> action
```

## Data Flow

```mermaid
flowchart LR
    subgraph input["Input"]
        hocr["hOCR HTML"]
        dict["Dictionary"]
        corrections["Built-in phrase corrections"]
    end

    subgraph stage1["Stage 1"]
        parse["Parse hOCR"]
        tokens["Token Stream"]
    end

    subgraph stage2["Stage 2"]
        headers["Detect Headers"]
        group["Group Paragraphs"]
    end

    subgraph stage3to4["Stages 3-4"]
        hyphen["Fix Hyphenation"]
        typo["Normalize Typography"]
    end

    subgraph stage5["Stage 5: CDE"]
        quantize["Quantize Dimensions"]
        lookup["Table Lookup"]
        apply["Apply Action"]
    end

    subgraph stage6["Stage 6"]
        patterns["Per-token pattern fix"]
        replace["Regex .sub() phrase loop"]
    end

    subgraph output["Output"]
        markdown["Markdown"]
    end

    hocr --> parse
    parse --> tokens
    tokens --> headers
    headers --> group
    group --> hyphen
    dict --> hyphen
    hyphen --> typo
    typo --> quantize
    dict --> quantize
    quantize --> lookup
    lookup --> apply
    apply --> patterns
    corrections --> replace
    patterns --> replace
    replace --> markdown
```

## Scalability Characteristics

| Scale | Bottleneck | Notes |
|-------|------------|-------|
| Small (< 100 pages) | None significant | Sub-second |
| Medium (100-1000 pages) | Parse + render (now the largest stages, both O(n)) | ~2.9 s on the 322-page fixture |
| Large (1000+ pages) | Memory for the full token list (held O(n)) | Stream/batch if memory-bound |

> Since `detect()` was memoized, the layout stage is no longer the bottleneck (it dropped
> from ~96% of end-to-end time to ~6%). The remaining cost is spread across the linear
> stages, led by parse and render (see Component 2 and [PERFORMANCE.md](./PERFORMANCE.md)).

## Trade-Offs

### Decision 1: Pre-computed Decision Table vs. Runtime Heuristics

**Rationale:** CDE encodes all decision logic into a lookup table built at initialization
**Pros:** O(1) lookup per token, deterministic behavior, easy to audit
**Cons:** Table size grows multiplicatively with dimension cardinalities (3×2×2×4×2 = 96
entries here)
**Alternative Considered:** Runtime if-else chains (harder to maintain, same complexity)

### Decision 2: Domain Phrase Correction — Current Implementation

**Status:** The domain stage currently applies phrase corrections with a loop of compiled
`re.sub()` calls (O(n × p)), **not** an Aho-Corasick automaton. With only ~17 phrase
patterns this is not a measured bottleneck, and the layout stage dominates runtime. The
`pyahocorasick` dependency is declared but unused.
**Possible future work:** if the phrase set grows large, replacing the regex loop with an
Aho-Corasick automaton would change phrase matching to O(n + p + z). *(Assumption — not
implemented or measured.)*

---

*Standardized with [chronoboiler](https://github.com/the-chronomancer/chronoboiler) v1.0.0*
