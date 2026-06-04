"""Stage 1: hOCR Parser - Parse raw hOCR HTML into confidence-annotated tokens.

Respects hOCR document structure (ocr_page > ocr_carea > ocr_par > ocr_line > ocrx_word)
to preserve proper reading order across complex layouts (multi-column, marginalia, etc.)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING

from lxml import html as lxml_html

if TYPE_CHECKING:
    from lxml.html import HtmlElement


@dataclass
class BBox:
    """Bounding box coordinates for a token."""

    x0: int
    y0: int
    x1: int
    y1: int

    @property
    def width(self) -> int:
        """Return width of bounding box."""
        return self.x1 - self.x0

    @property
    def height(self) -> int:
        """Return height of bounding box."""
        return self.y1 - self.y0


class TokenKind(Enum):
    """Classification of token types."""

    Word = "word"
    Punct = "punct"
    Space = "space"
    Newline = "newline"
    ParaBreak = "para_break"  # Marks paragraph boundary


@dataclass
class Token:
    """A single word/token extracted from hOCR with metadata."""

    text: str
    conf: float  # 0-100 confidence score
    bbox: BBox
    page: int
    kind: TokenKind
    para_id: str = ""  # Paragraph identifier for grouping

    def __post_init__(self) -> None:
        """Validate token data."""
        if not 0 <= self.conf <= 100:
            # Clamp to valid range
            self.conf = max(0, min(100, self.conf))


@dataclass
class HocrParagraph:
    """A paragraph from hOCR with its tokens in reading order."""

    para_id: str
    tokens: list[Token] = field(default_factory=list)
    bbox: BBox | None = None
    page: int = 0


class HocrTokenizer:
    """Parse hOCR HTML respecting document structure for proper reading order.

    Key insight: Internet Archive hOCR uses hierarchical structure:
    - ocr_page: Full page
    - ocr_carea: Content area (column, margin, etc.)
    - ocr_par: Paragraph
    - ocr_line: Line within paragraph
    - ocrx_word: Individual word

    We respect this hierarchy to maintain proper reading order across
    multi-column layouts and complex page structures.
    """

    @staticmethod
    def _title_props(title: str) -> dict[str, str]:
        """Parse an hOCR title attribute into a {property: value} mapping.

        hOCR titles are ';'-separated properties, each ``name value...``, e.g.
        ``bbox 12 34 56 78; x_wconf 95; ppageno 0``.
        """
        props: dict[str, str] = {}
        for part in title.split(";"):
            name, _, value = part.strip().partition(" ")
            if name:
                props[name] = value.strip()
        return props

    @staticmethod
    def _bbox_from_title(title: str) -> BBox | None:
        """Return the bbox (x0 y0 x1 y1) from a title, or None if absent/invalid."""
        coords = HocrTokenizer._title_props(title).get("bbox", "").split()
        if len(coords) >= 4 and all(c.isdigit() for c in coords[:4]):
            x0, y0, x1, y1 = (int(c) for c in coords[:4])
            return BBox(x0, y0, x1, y1)
        return None

    def __init__(self) -> None:
        """Initialize tokenizer state."""
        self.tokens: list[Token] = []
        self.paragraphs: list[HocrParagraph] = []
        self.current_page: int = 0

    def parse(self, hocr_html_string: str | bytes) -> list[Token]:
        """Parse hOCR HTML string, return list of Token objects.

        Args:
            hocr_html_string: Raw hOCR HTML content (string or bytes)

        Returns:
            List of Token objects in proper reading order (respecting paragraphs)
        """
        self.tokens = []
        self.paragraphs = []

        # Handle encoding declaration issues - convert to bytes if needed
        if isinstance(hocr_html_string, str) and hocr_html_string.strip().startswith(
            "<?xml"
        ):
            hocr_html_string = hocr_html_string.encode("utf-8")

        # Parse HTML
        tree = lxml_html.fromstring(hocr_html_string)

        # Process page by page, respecting content area and paragraph structure
        pages_result = tree.xpath('//*[contains(@class, "ocr_page")]')
        pages = pages_result if isinstance(pages_result, list) else []

        for page_elem in pages:
            page_id = self._extract_page_id(page_elem)
            self._process_page(page_elem, page_id)

        # Flatten paragraphs to token list, inserting paragraph break markers
        for para in self.paragraphs:
            for token in para.tokens:
                self.tokens.append(token)
            # Add paragraph break marker (will be used by layout stage)
            if para.tokens:
                last_token = para.tokens[-1]
                self.tokens.append(
                    Token(
                        text="\n\n",
                        conf=100.0,
                        bbox=last_token.bbox,
                        page=last_token.page,
                        kind=TokenKind.ParaBreak,
                        para_id=para.para_id,
                    )
                )

        return self.tokens

    def parse_paragraphs(self, hocr_html_string: str | bytes) -> list[HocrParagraph]:
        """Parse hOCR and return structured paragraphs.

        This is the preferred method for layout-aware processing.

        Args:
            hocr_html_string: Raw hOCR HTML content

        Returns:
            List of HocrParagraph objects with tokens in reading order
        """
        self.parse(hocr_html_string)
        return self.paragraphs

    def _process_page(self, page_elem: HtmlElement, page_id: int) -> None:
        """Process a single page, respecting content area ordering.

        Args:
            page_elem: The ocr_page element
            page_id: Page number
        """
        # Get content areas (ocr_carea) - these define columns/regions
        careas = page_elem.xpath('.//*[contains(@class, "ocr_carea")]')

        if careas:
            # Sort content areas by reading order (top-to-bottom, left-to-right)
            careas_with_bbox = []
            for carea in careas:
                bbox = self._extract_bbox(carea)
                if bbox:
                    careas_with_bbox.append((carea, bbox))

            # Sort: primarily by y (top to bottom), secondarily by x (left to right)
            # Use y0 // 100 to group roughly same-height areas together (same row)
            careas_with_bbox.sort(key=lambda x: (x[1].y0 // 100, x[1].x0))

            for carea, _ in careas_with_bbox:
                self._process_content_area(carea, page_id)
        else:
            # No content areas - process paragraphs directly
            self._process_paragraphs_in_element(page_elem, page_id)

    def _process_content_area(self, carea_elem: HtmlElement, page_id: int) -> None:
        """Process a content area (column/region).

        Args:
            carea_elem: The ocr_carea element
            page_id: Page number
        """
        self._process_paragraphs_in_element(carea_elem, page_id)

    def _process_paragraphs_in_element(
        self, parent_elem: HtmlElement, page_id: int
    ) -> None:
        """Process all paragraphs within an element.

        Args:
            parent_elem: Parent element containing ocr_par elements
            page_id: Page number
        """
        # Find paragraphs
        paras = parent_elem.xpath('.//*[contains(@class, "ocr_par")]')

        if paras:
            for para_elem in paras:
                para = self._process_paragraph(para_elem, page_id)
                if para.tokens:
                    self.paragraphs.append(para)
        else:
            # No paragraph structure - extract words directly
            para = self._extract_words_from_element(parent_elem, page_id, "direct")
            if para.tokens:
                self.paragraphs.append(para)

    def _process_paragraph(self, para_elem: HtmlElement, page_id: int) -> HocrParagraph:
        """Process a single paragraph element.

        Args:
            para_elem: The ocr_par element
            page_id: Page number

        Returns:
            HocrParagraph with tokens in line order
        """
        para_id = para_elem.get("id", f"para_{len(self.paragraphs)}")
        para_bbox = self._extract_bbox(para_elem)

        para = HocrParagraph(
            para_id=para_id,
            bbox=para_bbox,
            page=page_id,
        )

        # Get lines within paragraph
        lines = para_elem.xpath('.//*[contains(@class, "ocr_line")]')

        if lines:
            for line_elem in lines:
                self._extract_words_from_line(line_elem, page_id, para)
        else:
            # No line structure - extract words directly
            words = para_elem.xpath('.//*[contains(@class, "ocrx_word")]')
            for word_elem in words:
                token = self._extract_token(word_elem, page_id, para_id)
                if token:
                    para.tokens.append(token)
            # Sort by x within paragraph if no line structure
            para.tokens.sort(key=lambda t: (t.bbox.y0, t.bbox.x0))

        return para

    def _extract_words_from_line(
        self, line_elem: HtmlElement, page_id: int, para: HocrParagraph
    ) -> None:
        """Extract words from a line element in order.

        Args:
            line_elem: The ocr_line element
            page_id: Page number
            para: Parent paragraph to add tokens to
        """
        words = line_elem.xpath('.//*[contains(@class, "ocrx_word")]')
        line_tokens = []

        for word_elem in words:
            token = self._extract_token(word_elem, page_id, para.para_id)
            if token:
                line_tokens.append(token)

        # Sort by x position within line
        line_tokens.sort(key=lambda t: t.bbox.x0)
        para.tokens.extend(line_tokens)

    def _extract_words_from_element(
        self, elem: HtmlElement, page_id: int, para_id: str
    ) -> HocrParagraph:
        """Extract all words from an element as a single paragraph.

        Args:
            elem: Element to extract from
            page_id: Page number
            para_id: Paragraph identifier

        Returns:
            HocrParagraph with extracted tokens
        """
        para = HocrParagraph(para_id=para_id, page=page_id)

        words = elem.xpath('.//*[contains(@class, "ocrx_word")]')
        for word_elem in words:
            token = self._extract_token(word_elem, page_id, para_id)
            if token:
                para.tokens.append(token)

        # Sort by reading order within this "paragraph"
        para.tokens.sort(key=lambda t: (t.bbox.y0, t.bbox.x0))

        return para

    def _extract_token(
        self, elem: HtmlElement, page_id: int | None = None, para_id: str = ""
    ) -> Token | None:
        """Extract text, confidence, bbox from a single word element.

        Args:
            elem: lxml HtmlElement for an ocrx_word span
            page_id: Page number (if already known from parent)
            para_id: Paragraph identifier

        Returns:
            Token object or None if extraction fails
        """
        # Get text content
        text = elem.text_content()
        if text:
            text = text.strip()
        if not text:
            return None

        # Parse title attribute: "bbox x0 y0 x1 y1; x_wconf 94"
        title = elem.get("title", "")

        bbox = self._bbox_from_title(title)
        if bbox is None:
            return None

        # Extract confidence (default to 50 if not present)
        wconf = self._title_props(title).get("x_wconf", "")
        conf = float(wconf) if wconf.isdigit() else 50.0

        # Use provided page_id or extract from hierarchy
        if page_id is None:
            page_id = self._get_page_id(elem)

        # Determine token kind
        kind = self._classify_token(text)

        return Token(
            text=text,
            conf=conf,
            bbox=bbox,
            page=page_id,
            kind=kind,
            para_id=para_id,
        )

    def _extract_bbox(self, elem: HtmlElement) -> BBox | None:
        """Extract bounding box from element's title attribute.

        Args:
            elem: Element with title attribute containing bbox

        Returns:
            BBox or None if not found
        """
        title = elem.get("title", "")
        return self._bbox_from_title(title)

    def _extract_page_id(self, page_elem: HtmlElement) -> int:
        """Extract page number from ocr_page element.

        Args:
            page_elem: The ocr_page element

        Returns:
            Page number (0 if not found)
        """
        props = self._title_props(page_elem.get("title", ""))
        ppageno = props.get("ppageno", "")
        if ppageno.isdigit():
            return int(ppageno)
        # Fallback: page number embedded in the image filename, e.g. "..._0005.png".
        image = props.get("image", "")
        digits = image.rsplit("_", 1)[-1].partition(".")[0] if "_" in image else ""
        if digits.isdigit():
            return int(digits)
        return 0

    def _get_page_id(self, elem: HtmlElement) -> int:
        """Walk up tree to find ocr_page, extract page number.

        Args:
            elem: Starting element

        Returns:
            Page number (0 if not found)
        """
        parent = elem.getparent()
        while parent is not None:
            elem_class = parent.get("class", "")
            if "ocr_page" in elem_class:
                return self._extract_page_id(parent)
            parent = parent.getparent()
        return 0

    def _classify_token(self, text: str) -> TokenKind:
        """Classify token as word, punctuation, space, or newline.

        Args:
            text: Token text

        Returns:
            TokenKind classification
        """
        if not text:
            return TokenKind.Space

        if text.isspace():
            if "\n" in text:
                return TokenKind.Newline
            return TokenKind.Space

        # Check if purely punctuation
        if all(not c.isalnum() for c in text):
            return TokenKind.Punct

        return TokenKind.Word
