"""Stage 2: Layout Reconstruction - Group tokens into paragraphs, detect headers/footers.

Now respects paragraph boundaries from hOCR structure (ParaBreak tokens) for
proper reading order in multi-column and complex layouts.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from hocr_clean.stages.parse import Token, TokenKind


@dataclass
class Paragraph:
    """A paragraph consisting of a list of tokens."""

    tokens: list[Token] = field(default_factory=list)

    @property
    def text(self) -> str:
        """Return concatenated text of all tokens."""
        return " ".join(t.text for t in self.tokens if t.kind != TokenKind.ParaBreak)

    @property
    def avg_confidence(self) -> float:
        """Return average confidence of tokens in paragraph."""
        real_tokens = [t for t in self.tokens if t.kind != TokenKind.ParaBreak]
        if not real_tokens:
            return 0.0
        return sum(t.conf for t in real_tokens) / len(real_tokens)

    @property
    def page(self) -> int:
        """Return page number of first token."""
        return self.tokens[0].page if self.tokens else 0

    def __len__(self) -> int:
        """Return number of tokens."""
        return len([t for t in self.tokens if t.kind != TokenKind.ParaBreak])


class HeaderFooterDetector:
    """Detect repeating headers and footers based on position and frequency."""

    def __init__(
        self,
        tokens: list[Token],
        margin_threshold: float = 0.05,
        frequency_threshold: float = 0.85,
        min_repeated_pages: int = 2,
    ) -> None:
        """Initialize detector.

        Args:
            tokens: List of all tokens
            margin_threshold: Fraction of page height for margin detection (default 5%)
            frequency_threshold: Minimum frequency across pages to be considered header (default 85%)
            min_repeated_pages: Minimum number of pages a margin token must appear on to be treated
                as a local running header/footer (default 2). This catches section-running headers
                like "PREFACE" that only span a few pages.
        """
        self.tokens = tokens
        self.margin_threshold = margin_threshold
        self.frequency_threshold = frequency_threshold
        self.min_repeated_pages = min_repeated_pages
        self.page_heights = self._estimate_page_heights()
        self.default_page_height = max(self.page_heights.values(), default=1000)
        self._headers_cache: set[str] | None = None

    def is_header_footer(self, token: Token) -> bool:
        """Return True if token should be removed as header/footer/page-number noise.

        This is intentionally **position-aware**: a word that appears in headers should only
        be removed when it appears in the margin on a page, never from body text.
        """
        if not self._in_margins(token):
            return False

        text = token.text.strip()
        if not text:
            return False

        # Always remove page numbers in margins (arabic or roman numerals).
        if self._is_page_number(text):
            return True

        # Remove detected header/footer tokens (computed over all pages).
        return text in self.detect()

    def detect(self) -> set[str]:
        """Return set of text strings that appear in margins on many pages.

        The result depends only on the immutable token list supplied at
        construction, so it is computed once and cached. ``is_header_footer``
        calls this once per token, which previously made header removal O(n^2);
        the cache makes it O(n) overall.

        Returns:
            Set of header/footer text strings to remove
        """
        if self._headers_cache is None:
            self._headers_cache = self._compute_headers()
        return self._headers_cache

    def _compute_headers(self) -> set[str]:
        """Scan all margin tokens once and derive the header/footer text set."""
        if not self.tokens:
            return set()

        # Find tokens in top/bottom margins
        margin_tokens = [t for t in self.tokens if self._in_margins(t)]

        # Count on a per-page basis (not per-occurrence). This avoids overweighting repeated tokens
        # on a single page and helps represent "appears on N pages" accurately.
        pages_by_text: dict[str, set[int]] = {}
        for t in margin_tokens:
            text = t.text.strip()
            if not text:
                continue
            pages_by_text.setdefault(text, set()).add(t.page)

        # Get total number of pages (count unique page indices).
        total_pages = len({t.page for t in self.tokens}) or 1

        # Find text that appears on most pages, plus short-run running headers/footers.
        headers: set[str] = set()
        for text, pages in pages_by_text.items():
            # Skip page numbers here; those are handled separately in is_header_footer().
            if self._is_page_number(text):
                continue

            # Skip very short text (often noise), unless it's a strong running header token.
            if len(text) < 3:
                continue

            page_count = len(pages)
            freq = page_count / total_pages

            # Global headers/footers (e.g., title running header across whole book).
            if freq >= self.frequency_threshold:
                headers.add(text)
                continue

            # Local running headers/footers (e.g., "PREFACE" repeated over a handful of pages).
            # Require:
            # - appears on at least 2 pages
            # - looks like a header token (all caps alpha, no digits, not mostly punctuation)
            if (
                page_count >= self.min_repeated_pages
                and self._looks_like_running_header(text)
            ):
                headers.add(text)

        return headers

    def _in_margins(self, token: Token) -> bool:
        page_height = self.page_heights.get(token.page, self.default_page_height)
        top_margin = page_height * self.margin_threshold
        bottom_margin = page_height * (1 - self.margin_threshold)
        return token.bbox.y0 < top_margin or token.bbox.y0 > bottom_margin

    def _looks_like_running_header(self, text: str) -> bool:
        stripped = text.strip()
        if len(stripped) < 4:
            return False
        # Avoid tokens with digits (page numbers, section numbers).
        if any(ch.isdigit() for ch in stripped):
            return False
        alpha = sum(ch.isalpha() for ch in stripped)
        if alpha < 3:
            return False
        # Running headers are typically all-caps (OCR may preserve).
        return stripped.isupper()

    def _is_page_number(self, text: str) -> bool:
        """Return True if text looks like a page number (arabic or roman numerals)."""
        t = text.strip().strip(".")
        if not t:
            return False
        if t.isdigit():
            return True
        # Roman numerals, common in front matter. Keep it conservative (short tokens only).
        roman = t.lower()
        return bool(1 <= len(roman) <= 6 and all(c in "ivxlcdm" for c in roman))

    def _estimate_page_heights(self) -> dict[int, int]:
        """Estimate each page's height from its bbox distribution.

        Returns:
            Mapping of page -> estimated page height in pixels
        """
        if not self.tokens:
            return {}

        heights: dict[int, int] = {}
        for t in self.tokens:
            current = heights.get(t.page, 0)
            if t.bbox.y1 > current:
                heights[t.page] = t.bbox.y1
        return heights


class ParagraphGrouper:
    """Group tokens into logical paragraphs based on vertical gaps and margins."""

    def __init__(
        self,
        tokens: list[Token],
        line_height_estimate: int = 50,
        indent_threshold: int = 50,
    ) -> None:
        """Initialize grouper.

        Args:
            tokens: List of tokens to group
            line_height_estimate: Estimated line height in pixels
            indent_threshold: Minimum x-difference to trigger paragraph break
        """
        self.tokens = tokens
        self.line_height = line_height_estimate
        self.indent_threshold = indent_threshold

    def group(self) -> list[Paragraph]:
        """Group tokens into Paragraph objects.

        Respects ParaBreak tokens from hOCR structure for proper reading order.

        Returns:
            List of Paragraph objects
        """
        if not self.tokens:
            return []

        paragraphs: list[Paragraph] = []
        current_para: list[Token] = []

        for i, token in enumerate(self.tokens):
            # ParaBreak token marks end of paragraph from hOCR structure
            if token.kind == TokenKind.ParaBreak:
                if current_para:
                    paragraphs.append(Paragraph(current_para.copy()))
                    current_para.clear()
                continue

            current_para.append(token)

            # Check if we should break after this token (fallback heuristics)
            if i + 1 < len(self.tokens):
                next_token = self.tokens[i + 1]

                # Skip if next is a ParaBreak (handled above)
                if next_token.kind == TokenKind.ParaBreak:
                    continue

                if self._should_break(token, next_token):
                    paragraphs.append(Paragraph(current_para.copy()))
                    current_para.clear()

        # Add final paragraph
        if current_para:
            paragraphs.append(Paragraph(current_para))

        return paragraphs

    def _should_break(self, token: Token, next_token: Token) -> bool:
        """Determine if we should break paragraph between these tokens.

        This is a fallback heuristic when ParaBreak markers aren't present.
        When hOCR paragraph IDs are available and matching, we trust those
        over geometric heuristics.

        Args:
            token: Current token
            next_token: Next token in sequence

        Returns:
            True if paragraph break should be inserted
        """
        # New page always triggers break
        if next_token.page != token.page:
            return True

        # If both tokens have para_id, use that as the authoritative source
        if token.para_id and next_token.para_id:
            # Return True if different paragraph ID, False if same (trust hOCR)
            return token.para_id != next_token.para_id

        # Fallback heuristics when para_id not available

        # Large vertical gap (more than 2x line height)
        y_gap = next_token.bbox.y0 - token.bbox.y1
        if y_gap > self.line_height * 2:
            return True

        # Significant left-margin change (new paragraph indent)
        # Only check when next token is on a new line
        if next_token.bbox.y0 > token.bbox.y1:
            # Get typical left margin from current token's line
            current_x = token.bbox.x0
            next_x = next_token.bbox.x0

            # If next line is significantly indented relative to normal
            left_diff = abs(next_x - current_x)
            if left_diff > self.indent_threshold:
                return True

        return False

    def _estimate_line_height(self) -> int:
        """Estimate line height from token bboxes.

        Returns:
            Estimated line height in pixels
        """
        if len(self.tokens) < 2:
            return 50

        heights: list[int] = []
        for i in range(min(100, len(self.tokens) - 1)):
            curr = self.tokens[i]
            next_t = self.tokens[i + 1]
            # Only consider tokens on same page
            if curr.page == next_t.page:
                gap = next_t.bbox.y0 - curr.bbox.y1
                if 0 < gap < 200:  # Reasonable line gap
                    heights.append(gap + curr.bbox.height)

        if heights:
            return sum(heights) // len(heights)
        return 50
