"""Tests for Stage 3: Hyphenation Fixer."""

import pytest

from hocr_clean.stages.hyphenation import HyphenationFixer
from hocr_clean.stages.layout import Paragraph
from hocr_clean.stages.parse import BBox, Token, TokenKind


def make_token(
    text: str,
    y0: int = 100,
    y1: int = 120,
    conf: float = 90.0,
) -> Token:
    """Helper to create tokens."""
    return Token(
        text=text,
        conf=conf,
        bbox=BBox(100, y0, 200, y1),
        page=1,
        kind=TokenKind.Word,
    )


class TestHyphenationFixer:
    """Tests for HyphenationFixer."""

    @pytest.fixture
    def dictionary(self) -> set[str]:
        """Provide a test dictionary."""
        return {"example", "testing", "hyphenation", "word", "the", "a"}

    def test_fix_simple_hyphenation(self, dictionary: set[str]) -> None:
        """Test fixing a simple hyphenated word."""
        # "exam-" on line 1, "ple" on line 2
        tokens = [
            make_token("exam-", y0=100, y1=120),
            make_token("ple", y0=150, y1=170),  # Different y = new line
        ]
        para = Paragraph(tokens)

        fixer = HyphenationFixer(dictionary)
        result = fixer.fix([para])

        assert len(result) == 1
        assert len(result[0].tokens) == 1
        assert result[0].tokens[0].text == "example"

    def test_no_fix_if_not_in_dict(self, dictionary: set[str]) -> None:
        """Test that invalid words are not merged."""
        tokens = [
            make_token("xyz-", y0=100, y1=120),
            make_token("abc", y0=150, y1=170),
        ]
        para = Paragraph(tokens)

        fixer = HyphenationFixer(dictionary)
        result = fixer.fix([para])

        # Should remain separate
        assert len(result[0].tokens) == 2
        assert result[0].tokens[0].text == "xyz-"
        assert result[0].tokens[1].text == "abc"

    def test_no_fix_same_line(self, dictionary: set[str]) -> None:
        """Test that hyphens on same line are preserved."""
        # Same y position = same line (hyphenated compound word)
        tokens = [
            make_token("self-", y0=100, y1=120),
            make_token("test", y0=100, y1=120),  # Same y = same line
        ]
        para = Paragraph(tokens)

        fixer = HyphenationFixer(dictionary)
        result = fixer.fix([para])

        # Should remain separate (same line hyphen is intentional)
        assert len(result[0].tokens) == 2

    def test_fix_multiple_paragraphs(self, dictionary: set[str]) -> None:
        """Test fixing across multiple paragraphs."""
        para1 = Paragraph(
            [
                make_token("exam-", y0=100, y1=120),
                make_token("ple", y0=150, y1=170),
            ]
        )
        para2 = Paragraph(
            [
                make_token("test-", y0=100, y1=120),
                make_token("ing", y0=150, y1=170),
            ]
        )

        fixer = HyphenationFixer(dictionary)
        result = fixer.fix([para1, para2])

        assert len(result) == 2
        assert result[0].tokens[0].text == "example"
        assert result[1].tokens[0].text == "testing"

    def test_merged_confidence(self, dictionary: set[str]) -> None:
        """Test that merged token has average confidence."""
        tokens = [
            make_token("exam-", y0=100, y1=120, conf=80.0),
            make_token("ple", y0=150, y1=170, conf=100.0),
        ]
        para = Paragraph(tokens)

        fixer = HyphenationFixer(dictionary)
        result = fixer.fix([para])

        assert result[0].tokens[0].conf == 90.0

    def test_empty_paragraph(self, dictionary: set[str]) -> None:
        """Test with empty paragraph."""
        fixer = HyphenationFixer(dictionary)
        result = fixer.fix([Paragraph([])])

        assert len(result) == 1
        assert len(result[0].tokens) == 0
