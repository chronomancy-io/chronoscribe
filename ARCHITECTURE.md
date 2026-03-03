# Architecture: Chronoscribe

## System Overview

Chronoscribe is a 6-stage OCR text restoration pipeline that applies Coleman
Dimensional Encoding (CDE) to transform heuristic OCR correction into
deterministic O(1) table lookups. The pipeline processes hOCR HTML from Internet
Archive scans and outputs publication-quality markdown.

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
        cde["Stage 5: CDE Correction<br/>5D Decision Table"]
        domain["Stage 6: Domain<br/>Aho-Corasick Phrases"]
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
    domain --> markdown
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

class ParagraphGrouper:
    def group(self) -> list[Paragraph]:
        """Group tokens into Paragraph objects by vertical gaps."""
        ...
```

**Complexity:** O(n) for grouping, O(m) for header detection where m = margin tokens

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
**Responsibility:** Apply Coleman Dimensional Encoding for intelligent correction
**Inputs:** Paragraph list, dictionary, domain terms
**Outputs:** Corrected paragraph list
**Dependencies:** OCRDimensions, CDE_DecisionTable

```python
class OCRDimensions:
    """Define all 5 dimensions for CDE correction."""
    CONF_BINS = {'high': (85, 100), 'medium': (70, 84), 'low': (0, 69)}
    VISUAL_CONFUSIONS = {'1': ['l', 'I'], '0': ['O'], 'm': ['rn'], ...}
    LAYOUT_CONTEXT = ['end_of_line', 'start_para', 'mid_line', 'isolated']
    DOMAIN_STATUS = {'ashby_core': [...], 'generic': True}

class CDE_DecisionTable:
    def lookup(self, signature: tuple) -> str:
        """O(1) lookup: (conf_bin, confusion, in_dict, context, domain) -> action"""
        ...
```

**Complexity:** O(1) per token lookup, O(n) total

### Component 6: Domain Phrase Corrector

**File Location:** `hocr_clean/stages/domain.py`
**Responsibility:** Multi-pattern matching for domain-specific corrections
**Inputs:** Paragraph list, corrections TSV
**Outputs:** Corrected paragraph list
**Dependencies:** pyahocorasick

```python
class DomainPhraseFixer:
    def fix(self, paragraphs: list[Paragraph]) -> list[Paragraph]:
        """Apply Aho-Corasick automaton for phrase corrections."""
        ...
```

**Complexity:** O(n + p + z) where n = text length, p = patterns, z = matches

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
    end

    subgraph cde["cde/"]
        dimensions["dimensions.py"]
        decision_table["decision_table.py"]
    end

    subgraph external["External"]
        lxml["lxml"]
        ahocorasick["pyahocorasick"]
    end

    cli --> parse
    cli --> layout
    cli --> hyphenation
    cli --> typography
    cli --> confidence
    cli --> domain
    cli --> render

    parse --> lxml
    confidence --> dimensions
    confidence --> decision_table
    domain --> ahocorasick
```

## CDE Dimensions

The core CDE application encodes each low-confidence token as a 5-dimensional signature:

| Dimension | Values | Purpose |
|-----------|--------|---------|
| Confidence Bin | high/medium/low | OCR engine certainty |
| Visual Confusion | true/false | Character has known lookalikes |
| Dictionary Status | in_dict/not_in_dict | Word validity check |
| Layout Context | end_of_line/mid_line/... | Position affects error likelihood |
| Domain Status | ashby_core/generic | Domain terms get boosted confidence |

```mermaid
graph LR
    subgraph quantize["Dimension Quantization"]
        conf["conf=72 → medium"]
        visual["'l' → has_confusion"]
        dict["'homeostat' → in_dict"]
        layout["y_gap > 0 → end_of_line"]
        domain["in ashby_terms → ashby_core"]
    end

    subgraph signature["5D Signature"]
        sig["(medium, true, true, end_of_line, ashby_core)"]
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
        corrections["Domain TSV"]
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
        ahocorasick["AC Automaton"]
        replace["Replace Phrases"]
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
    apply --> ahocorasick
    corrections --> ahocorasick
    ahocorasick --> replace
    replace --> markdown
```

## Scalability Characteristics

| Scale | Bottleneck | Mitigation |
|-------|------------|------------|
| Small (< 100 pages) | None | Direct processing |
| Medium (100-1000 pages) | Memory for token list | Stream processing possible |
| Large (1000+ pages) | I/O bandwidth | Batch parallelization |

## Trade-Offs

### Decision 1: Pre-computed Decision Table vs. Runtime Heuristics

**Rationale:** CDE encodes all decision logic into a lookup table built at initialization
**Pros:** O(1) lookup per token, deterministic behavior, easy to audit
**Cons:** Table size grows exponentially with dimensions (3×2×2×4×2 = 96 entries)
**Alternative Considered:** Runtime if-else chains (harder to maintain, same complexity)

### Decision 2: Aho-Corasick for Domain Phrases

**Rationale:** Multi-pattern matching in O(n + p + z) vs. O(n × p) for naive search
**Pros:** Scales to thousands of domain corrections
**Cons:** Automaton construction overhead, memory for state machine
**Alternative Considered:** Regex alternation (exponential blowup with many patterns)

### Decision 3: Split-Stack Data Structure

**Rationale:** Tokens use separate LSB/MSB arrays for bbox coordinates
**Pros:** Cache-friendly iteration when scanning by position only
**Cons:** More complex access patterns
**Alternative Considered:** Struct-of-arrays (marginal benefit for this scale)

---

*Standardized with [chronoboiler](https://github.com/the-chronomancer/chronoboiler) v1.0.0*
