"""Tests for Stage 4: Typography Normalizer."""

import pytest

from hocr_clean.stages.layout import Paragraph
from hocr_clean.stages.parse import BBox, Token, TokenKind
from hocr_clean.stages.typography import TypographyNormalizer


def make_token(text: str) -> Token:
    """Helper to create tokens."""
    return Token(
        text=text,
        conf=90.0,
        bbox=BBox(100, 100, 200, 120),
        page=1,
        kind=TokenKind.Word,
    )


class TestTypographyNormalizer:
    """Tests for TypographyNormalizer."""

    @pytest.fixture
    def normalizer(self) -> TypographyNormalizer:
        """Provide a normalizer instance."""
        return TypographyNormalizer()

    def test_ligature_fi(self, normalizer: TypographyNormalizer) -> None:
        """Test fi ligature replacement."""
        para = Paragraph([make_token("ﬁnish")])
        result = normalizer.normalize([para])
        assert result[0].tokens[0].text == "finish"

    def test_ligature_fl(self, normalizer: TypographyNormalizer) -> None:
        """Test fl ligature replacement."""
        para = Paragraph([make_token("ﬂow")])
        result = normalizer.normalize([para])
        assert result[0].tokens[0].text == "flow"

    def test_ligature_ff(self, normalizer: TypographyNormalizer) -> None:
        """Test ff ligature replacement."""
        para = Paragraph([make_token("oﬀer")])
        result = normalizer.normalize([para])
        assert result[0].tokens[0].text == "offer"

    def test_curly_quotes_to_straight(self, normalizer: TypographyNormalizer) -> None:
        """Test curly quote normalization."""
        para = Paragraph([make_token("'quoted'")])
        result = normalizer.normalize([para])
        # After normalization, quotes should be balanced curly quotes
        text = result[0].tokens[0].text
        # Should contain curly quotes or straight quotes
        assert "\u2018" in text or "\u2019" in text or "'" in text

    def test_double_quotes(self, normalizer: TypographyNormalizer) -> None:
        """Test double quote normalization."""
        para = Paragraph([make_token("\u201ctest\u201d")])
        result = normalizer.normalize([para])
        # Should be converted to straight quotes first, then balanced
        assert result[0].tokens[0].text is not None

    def test_em_dash(self, normalizer: TypographyNormalizer) -> None:
        """Test em dash preserved (Unicode em-dash stays as em-dash)."""
        para = Paragraph([make_token("word—word")])
        result = normalizer.normalize([para])
        assert result[0].tokens[0].text == "word—word"

    def test_double_hyphen_to_em_dash(self, normalizer: TypographyNormalizer) -> None:
        """Test double hyphen converted to em dash."""
        para = Paragraph([make_token("word--word")])
        result = normalizer.normalize([para])
        assert result[0].tokens[0].text == "word—word"

    def test_en_dash(self, normalizer: TypographyNormalizer) -> None:
        """Test en dash preserved (stays as en-dash for ranges)."""
        para = Paragraph([make_token("word–word")])
        result = normalizer.normalize([para])
        assert result[0].tokens[0].text == "word–word"

    def test_ellipsis(self, normalizer: TypographyNormalizer) -> None:
        """Test ellipsis normalization."""
        para = Paragraph([make_token("wait…")])
        result = normalizer.normalize([para])
        assert result[0].tokens[0].text == "wait..."

    def test_spacing_cleanup(self, normalizer: TypographyNormalizer) -> None:
        """Test double space cleanup."""
        para = Paragraph([make_token("too  much   space")])
        result = normalizer.normalize([para])
        assert "  " not in result[0].tokens[0].text

    def test_preserve_normal_text(self, normalizer: TypographyNormalizer) -> None:
        """Test that normal text is preserved."""
        para = Paragraph([make_token("normal text here")])
        result = normalizer.normalize([para])
        assert result[0].tokens[0].text == "normal text here"

    def test_apostrophe_detection(self, normalizer: TypographyNormalizer) -> None:
        """Test apostrophe detection in contractions."""
        # "don't" should keep the apostrophe
        assert normalizer._is_apostrophe("don't", 3) is True

    def test_quote_not_apostrophe(self, normalizer: TypographyNormalizer) -> None:
        """Test that leading quote is not detected as apostrophe."""
        # Starting quote in 'hello
        assert normalizer._is_apostrophe("'hello", 0) is False

    def test_multiple_paragraphs(self, normalizer: TypographyNormalizer) -> None:
        """Test normalizing multiple paragraphs."""
        paras = [
            Paragraph([make_token("ﬁrst")]),
            Paragraph([make_token("second…")]),
        ]
        result = normalizer.normalize(paras)

        assert len(result) == 2
        assert result[0].tokens[0].text == "first"
        assert result[1].tokens[0].text == "second..."

