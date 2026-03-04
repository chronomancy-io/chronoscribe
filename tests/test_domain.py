"""Tests for Stage 6: Domain Phrase Corrector."""

from hocr_clean.stages.domain import DomainPhraseFixer
from hocr_clean.stages.layout import Paragraph
from hocr_clean.stages.parse import BBox, Token, TokenKind


def make_token(text: str) -> Token:
    """Helper to create tokens."""
    return Token(
        text=text,
        conf=90.0,
        bbox=BBox(100, 100, 200, 120),
        page=1,
        kind=TokenKind.Word,
    )


class TestDomainPhraseFixer:
    """Tests for DomainPhraseFixer."""

    def test_simple_correction(self) -> None:
        """Test simple phrase correction."""
        corrections = {"varlety": "variety"}
        fixer = DomainPhraseFixer(corrections)

        para = Paragraph(
            [
                make_token("requisite"),
                make_token("varlety"),
            ]
        )
        result = fixer.fix([para])

        assert "variety" in result[0].text
        assert "varlety" not in result[0].text

    def test_multi_word_correction(self) -> None:
        """Test multi-word phrase correction."""
        corrections = {"requisite varlety": "requisite variety"}
        fixer = DomainPhraseFixer(corrections)

        para = Paragraph(
            [
                make_token("the"),
                make_token("requisite"),
                make_token("varlety"),
                make_token("principle"),
            ]
        )
        result = fixer.fix([para])

        assert "requisite variety" in result[0].text

    def test_no_correction_needed(self) -> None:
        """Test when no corrections apply."""
        corrections = {"xyz": "abc"}
        fixer = DomainPhraseFixer(corrections)

        para = Paragraph(
            [
                make_token("normal"),
                make_token("text"),
            ]
        )
        result = fixer.fix([para])

        assert result[0].text == "normal text"

    def test_empty_corrections(self) -> None:
        """Test with no corrections loaded."""
        fixer = DomainPhraseFixer(None)

        para = Paragraph([make_token("test")])
        result = fixer.fix([para])

        assert result[0].text == "test"

    def test_multiple_corrections(self) -> None:
        """Test multiple corrections in one paragraph."""
        corrections = {
            "varlety": "variety",
            "homeo stat": "homeostat",
        }
        fixer = DomainPhraseFixer(corrections)

        para = Paragraph(
            [
                make_token("varlety"),
                make_token("and"),
                make_token("homeo"),
                make_token("stat"),
            ]
        )
        result = fixer.fix([para])

        text = result[0].text
        assert "variety" in text
        assert "homeostat" in text

    def test_pattern_count(self) -> None:
        """Test pattern count property includes built-in minimal corrections."""
        corrections = {"a": "b", "c": "d", "e": "f"}
        fixer = DomainPhraseFixer(corrections)

        # Pattern count includes built-in minimal corrections + user corrections
        # Built-in corrections are from get_minimal_corrections()
        from hocr_clean.cde.ocr_patterns import get_minimal_corrections

        expected = len(get_minimal_corrections()) + 3
        assert fixer.pattern_count == expected

    def test_empty_paragraph(self) -> None:
        """Test with empty paragraph."""
        fixer = DomainPhraseFixer({"a": "b"})
        result = fixer.fix([Paragraph([])])

        assert len(result) == 1
        assert len(result[0].tokens) == 0

    def test_preserves_structure(self) -> None:
        """Test that multiple paragraphs are preserved."""
        corrections = {"test": "TEST"}
        fixer = DomainPhraseFixer(corrections)

        paras = [
            Paragraph([make_token("test")]),
            Paragraph([make_token("other")]),
        ]
        result = fixer.fix(paras)

        assert len(result) == 2
