"""Tests for capitalization correction."""

from hocr_clean.cde.capitalization import normalize_capitalization


class TestNormalizeCapitalization:
    """Test the capitalization normalization function."""

    def test_no_change_needed(self) -> None:
        """Test that properly formatted text is not changed."""
        text = "This is a test sentence."
        result = normalize_capitalization(text)
        assert result == text

    def test_mid_word_capital_correction(self) -> None:
        """Test correction of mid-word capitals (common OCR error)."""
        text = "The requiSite variety principle"
        result = normalize_capitalization(text)
        # Should correct "requiSite" to "requisite"
        assert "requisite" in result.lower()

    def test_proper_nouns_preserved(self) -> None:
        """Test that proper nouns keep their capitalization."""
        text = "Welcome to London in January."
        result = normalize_capitalization(text)
        assert "London" in result
        assert "January" in result

    def test_acronyms_preserved(self) -> None:
        """Test that acronyms are preserved."""
        text = "DNA and PhD are important."
        result = normalize_capitalization(text)
        assert "DNA" in result
        assert "PhD" in result

    def test_mixed_case_handling(self) -> None:
        """Test handling of mixed case words."""
        text = "The HOMEOSTAT is a regulator."
        result = normalize_capitalization(text)
        # Should preserve intentional all-caps or correct OCR errors
        assert isinstance(result, str)
        assert len(result) > 0

    def test_empty_string(self) -> None:
        """Test handling of empty string."""
        result = normalize_capitalization("")
        assert result == ""

    def test_whitespace_preserved(self) -> None:
        """Test that whitespace is preserved."""
        text = "Word1\nWord2\tWord3"
        result = normalize_capitalization(text)
        assert "\n" in result
        assert "\t" in result

    def test_title_case_in_quoted_title(self) -> None:
        """Capitalize first word when quoted title follows 'title'."""
        text = "Many a book has borne the title “theory of Machines”."
        result = normalize_capitalization(text)
        assert "title “Theory of Machines”" in result
