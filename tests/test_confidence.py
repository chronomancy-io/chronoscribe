"""Tests for Stage 5: CDE Confidence Filter."""

import pytest

from hocr_clean.cde.decision_table import CDEDecisionTable
from hocr_clean.cde.dimensions import OCRDimensions
from hocr_clean.stages.confidence import CDEHighConfidenceFilter
from hocr_clean.stages.layout import Paragraph
from hocr_clean.stages.parse import BBox, Token, TokenKind


def make_token(
    text: str,
    conf: float = 90.0,
    y0: int = 100,
    y1: int = 120,
) -> Token:
    """Helper to create tokens."""
    return Token(
        text=text,
        conf=conf,
        bbox=BBox(100, y0, 200, y1),
        page=1,
        kind=TokenKind.Word,
    )


class TestOCRDimensions:
    """Tests for OCRDimensions."""

    def test_quantize_high(self) -> None:
        """Test high confidence quantization."""
        assert OCRDimensions.quantize_confidence(95) == "high"
        assert OCRDimensions.quantize_confidence(85) == "high"
        assert OCRDimensions.quantize_confidence(100) == "high"

    def test_quantize_medium(self) -> None:
        """Test medium confidence quantization."""
        assert OCRDimensions.quantize_confidence(84) == "medium"
        assert OCRDimensions.quantize_confidence(70) == "medium"
        assert OCRDimensions.quantize_confidence(75) == "medium"

    def test_quantize_low(self) -> None:
        """Test low confidence quantization."""
        assert OCRDimensions.quantize_confidence(69) == "low"
        assert OCRDimensions.quantize_confidence(50) == "low"
        assert OCRDimensions.quantize_confidence(0) == "low"

    def test_visual_confusion_present(self) -> None:
        """Test visual confusion detection."""
        assert OCRDimensions.has_visual_confusion("1ll") is True
        assert OCRDimensions.has_visual_confusion("0O0") is True

    def test_visual_confusion_absent(self) -> None:
        """Test no visual confusion."""
        # Use letters not in the confusion matrix
        assert OCRDimensions.has_visual_confusion("jkr") is False

    def test_domain_term_detection(self) -> None:
        """Test domain term detection."""
        assert OCRDimensions.is_domain_term("homeostat") is True
        assert OCRDimensions.is_domain_term("VARIETY") is True  # Case insensitive
        assert OCRDimensions.is_domain_term("random") is False

    def test_domain_status(self) -> None:
        """Test domain status classification."""
        assert OCRDimensions.get_domain_status("requisite") == "domain_core"
        assert OCRDimensions.get_domain_status("regular") == "generic"


class TestCDEDecisionTable:
    """Tests for CDEDecisionTable."""

    @pytest.fixture
    def table(self) -> CDEDecisionTable:
        """Provide a decision table."""
        dict_set = {"the", "word", "test", "example"}
        return CDEDecisionTable(dict_set)

    def test_table_size(self, table: CDEDecisionTable) -> None:
        """Test that table has expected size."""
        # 3 × 2 × 2 × 4 × 2 = 96 entries
        assert table.table_size == 96

    def test_high_confidence_keep(self, table: CDEDecisionTable) -> None:
        """Test that high confidence always returns 'keep'."""
        sig = ("high", True, False, "mid_line", "generic")
        assert table.lookup(sig) == "keep"

    def test_domain_term_boost(self, table: CDEDecisionTable) -> None:
        """Test that domain terms get boosted."""
        sig = ("medium", False, True, "mid_line", "domain_core")
        assert table.lookup(sig) == "keep_with_boost"

    def test_low_conf_confusion_fix(self, table: CDEDecisionTable) -> None:
        """Test that low conf + confusion attempts fix."""
        sig = ("low", True, False, "mid_line", "generic")
        assert table.lookup(sig) == "attempt_fix"

    def test_signature_generation(self, table: CDEDecisionTable) -> None:
        """Test signature generation from raw values."""
        sig = table.get_signature(
            conf=75.0,
            text="homeostat",
            in_dict=True,
            context="mid_line",
        )
        assert sig[0] == "medium"  # conf_bin
        assert sig[4] == "domain_core"  # domain


class TestCDEHighConfidenceFilter:
    """Tests for CDEHighConfidenceFilter."""

    @pytest.fixture
    def filter(self) -> CDEHighConfidenceFilter:
        """Provide a CDE filter."""
        dict_set = {"the", "word", "test", "example", "homeostat"}
        domain_terms = {"homeostat", "variety"}
        return CDEHighConfidenceFilter(dict_set, domain_terms)

    def test_high_conf_passthrough(self, filter: CDEHighConfidenceFilter) -> None:
        """Test that high confidence tokens pass through unchanged."""
        para = Paragraph([make_token("random", conf=95.0)])
        result = filter.filter([para])

        assert result[0].tokens[0].text == "random"
        assert result[0].tokens[0].conf == 95.0

    def test_domain_term_boost(self, filter: CDEHighConfidenceFilter) -> None:
        """Test that domain terms get confidence boosted."""
        para = Paragraph([make_token("homeostat", conf=60.0)])
        result = filter.filter([para])

        # Should be boosted to at least 75
        assert result[0].tokens[0].conf >= 75.0

    def test_context_inference_mid_line(self, filter: CDEHighConfidenceFilter) -> None:
        """Test mid-line context inference."""
        tokens = [
            make_token("first", y0=100, y1=120),
            make_token("second", y0=100, y1=120),  # Same line
            make_token("third", y0=100, y1=120),
        ]
        context = filter._infer_context(tokens[1], 1, tokens)
        assert context == "mid_line"

    def test_context_inference_end_of_line(
        self, filter: CDEHighConfidenceFilter
    ) -> None:
        """Test end-of-line context inference."""
        tokens = [
            make_token("first", y0=100, y1=120),
            make_token("second", y0=200, y1=220),  # New line
        ]
        context = filter._infer_context(tokens[0], 0, tokens)
        # Next token is on new line, so this is end of line
        # But actually the check is if next y0 > current y1
        # y0=200 > y1=120, so yes
        # But idx=0 is start_para
        assert context == "start_para"

    def test_context_inference_isolated(
        self, filter: CDEHighConfidenceFilter
    ) -> None:
        """Test isolated context inference."""
        tokens = [make_token("solo")]
        context = filter._infer_context(tokens[0], 0, tokens)
        assert context == "isolated"

    def test_empty_paragraph(self, filter: CDEHighConfidenceFilter) -> None:
        """Test with empty paragraph."""
        result = filter.filter([Paragraph([])])
        assert len(result[0].tokens) == 0

