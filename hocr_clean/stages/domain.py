"""Stage 6: Domain-Specific Correction using CDE Pattern Matching.

This stage applies two types of corrections:
1. Pattern-based: Systematic OCR confusion patterns (li→H, rn→m, etc.)
2. Phrase-based: Multi-word domain phrases that need explicit mapping

The pattern-based approach is CDE-native: we define the dimensions
(confusion patterns) and use dictionary validation as the decision table.
"""

from __future__ import annotations

from pathlib import Path

from hocr_clean.cde.ocr_patterns import OCRPatternCorrector, get_minimal_corrections
from hocr_clean.stages.layout import Paragraph
from hocr_clean.stages.parse import BBox, Token, TokenKind


def _boundary_ok(before: str, after: str, mode: str) -> bool:
    """Check the characters flanking a match against the boundary mode.

    ``phrase``: no boundary requirement. ``word``: a word boundary on each side
    (word character = letter, digit, or underscore). ``nonalpha``: neither side
    may be an ASCII letter.
    """
    if mode == "phrase":
        return True
    if mode == "word":
        b = before == "" or not (before.isalnum() or before == "_")
        a = after == "" or not (after.isalnum() or after == "_")
        return b and a
    b = before == "" or not (before.isascii() and before.isalpha())
    a = after == "" or not (after.isascii() and after.isalpha())
    return b and a


def _replace_phrase(text: str, bad: str, good: str, mode: str) -> str:
    """Replace ``bad`` with ``good`` case-insensitively, honoring word boundaries.

    Matches are found leftmost and replaced without overlapping.
    """
    needle = bad.lower()
    if not needle:
        return text
    low = text.lower()
    width = len(needle)
    out: list[str] = []
    i = 0
    while True:
        j = low.find(needle, i)
        if j < 0:
            out.append(text[i:])
            return "".join(out)
        before = text[j - 1] if j > 0 else ""
        after = text[j + width] if j + width < len(text) else ""
        if _boundary_ok(before, after, mode):
            out.append(text[i:j])
            out.append(good)
            i = j + width
        else:
            out.append(text[i : j + 1])
            i = j + 1


class DomainPhraseFixer:
    """Apply domain-specific corrections using CDE pattern matching.

    Combines two correction strategies:
    1. OCRPatternCorrector: Systematic patterns validated against dictionary
    2. Phrase corrections: Multi-word phrases loaded from file or defaults
    """

    def __init__(
        self,
        corrections: dict[str, str] | Path | str | None = None,
        dict_set: set[str] | None = None,
    ) -> None:
        """Initialize fixer.

        Args:
            corrections: Optional phrase corrections (dict or TSV file path)
            dict_set: Dictionary for pattern-based correction validation
        """
        self.dict_set = dict_set or set()

        # Pattern-based corrector (CDE approach)
        self.pattern_corrector = (
            OCRPatternCorrector(self.dict_set) if self.dict_set else None
        )

        # Phrase corrections (explicit mappings)
        self.phrase_corrections: dict[str, str] = get_minimal_corrections()

        # Load additional corrections from file if provided
        if corrections is not None:
            if isinstance(corrections, dict):
                self.phrase_corrections.update(corrections)
            else:
                self._load_from_file(Path(corrections))

        # Build phrase-correction rules: (bad, good, boundary mode).
        self._phrase_rules: list[tuple[str, str, str]] = []
        self._compile_patterns()

    def _load_from_file(self, path: Path) -> None:
        """Load phrase corrections from TSV file."""
        if not path.exists():
            return

        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue

                parts = line.split("\t")
                if len(parts) >= 2:
                    bad, good = parts[0], parts[1]
                    self.phrase_corrections[bad] = good

    def _compile_patterns(self) -> None:
        """Build the phrase-correction rules with their boundary modes."""
        for bad, good in self.phrase_corrections.items():
            if " " in bad:
                mode = "phrase"  # multi-word phrases have natural boundaries
            elif len(bad) <= 4:
                mode = "word"  # short patterns need strict word boundaries
            else:
                mode = "nonalpha"  # longer patterns must not abut ASCII letters
            self._phrase_rules.append((bad, good, mode))

        # Apply longer replacements first.
        self._phrase_rules.sort(key=lambda rule: len(rule[1]), reverse=True)

    def fix(self, paragraphs: list[Paragraph]) -> list[Paragraph]:
        """Apply corrections to all paragraphs.

        Args:
            paragraphs: List of paragraphs to process

        Returns:
            List of corrected paragraphs
        """
        result: list[Paragraph] = []

        for para in paragraphs:
            corrected = self._fix_paragraph(para)
            result.append(corrected)

        return result

    def _fix_paragraph(self, para: Paragraph) -> Paragraph:
        """Apply corrections to a single paragraph.

        Strategy:
        1. First apply pattern-based corrections to individual tokens
        2. Then apply phrase corrections to the full text

        Args:
            para: Paragraph to process

        Returns:
            Corrected paragraph
        """
        if not para.tokens:
            return para

        # Step 1: Pattern-based token correction
        corrected_tokens = self._correct_tokens_with_patterns(para.tokens)

        # Step 2: Phrase corrections on reconstructed text
        text = " ".join(t.text for t in corrected_tokens)
        original_text = text

        for bad, good, mode in self._phrase_rules:
            text = _replace_phrase(text, bad, good, mode)

        # If phrase corrections changed text, re-tokenize
        if text != original_text:
            corrected_tokens = self._retokenize(text, corrected_tokens)

        return Paragraph(corrected_tokens)

    def _correct_tokens_with_patterns(self, tokens: list[Token]) -> list[Token]:
        """Apply OCR pattern corrections to individual tokens.

        Args:
            tokens: List of tokens

        Returns:
            List of corrected tokens
        """
        if not self.pattern_corrector:
            return tokens

        result: list[Token] = []

        for token in tokens:
            # Only try to correct Word tokens
            if token.kind != TokenKind.Word:
                result.append(token)
                continue

            # Try pattern-based correction
            corrected = self.pattern_corrector.correct_word(token.text)

            if corrected and corrected != token.text:
                # Create corrected token
                new_token = Token(
                    text=corrected,
                    conf=max(token.conf, 75.0),  # Boost confidence
                    bbox=token.bbox,
                    page=token.page,
                    kind=token.kind,
                    para_id=getattr(token, "para_id", ""),
                )
                result.append(new_token)
            else:
                result.append(token)

        return result

    def _retokenize(self, text: str, original_tokens: list[Token]) -> list[Token]:
        """Re-tokenize corrected text preserving metadata."""
        if not original_tokens:
            return []

        new_words = text.split()
        new_tokens: list[Token] = []

        ref_token = original_tokens[0]
        avg_conf = sum(t.conf for t in original_tokens) / len(original_tokens)

        total_chars = sum(len(t.text) for t in original_tokens)
        total_width = sum(t.bbox.width for t in original_tokens)
        char_width = total_width / total_chars if total_chars > 0 else 10

        current_x = original_tokens[0].bbox.x0
        current_y = original_tokens[0].bbox.y0
        line_height = original_tokens[0].bbox.height

        for word in new_words:
            word_width = int(len(word) * char_width)

            new_token = Token(
                text=word,
                conf=avg_conf,
                bbox=BBox(
                    x0=current_x,
                    y0=current_y,
                    x1=current_x + word_width,
                    y1=current_y + line_height,
                ),
                page=ref_token.page,
                kind=TokenKind.Word,
            )
            new_tokens.append(new_token)
            current_x += word_width + int(char_width * 0.5)

        return new_tokens

    @property
    def pattern_count(self) -> int:
        """Return number of correction patterns loaded."""
        return len(self.phrase_corrections)
