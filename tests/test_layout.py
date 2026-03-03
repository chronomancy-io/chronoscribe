"""Tests for Stage 2: Layout Reconstruction."""


from hocr_clean.stages.layout import HeaderFooterDetector, Paragraph, ParagraphGrouper
from hocr_clean.stages.parse import BBox, Token, TokenKind


def make_token(
    text: str,
    x0: int = 100,
    y0: int = 100,
    x1: int = 200,
    y1: int = 120,
    conf: float = 95.0,
    page: int = 1,
) -> Token:
    """Helper to create tokens easily."""
    return Token(
        text=text,
        conf=conf,
        bbox=BBox(x0, y0, x1, y1),
        page=page,
        kind=TokenKind.Word,
    )


class TestParagraph:
    """Tests for Paragraph dataclass."""

    def test_paragraph_text(self) -> None:
        """Test paragraph text property."""
        tokens = [
            make_token("Hello"),
            make_token("World"),
        ]
        para = Paragraph(tokens)
        assert para.text == "Hello World"

    def test_paragraph_avg_confidence(self) -> None:
        """Test average confidence calculation."""
        tokens = [
            make_token("a", conf=80.0),
            make_token("b", conf=100.0),
        ]
        para = Paragraph(tokens)
        assert para.avg_confidence == 90.0

    def test_paragraph_empty(self) -> None:
        """Test empty paragraph."""
        para = Paragraph([])
        assert para.text == ""
        assert para.avg_confidence == 0.0
        assert len(para) == 0

    def test_paragraph_page(self) -> None:
        """Test page property."""
        tokens = [make_token("test", page=5)]
        para = Paragraph(tokens)
        assert para.page == 5


class TestHeaderFooterDetector:
    """Tests for HeaderFooterDetector."""

    def test_detect_headers(self) -> None:
        """Test detection of repeating headers."""
        # Create tokens with repeated header on each page
        # Need enough pages for frequency threshold (85%)
        tokens = []
        for page in range(1, 21):  # 20 pages
            # Header at top (y=10) - very top of a 1000px page
            tokens.append(make_token("CHAPTER", y0=10, y1=30, page=page))
            tokens.append(make_token("ONE", y0=10, y1=30, x0=150, page=page))
            # Body content (y=500) - middle of page
            tokens.append(make_token("Body", y0=500, y1=520, page=page))
            tokens.append(make_token("text", y0=500, y1=520, x0=150, page=page))
            # Footer at bottom (y=970)
            tokens.append(make_token("Footer", y0=970, y1=990, page=page))

        detector = HeaderFooterDetector(tokens, margin_threshold=0.05)
        headers = detector.detect()

        # Headers/footers should be detected
        assert len(headers) > 0
        # Body text should not be in headers
        assert "Body" not in headers
        assert "text" not in headers

    def test_detect_empty_tokens(self) -> None:
        """Test with empty token list."""
        detector = HeaderFooterDetector([])
        headers = detector.detect()
        assert headers == set()

    def test_estimate_page_height(self) -> None:
        """Test page height estimation."""
        tokens = [
            make_token("top", y0=10, y1=30),
            make_token("bottom", y0=900, y1=920),
        ]
        detector = HeaderFooterDetector(tokens)
        assert detector.page_heights[1] == 920


class TestParagraphGrouper:
    """Tests for ParagraphGrouper."""

    def test_group_single_paragraph(self) -> None:
        """Test grouping tokens into a single paragraph."""
        tokens = [
            make_token("Hello", x0=100, y0=100),
            make_token("world", x0=200, y0=100),
            make_token("today", x0=300, y0=100),
        ]
        grouper = ParagraphGrouper(tokens)
        paragraphs = grouper.group()

        assert len(paragraphs) == 1
        assert len(paragraphs[0]) == 3

    def test_group_by_vertical_gap(self) -> None:
        """Test paragraph break on large vertical gap."""
        tokens = [
            make_token("First", y0=100, y1=120),
            make_token("para", y0=100, y1=120, x0=150),
            # Large gap
            make_token("Second", y0=300, y1=320),
            make_token("para", y0=300, y1=320, x0=150),
        ]
        grouper = ParagraphGrouper(tokens, line_height_estimate=50)
        paragraphs = grouper.group()

        assert len(paragraphs) == 2
        assert paragraphs[0].text == "First para"
        assert paragraphs[1].text == "Second para"

    def test_group_by_page_break(self) -> None:
        """Test paragraph break on page change."""
        tokens = [
            make_token("Page1", page=1),
            make_token("content", page=1, x0=150),
            make_token("Page2", page=2),
            make_token("content", page=2, x0=150),
        ]
        grouper = ParagraphGrouper(tokens)
        paragraphs = grouper.group()

        assert len(paragraphs) == 2
        assert paragraphs[0].page == 1
        assert paragraphs[1].page == 2

    def test_group_empty_tokens(self) -> None:
        """Test with empty token list."""
        grouper = ParagraphGrouper([])
        paragraphs = grouper.group()
        assert paragraphs == []

    def test_group_single_token(self) -> None:
        """Test with single token."""
        tokens = [make_token("solo")]
        grouper = ParagraphGrouper(tokens)
        paragraphs = grouper.group()

        assert len(paragraphs) == 1
        assert paragraphs[0].text == "solo"

