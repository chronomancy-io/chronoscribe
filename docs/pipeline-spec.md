# HOCR Cleaning Pipeline: End-to-End Implementation Plan

## Coleman Dimensional Encoding Applied to OCR Text Restoration

**Target:** Ship minimal viable pipeline in 3 weeks. Processable to production in 2 months.

---

## Phase 1: Foundation (Week 1) — Stages 1-2

### Stage 1: hOCR Parser → Token Stream

**Objective:** Parse raw hOCR HTML, emit confidence-annotated tokens in reading order.

**Implementation:**

```python

# hocr_clean/stages/parse.py

from lxml import html as lxml_html
import re

class HocrTokenizer:
    def __init__(self):
        self.tokens = []
        self.current_page = None

    def parse(self, hocr_html_string):
        """Parse hOCR HTML string, return list of Token objects."""
        tree = lxml_html.fromstring(hocr_html_string)

        # Walk tree, extract ocrx_word elements
        for word_elem in tree.xpath('//*[@class="ocrx_word"]'):
            token = self._extract_token(word_elem)
            if token:
                self.tokens.append(token)

        # Sort by reading order: page, y, x
        self.tokens.sort(key=lambda t: (t.page, t.bbox.y0, t.bbox.x0))
        return self.tokens

    def _extract_token(self, elem):
        """Extract text, confidence, bbox from a single word element."""
        text = elem.text_content().strip()
        if not text:
            return None

        # Parse title attribute: "bbox x0 y0 x1 y1; x_wconf 94"
        title = elem.get('title', '')
        bbox_match = re.search(r'bbox (\d+) (\d+) (\d+) (\d+)', title)
        conf_match = re.search(r'x_wconf (\d+)', title)

        if not bbox_match:
            return None

        bbox = BBox(
            int(bbox_match.group(1)),
            int(bbox_match.group(2)),
            int(bbox_match.group(3)),
            int(bbox_match.group(4))
        )

        conf = int(conf_match.group(1)) if conf_match else 50.0

        # Extract page id from parent hierarchy
        page_id = self._get_page_id(elem)

        return Token(
            text=text,
            conf=float(conf),
            bbox=bbox,
            page=page_id,
            kind=TokenKind.Word
        )

    def _get_page_id(self, elem):
        """Walk up tree to find ocr_page, extract page number."""
        parent = elem.getparent()
        while parent is not None:
            if 'ocr_page' in parent.get('class', ''):
                title = parent.get('title', '')
                match = re.search(r'ppageno (\d+)', title)
                return int(match.group(1)) if match else 0
            parent = parent.getparent()
        return 0

# Data models
from dataclasses import dataclass
from enum import Enum

@dataclass
class BBox:
    x0: int
    y0: int
    x1: int
    y1: int

class TokenKind(Enum):
    Word = "word"
    Punct = "punct"
    Space = "space"
    Newline = "newline"

@dataclass
class Token:
    text: str
    conf: float
    bbox: BBox
    page: int
    kind: TokenKind

```text

**Testing:**

```python

# tests/test_parse.py
import unittest
from hocr_clean.stages.parse import HocrTokenizer

class TestHocrTokenizer(unittest.TestCase):
    def test_parse_single_word(self):
        hocr = '''
        <div class="ocr_page" id="page_1" title="bbox 0 0 1000 1000; ppageno 1">
            <span class="ocrx_word" title="bbox 100 100 200 120; x_wconf 95">Example</span>
        </div>
        '''
        tokenizer = HocrTokenizer()
        tokens = tokenizer.parse(hocr)

        assert len(tokens) == 1
        assert tokens[0].text == "Example"
        assert tokens[0].conf == 95.0
        assert tokens[0].bbox.x0 == 100

```text

**Effort:** 1 day (parsing is straightforward with lxml)

---

### Stage 2: Layout Reconstruction (Paragraphs + Header Removal)

**Objective:** Group tokens into logical paragraphs. Detect and strip repeating headers/footers.

**Implementation:**

```python

# hocr_clean/stages/layout.py

from collections import Counter

class HeaderFooterDetector:
    def __init__(self, tokens, margin_threshold=100):
        """Detect headers/footers by frequency in top/bottom 5% of pages."""
        self.tokens = tokens
        self.margin_threshold = margin_threshold
        self.page_height = self._estimate_page_height()

    def detect(self):
        """Return set of text strings that appear in top/bottom margin on 85%+ of pages."""
        top_tokens = [t for t in self.tokens if t.bbox.y0 < self.page_height * 0.05]
        bottom_tokens = [t for t in self.tokens if t.bbox.y0 > self.page_height * 0.95]

        margin_tokens = top_tokens + bottom_tokens
        text_counts = Counter(t.text for t in margin_tokens)
        total_pages = max(t.page for t in self.tokens)

        headers = set()
        for text, count in text_counts.items():
            if count / total_pages > 0.85:
                headers.add(text)

        return headers

    def _estimate_page_height(self):
        """Estimate typical page height from bbox distribution."""
        y_values = [t.bbox.y1 for t in self.tokens]
        return max(y_values) if y_values else 1000

class ParagraphGrouper:
    def __init__(self, tokens, line_height_estimate=50):
        self.tokens = tokens
        self.line_height = line_height_estimate

    def group(self):
        """Group tokens into Paragraph objects."""
        paragraphs = []
        current_para = []

        for i, token in enumerate(self.tokens):
            current_para.append(token)

            # Check if next token is far away vertically or on new page
            if i + 1 < len(self.tokens):
                next_token = self.tokens[i + 1]

                if self._should_break(token, next_token):
                    paragraphs.append(Paragraph(current_para.copy()))
                    current_para.clear()
            else:
                # End of tokens
                if current_para:
                    paragraphs.append(Paragraph(current_para))

        return paragraphs

    def _should_break(self, token, next_token):
        """Determine if we should break paragraph between these tokens."""
        # New page
        if next_token.page != token.page:
            return True

        # Large vertical gap (2x line height)
        y_gap = next_token.bbox.y0 - token.bbox.y1
        if y_gap > self.line_height * 2:
            return True

        # Significant left-margin change
        left_diff = abs(next_token.bbox.x0 - token.bbox.x0)
        if left_diff > 50:
            return True

        return False

@dataclass
class Paragraph:
    tokens: list  # List of Token objects

```text

**Testing:**

```python

# tests/test_layout.py
def test_header_detection():
    tokens = [
        Token("An", 95, BBox(100, 10, 150, 30), 1, TokenKind.Word),
        Token("Introduction", 94, BBox(160, 10, 280, 30), 1, TokenKind.Word),
        Token("Body", 92, BBox(100, 100, 150, 120), 1, TokenKind.Word),
        # Repeat on page 2
        Token("An", 95, BBox(100, 10, 150, 30), 2, TokenKind.Word),
        Token("Introduction", 94, BBox(160, 10, 280, 30), 2, TokenKind.Word),
    ]
    detector = HeaderFooterDetector(tokens)
    headers = detector.detect()
    assert "An" in headers
    assert "Introduction" in headers
    assert "Body" not in headers

```text

**Effort:** 1 day

---

## Phase 2: Text Cleanup (Week 2) — Stages 3-4

### Stage 3: Hyphenation & Segmentation

**Objective:** Rejoin words split across line breaks. Fix obvious segmentation errors.

**Implementation:**

```python

# hocr_clean/stages/hyphenation.py

class HyphenationFixer:
    def __init__(self, dictionary_file):
        """Load dictionary for word validation."""
        with open(dictionary_file, 'r') as f:
            self.dict = set(line.strip().lower() for line in f)

    def fix(self, paragraphs):
        """Fix hyphenation in paragraph tokens."""
        fixed_paragraphs = []

        for para in paragraphs:
            fixed_tokens = self._fix_paragraph(para.tokens)
            fixed_paragraphs.append(Paragraph(fixed_tokens))

        return fixed_paragraphs

    def _fix_paragraph(self, tokens):
        """Process a single paragraph's tokens."""
        result = []
        i = 0

        while i < len(tokens):
            token = tokens[i]

            # Check for end-of-line hyphen
            if token.text.endswith('-') and i + 1 < len(tokens):
                next_token = tokens[i + 1]
                candidate = token.text[:-1] + next_token.text

                if candidate.lower() in self.dict:
                    # Merge
                    merged = Token(
                        text=candidate,
                        conf=(token.conf + next_token.conf) / 2.0,
                        bbox=BBox(token.bbox.x0, token.bbox.y0,
                                 next_token.bbox.x1, next_token.bbox.y1),
                        page=token.page,
                        kind=TokenKind.Word
                    )
                    result.append(merged)
                    i += 2
                    continue

            result.append(token)
            i += 1

        return result

```text

**Dictionary source:** Use `words.txt` (UNIX word list) or build from Ashby + domain terms.

**Effort:** 1 day

---

### Stage 4: Typography Normalization

**Objective:** Fix ligatures, quotes, dashes, ellipses.

**Implementation:**

```python

# hocr_clean/stages/typography.py

class TypographyNormalizer:
    def normalize(self, paragraphs):
        """Apply typography fixes to all paragraphs."""
        normalized = []

        for para in paragraphs:
            normalized_tokens = [self._normalize_token(t) for t in para.tokens]
            # Apply quote balancing across whole paragraph
            normalized_tokens = self._balance_quotes(normalized_tokens)
            normalized.append(Paragraph(normalized_tokens))

        return normalized

    def _normalize_token(self, token):
        """Fix character-level issues in a single token."""
        text = token.text

        # Ligatures
        ligature_map = {'ﬁ': 'fi', 'ﬂ': 'fl', 'ﬀ': 'ff'}
        for lig, replacement in ligature_map.items():
            text = text.replace(lig, replacement)

        # Quote normalization (preserve, make consistent)
        text = text.replace(''', "'").replace(''', "'")
        text = text.replace('"', '"').replace('"', '"')

        # Dash normalization
        # -- → em-dash (context dependent)
        # - between words → hyphen

        return Token(text=text, conf=token.conf, bbox=token.bbox,
                    page=token.page, kind=token.kind)

    def _balance_quotes(self, tokens):
        """Simple quote balancing: track open/close state."""
        open_quote = False

        for token in tokens:
            # Count quotes in token
            for i, ch in enumerate(token.text):
                if ch in ('"', "'"):
                    if open_quote:
                        # Replace with closing quote
                        token.text = (token.text[:i] +
                                     ('"' if ch == '"' else ''') +
                                     token.text[i+1:])
                    else:
                        token.text = (token.text[:i] +
                                     ('"' if ch == '"' else ''') +
                                     token.text[i+1:])
                    open_quote = not open_quote

        return tokens

```text

**Effort:** 1 day

---

## Phase 3: Intelligent Correction (Week 3) — Stages 5-6

### Stage 5: Confidence-Based Correction (CDE Decision Table)

**Objective:** Implement the CDE decision table from Stage 5.

**Implementation:**

```python

# hocr_clean/cde/dimensions.py

class OCRDimensions:
    """Define all 5 dimensions for CDE correction."""

    CONF_BINS = {
        'high': (85, 100),
        'medium': (70, 84),
        'low': (0, 69),
    }

    VISUAL_CONFUSIONS = {
        '1': ['l', 'I'],
        '0': ['O'],
        'm': ['rn'],
        'l': ['1', 'I'],
        'I': ['l', '1'],
        'O': ['0'],
        'a': ['d'],
        'e': ['c'],
    }

    LAYOUT_CONTEXT = ['end_of_line', 'start_para', 'mid_line', 'isolated']

    DOMAIN_STATUS = {
        'ashby_core': ['homeostat', 'variety', 'regulator', 'feedback',
                      'requisite', 'deviation', 'system'],
        'generic': True
    }

# hocr_clean/cde/decision_table.py

class CDE_DecisionTable:
    """Pre-computed decision rules for OCR correction."""

    def __init__(self, dict_set, ashby_terms):
        self.dict = dict_set
        self.ashby_terms = ashby_terms
        self.table = self._build_table()

    def _build_table(self):
        """Create lookup table for (conf_bin, confusion, in_dict, context, domain) -> action."""
        table = {}

        for conf_bin in ['high', 'medium', 'low']:
            for confusion in [True, False]:
                for in_dict in [True, False]:
                    for context in OCRDimensions.LAYOUT_CONTEXT:
                        for domain in ['ashby_core', 'generic']:
                            key = (conf_bin, confusion, in_dict, context, domain)
                            action = self._decide(conf_bin, confusion, in_dict, context, domain)
                            table[key] = action

        return table

    def _decide(self, conf_bin, confusion, in_dict, context, domain):
        """Ground truth decision logic."""
        # High confidence: always trust
        if conf_bin == 'high':
            return 'keep'

        # Medium confidence + in dict: likely valid rare word
        if conf_bin == 'medium' and in_dict:
            return 'keep'

        # Low confidence + not in dict + visual confusion
        if conf_bin == 'low' and not in_dict and confusion:
            return 'attempt_fix'

        # Ashby domain terms: boost confidence
        if domain == 'ashby_core' and conf_bin in ['low', 'medium']:
            return 'keep_with_boost'

        # Default
        return 'keep'

    def lookup(self, signature):
        """O(1) lookup."""
        return self.table.get(signature, 'keep')

# hocr_clean/stages/confidence.py

class CDE_HighConfidenceFilter:
    """Stage 5 using CDE."""

    def __init__(self, dict_set, ashby_terms):
        self.dict = dict_set
        self.ashby_terms = ashby_terms
        self.decision_table = CDE_DecisionTable(dict_set, ashby_terms)
        self.conf_threshold = 85

    def filter(self, paragraphs):
        """Apply CDE correction."""
        result = []

        for para in paragraphs:
            corrected_tokens = self._filter_paragraph(para.tokens)
            result.append(Paragraph(corrected_tokens))

        return result

    def _filter_paragraph(self, tokens):
        """Process tokens through CDE decision table."""
        output = []

        for i, token in enumerate(tokens):
            if token.conf >= self.conf_threshold:
                output.append(token)
                continue

            # Quantize dimensions
            conf_bin = self._quantize_conf(token.conf)
            confusion = self._has_visual_confusion(token.text)
            in_dict = token.text.lower() in self.dict
            context = self._infer_context(token, i, tokens)
            domain = 'ashby_core' if token.text.lower() in self.ashby_terms else 'generic'

            signature = (conf_bin, confusion, in_dict, context, domain)
            action = self.decision_table.lookup(signature)

            if action == 'keep':
                output.append(token)
            elif action == 'attempt_fix':
                fixed = self._find_best_candidate(token)
                output.append(fixed if fixed else token)
            elif action == 'keep_with_boost':
                token.conf = max(token.conf, 75.0)  # Mark as validated
                output.append(token)

        return output

    def _quantize_conf(self, conf):
        if conf >= 85:
            return 'high'
        elif conf >= 70:
            return 'medium'
        else:
            return 'low'

    def _has_visual_confusion(self, text):
        """Check if any character has known visual confusion."""
        from hocr_clean.cde.dimensions import OCRDimensions
        return any(ch in OCRDimensions.VISUAL_CONFUSIONS for ch in text)

    def _infer_context(self, token, idx, tokens):
        """Simple context: is token at end of line?"""
        if idx + 1 < len(tokens):
            next_token = tokens[idx + 1]
            if next_token.bbox.y0 > token.bbox.y1:  # Vertical drop
                return 'end_of_line'
        return 'mid_line'

    def _find_best_candidate(self, token):
        """Generate candidates and pick best."""
        candidates = []

        for ch_idx in range(len(token.text)):
            for candidate_ch in 'abcdefghijklmnopqrstuvwxyz':
                candidate = token.text[:ch_idx] + candidate_ch + token.text[ch_idx+1:]
                if candidate.lower() in self.dict:
                    candidates.append(candidate)

        if len(candidates) == 1:
            return Token(text=candidates[0], conf=75.0, bbox=token.bbox,
                        page=token.page, kind=token.kind)

        return None

```text

**Effort:** 2 days (decision table logic + testing)

---

### Stage 6: Domain-Specific Phrase Correction

**Objective:** Aho-Corasick multi-pattern matching for Ashby terms.

**Implementation:**

```python

# hocr_clean/stages/domain.py

import pyahocorasick

class DomainPhraseFixer:
    def __init__(self, corrections_file):
        """Load domain corrections from TSV: bad_phrase \t good_phrase"""
        self.automaton = pyahocorasick.Automaton()
        self.corrections = {}

        with open(corrections_file, 'r') as f:
            for line in f:
                bad, good = line.strip().split('\t')
                self.automaton.add_word(bad, (bad, good))
                self.corrections[bad] = good

        self.automaton.make_finite()

    def fix(self, paragraphs):
        """Apply domain-specific corrections."""
        result = []

        for para in paragraphs:
            # Reconstruct text from tokens (with spaces)
            text = ' '.join(t.text for t in para.tokens)

            # Run AC automaton
            corrected_text = text
            for end_idx, (bad_phrase, good_phrase) in self.automaton.iter(text):
                start_idx = end_idx - len(bad_phrase) + 1
                corrected_text = (corrected_text[:start_idx] + good_phrase +
                                corrected_text[end_idx+1:])

            # Re-tokenize and create new paragraph
            corrected_tokens = self._retokenize(corrected_text, para.tokens)
            result.append(Paragraph(corrected_tokens))

        return result

    def _retokenize(self, text, original_tokens):
        """Best-effort retokenization after correction."""
        # Simple: split on spaces, try to match to original tokens
        new_words = text.split()
        # ... (alignment logic)
        return new_tokens

```text

**Domain corrections file (data/ashby_corrections.tsv):**

```text
requisite varlety  requisite variety
variiety  variety
feed-back  feedback
error-controled  error-controlled
homeostat  homeostat
self-regulating  self-regulating

```text

**Effort:** 1 day

---

## Phase 4: Integration & Output (Final Days) — Rendering + CLI

### Markdown Renderer

**Implementation:**

```python

# hocr_clean/render.py

class MarkdownRenderer:
    def render(self, paragraphs):
        """Convert Paragraph objects to Markdown."""
        output = []

        for para in paragraphs:
            text = ' '.join(t.text for t in para.tokens)

            # Heuristic: if very short and all caps, treat as heading
            if len(para.tokens) < 10 and all(t.text.isupper() for t in para.tokens):
                output.append(f"## {text}\n")
            else:
                output.append(f"{text}\n\n")

        return ''.join(output).strip()

```text

---

### CLI Entrypoint

**Implementation:**

```python

# hocr_clean/cli.py

import argparse
from hocr_clean.stages import parse, layout, hyphenation, typography, confidence, domain
from hocr_clean.render import MarkdownRenderer

def main():
    parser = argparse.ArgumentParser(description='Clean hOCR to readable Markdown')
    parser.add_argument('hocr_file', help='Input hOCR HTML file')
    parser.add_argument('--output', '-o', default='output.md', help='Output Markdown file')
    parser.add_argument('--dict', default='data/dict.txt', help='Dictionary file')
    parser.add_argument('--domain', default='data/ashby_corrections.tsv', help='Domain corrections')

    args = parser.parse_args()

    # Stage 1: Parse
    with open(args.hocr_file, 'r') as f:
        hocr_html = f.read()

    tokenizer = parse.HocrTokenizer()
    tokens = tokenizer.parse(hocr_html)

    # Stage 2: Layout
    detector = layout.HeaderFooterDetector(tokens)
    headers = detector.detect()
    tokens = [t for t in tokens if t.text not in headers]

    grouper = layout.ParagraphGrouper(tokens)
    paragraphs = grouper.group()

    # Stage 3: Hyphenation
    hyphen_fixer = hyphenation.HyphenationFixer(args.dict)
    paragraphs = hyphen_fixer.fix(paragraphs)

    # Stage 4: Typography
    typo_normalizer = typography.TypographyNormalizer()
    paragraphs = typo_normalizer.normalize(paragraphs)

    # Stage 5: Confidence
    with open(args.dict, 'r') as f:
        dict_set = set(line.strip().lower() for line in f)
    ashby_terms = {'requisite', 'variety', 'homeostat', 'regulator', 'feedback'}

    cde_filter = confidence.CDE_HighConfidenceFilter(dict_set, ashby_terms)
    paragraphs = cde_filter.filter(paragraphs)

    # Stage 6: Domain
    domain_fixer = domain.DomainPhraseFixer(args.domain)
    paragraphs = domain_fixer.fix(paragraphs)

    # Render
    renderer = MarkdownRenderer()
    markdown = renderer.render(paragraphs)

    # Write
    with open(args.output, 'w') as f:
        f.write(markdown)

    print(f"✅ Wrote {args.output}")

if __name__ == '__main__':
    main()

```text

**Usage:**

```bash
python -m hocr_clean.cli \
  mathematicalanalysisoflog00boolerich_hocr.html \
  -o boole_analysis.md \
  --dict data/dict.txt \
  --domain data/ashby_corrections.tsv

```text

**Effort:** 1 day

---

## Project Structure

```text
hocr-clean/
├── hocr_clean/
│   ├── __init__.py
│   ├── cli.py                  # Entry point
│   ├── render.py               # Markdown output
│   ├── stages/
│   │   ├── parse.py            # Stage 1
│   │   ├── layout.py           # Stage 2
│   │   ├── hyphenation.py      # Stage 3
│   │   ├── typography.py       # Stage 4
│   │   └── confidence.py       # Stage 5
│   │   └── domain.py           # Stage 6
│   └── cde/
│       ├── dimensions.py       # Dimensional definitions
│       └── decision_table.py   # CDE lookup table
├── data/
│   ├── dict.txt                # English word list
│   ├── ashby_terms.txt         # Domain vocabulary
│   └── ashby_corrections.tsv   # OCR error mappings
├── tests/
│   ├── test_parse.py
│   ├── test_layout.py
│   ├── test_confidence.py
│   └── test_integration.py
├── requirements.txt            # lxml, pyahocorasick
└── README.md

```text

---

## Data Files Required

### data/dict.txt
Source: UNIX word list + frequency corpus (hunspell, aspell)

```text
the
of
and
...
homeostat
variety
requisite

```text

### data/ashby_corrections.tsv
Mine from test runs on actual Ashby hOCR:

```text
requisite varlety  requisite variety
variiety  variety
feed-back  feedback
error-controled  error-controlled

```text

---

## Testing Strategy

**Unit tests:** Each stage gets isolated test (mock Token/Paragraph objects)
**Integration test:** Feed 10-page hOCR sample through full pipeline, manually verify output
**Regression test:** Store ground-truth outputs, diff against regression on changes

```bash
pytest tests/

# Expected: 30+ unit tests passing, <1% error rate on integration

```text

---

## Timeline

| Week | Phase | Deliverable |
|------|-------|-------------|
| 1 | Foundation | Stages 1-2 (parsing + layout) |
| 2 | Cleanup | Stages 3-4 (hyphenation + typography) |
| 3 | Intelligence | Stages 5-6 (CDE + domain), CLI, basic testing |
| 4 | Polish | Fix bugs from test runs, build domain corrections file, deploy |

**Milestone:** By end of Week 3, you have a working CLI that produces publishable output.

---

## Success Metrics

- ✅ CER < 1% (Character Error Rate on test books)
- ✅ WER < 2% (Word Error Rate)
- ✅ Processing speed: 2–5 sec/book (300 pages)
- ✅ No false positives in correction (over-correction rate < 0.5%)
- ✅ 100% uptime (no crashes on malformed hOCR)

---

## Next Steps

1. Set up repo with basic structure above
2. Implement Stage 1 (hOCR parser) + unit tests
3. Test on Boole 82-page sample — debug parsing
4. Implement Stages 2–4 incrementally
5. Build CDE decision table once stages 2–4 are solid
6. Mine domain corrections from real test runs
7. Ship MVP CLI

**You are armed. Build.**
