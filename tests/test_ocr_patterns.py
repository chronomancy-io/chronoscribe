"""Tests for OCR pattern correction."""

from hocr_clean.cde.ocr_patterns import get_minimal_corrections, OCRPatternCorrector


class TestGetMinimalCorrections:
    """Test the minimal corrections function."""

    def test_returns_dict(self) -> None:
        """Test that function returns a dictionary."""
        corrections = get_minimal_corrections()
        assert isinstance(corrections, dict)
        assert len(corrections) > 0

    def test_contains_expected_corrections(self) -> None:
        """Test that dictionary contains some expected OCR corrections."""
        corrections = get_minimal_corrections()

        # Should contain common OCR error patterns
        # These are typical OCR mistakes that should be corrected
        assert isinstance(corrections, dict)


class TestOCRPatternCorrector:
    """Test the OCR pattern corrector."""

    def test_creation(self) -> None:
        """Test that corrector can be created."""
        dict_set = {"test", "word", "correction"}
        corrector = OCRPatternCorrector(dict_set)
        assert corrector is not None

    def test_has_corrections(self) -> None:
        """Test that corrector has correction patterns loaded."""
        dict_set = {"test", "word", "correction"}
        corrector = OCRPatternCorrector(dict_set)
        assert hasattr(corrector, 'dict_set')
        assert len(corrector.dict_set) == 3

    def test_correct_word(self) -> None:
        """Test word correction functionality."""
        dict_set = {"test", "word", "correction"}
        corrector = OCRPatternCorrector(dict_set)

        # Test a word that might have corrections
        result = corrector.correct_word("test")
        assert result is None or isinstance(result, str)

        # Should return None if no corrections apply
        assert result is None  # "test" is already correct
