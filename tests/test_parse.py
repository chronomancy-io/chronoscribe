"""Tests for Stage 1: hOCR Parser."""


from hocr_clean.stages.parse import BBox, HocrTokenizer, Token, TokenKind


def word_tokens(tokens: list[Token]) -> list[Token]:
    """Filter to get only word tokens (exclude ParaBreak markers)."""
    return [t for t in tokens if t.kind != TokenKind.ParaBreak]


class TestBBox:
    """Tests for BBox dataclass."""

    def test_bbox_creation(self) -> None:
        """Test basic bbox creation."""
        bbox = BBox(100, 200, 300, 250)
        assert bbox.x0 == 100
        assert bbox.y0 == 200
        assert bbox.x1 == 300
        assert bbox.y1 == 250

    def test_bbox_width(self) -> None:
        """Test width calculation."""
        bbox = BBox(100, 200, 300, 250)
        assert bbox.width == 200

    def test_bbox_height(self) -> None:
        """Test height calculation."""
        bbox = BBox(100, 200, 300, 250)
        assert bbox.height == 50


class TestToken:
    """Tests for Token dataclass."""

    def test_token_creation(self) -> None:
        """Test basic token creation."""
        bbox = BBox(100, 100, 200, 120)
        token = Token(
            text="Example",
            conf=95.0,
            bbox=bbox,
            page=1,
            kind=TokenKind.Word,
        )
        assert token.text == "Example"
        assert token.conf == 95.0
        assert token.page == 1
        assert token.kind == TokenKind.Word

    def test_token_conf_clamping_high(self) -> None:
        """Test that confidence above 100 is clamped."""
        bbox = BBox(0, 0, 10, 10)
        token = Token(text="test", conf=150.0, bbox=bbox, page=0, kind=TokenKind.Word)
        assert token.conf == 100.0

    def test_token_conf_clamping_low(self) -> None:
        """Test that negative confidence is clamped."""
        bbox = BBox(0, 0, 10, 10)
        token = Token(text="test", conf=-10.0, bbox=bbox, page=0, kind=TokenKind.Word)
        assert token.conf == 0.0


class TestHocrTokenizer:
    """Tests for HocrTokenizer."""

    def test_parse_single_word(self) -> None:
        """Test parsing a single word element."""
        hocr = '''
        <div class="ocr_page" id="page_1" title="bbox 0 0 1000 1000; ppageno 1">
            <span class="ocrx_word" title="bbox 100 100 200 120; x_wconf 95">Example</span>
        </div>
        '''
        tokenizer = HocrTokenizer()
        tokens = word_tokens(tokenizer.parse(hocr))

        assert len(tokens) == 1
        assert tokens[0].text == "Example"
        assert tokens[0].conf == 95.0
        assert tokens[0].bbox.x0 == 100
        assert tokens[0].page == 1

    def test_parse_multiple_words(self) -> None:
        """Test parsing multiple words."""
        hocr = '''
        <div class="ocr_page" id="page_1" title="bbox 0 0 1000 1000; ppageno 1">
            <span class="ocrx_word" title="bbox 100 100 150 120; x_wconf 95">Hello</span>
            <span class="ocrx_word" title="bbox 160 100 220 120; x_wconf 90">World</span>
        </div>
        '''
        tokenizer = HocrTokenizer()
        tokens = word_tokens(tokenizer.parse(hocr))

        assert len(tokens) == 2
        assert tokens[0].text == "Hello"
        assert tokens[1].text == "World"

    def test_parse_reading_order(self) -> None:
        """Test that tokens are sorted by reading order (y, then x)."""
        hocr = '''
        <div class="ocr_page" title="bbox 0 0 1000 1000; ppageno 1">
            <span class="ocrx_word" title="bbox 200 100 250 120; x_wconf 90">second</span>
            <span class="ocrx_word" title="bbox 100 100 150 120; x_wconf 95">first</span>
            <span class="ocrx_word" title="bbox 100 200 150 220; x_wconf 85">third</span>
        </div>
        '''
        tokenizer = HocrTokenizer()
        tokens = word_tokens(tokenizer.parse(hocr))

        assert len(tokens) == 3
        assert tokens[0].text == "first"  # Same y, lower x
        assert tokens[1].text == "second"  # Same y, higher x
        assert tokens[2].text == "third"  # Higher y

    def test_parse_empty_word(self) -> None:
        """Test that empty words are skipped."""
        hocr = '''
        <div class="ocr_page" title="bbox 0 0 1000 1000; ppageno 1">
            <span class="ocrx_word" title="bbox 100 100 150 120; x_wconf 95">Hello</span>
            <span class="ocrx_word" title="bbox 160 100 170 120; x_wconf 90">   </span>
            <span class="ocrx_word" title="bbox 180 100 230 120; x_wconf 85">World</span>
        </div>
        '''
        tokenizer = HocrTokenizer()
        tokens = word_tokens(tokenizer.parse(hocr))

        assert len(tokens) == 2
        assert tokens[0].text == "Hello"
        assert tokens[1].text == "World"

    def test_parse_no_confidence(self) -> None:
        """Test parsing word without confidence (defaults to 50)."""
        hocr = '''
        <div class="ocr_page" title="bbox 0 0 1000 1000; ppageno 1">
            <span class="ocrx_word" title="bbox 100 100 200 120">NoConf</span>
        </div>
        '''
        tokenizer = HocrTokenizer()
        tokens = word_tokens(tokenizer.parse(hocr))

        assert len(tokens) == 1
        assert tokens[0].text == "NoConf"
        assert tokens[0].conf == 50.0

    def test_parse_multiple_pages(self) -> None:
        """Test parsing across multiple pages."""
        hocr = '''
        <div class="ocr_page" title="bbox 0 0 1000 1000; ppageno 1">
            <span class="ocrx_word" title="bbox 100 100 150 120; x_wconf 95">Page1</span>
        </div>
        <div class="ocr_page" title="bbox 0 0 1000 1000; ppageno 2">
            <span class="ocrx_word" title="bbox 100 100 150 120; x_wconf 90">Page2</span>
        </div>
        '''
        tokenizer = HocrTokenizer()
        tokens = word_tokens(tokenizer.parse(hocr))

        assert len(tokens) == 2
        assert tokens[0].text == "Page1"
        assert tokens[0].page == 1
        assert tokens[1].text == "Page2"
        assert tokens[1].page == 2

    def test_classify_token_word(self) -> None:
        """Test word classification."""
        tokenizer = HocrTokenizer()
        assert tokenizer._classify_token("hello") == TokenKind.Word
        assert tokenizer._classify_token("Hello123") == TokenKind.Word

    def test_classify_token_punct(self) -> None:
        """Test punctuation classification."""
        tokenizer = HocrTokenizer()
        assert tokenizer._classify_token(".") == TokenKind.Punct
        assert tokenizer._classify_token("...") == TokenKind.Punct
        assert tokenizer._classify_token("!?") == TokenKind.Punct

    def test_classify_token_space(self) -> None:
        """Test space classification."""
        tokenizer = HocrTokenizer()
        assert tokenizer._classify_token(" ") == TokenKind.Space
        assert tokenizer._classify_token("   ") == TokenKind.Space

    def test_classify_token_newline(self) -> None:
        """Test newline classification."""
        tokenizer = HocrTokenizer()
        assert tokenizer._classify_token("\n") == TokenKind.Newline
        assert tokenizer._classify_token(" \n ") == TokenKind.Newline

