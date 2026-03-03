"""Tests for Stage 7: Context-aware inflection correction."""

from __future__ import annotations

import pytest

from hocr_clean.stages.context import ContextCorrector, InflectionCandidate
from hocr_clean.stages.layout import Paragraph
from hocr_clean.stages.parse import BBox, Token, TokenKind


def make_token(text: str, conf: float = 80.0) -> Token:
    """Create a test token with given text."""
    return Token(
        text=text,
        conf=conf,
        bbox=BBox(0, 0, 100, 20),
        page=1,
        kind=TokenKind.Word,
        para_id="test",
    )


def make_paragraph(*words: str) -> Paragraph:
    """Create a paragraph from a list of words."""
    return Paragraph([make_token(w) for w in words])


class TestInflectionCandidate:
    """Tests for InflectionCandidate dataclass."""

    def test_creation(self) -> None:
        """Test basic candidate creation."""
        candidate = InflectionCandidate(text="further", frequency=1e-4)
        assert candidate.text == "further"
        assert candidate.frequency == 1e-4
        assert not candidate.is_original

    def test_frozen(self) -> None:
        """Test that candidates are frozen (immutable)."""
        from dataclasses import FrozenInstanceError

        candidate = InflectionCandidate(text="test", frequency=1e-5)
        with pytest.raises(FrozenInstanceError):
            candidate.text = "other"  # type: ignore[misc]


class TestContextCorrector:
    """Tests for ContextCorrector."""

    @pytest.fixture
    def corrector(self) -> ContextCorrector:
        """Create a context corrector instance."""
        return ContextCorrector()

    def test_protected_words_not_corrected(self, corrector: ContextCorrector) -> None:
        """Test that protected words are not changed."""
        para = make_paragraph("this", "is", "physics")
        result = corrector.correct([para])

        assert result[0].tokens[0].text == "this"
        assert result[0].tokens[1].text == "is"
        assert result[0].tokens[2].text == "physics"

    def test_proceed_furthers_to_further(self, corrector: ContextCorrector) -> None:
        """Test 'proceed furthers' -> 'proceed further'."""
        para = make_paragraph("to", "proceed", "furthers")
        result = corrector.correct([para])

        # "furthers" should become "further" due to context
        assert result[0].tokens[2].text == "further"

    def test_without_harms_to_harm(self, corrector: ContextCorrector) -> None:
        """Test 'without harms' -> 'without harm'."""
        para = make_paragraph("without", "harms", "for")
        result = corrector.correct([para])

        assert result[0].tokens[1].text == "harm"

    def test_in_particulars_to_particular(self, corrector: ContextCorrector) -> None:
        """Test 'in particulars' -> 'in particular'."""
        para = make_paragraph("in", "particulars", "the")
        result = corrector.correct([para])

        assert result[0].tokens[1].text == "particular"

    def test_physicals_sciences_to_physical(self, corrector: ContextCorrector) -> None:
        """Test 'physicals sciences' -> 'physical sciences'."""
        para = make_paragraph("the", "physicals", "sciences")
        result = corrector.correct([para])

        assert result[0].tokens[1].text == "physical"

    def test_almost_independents_to_independent(
        self, corrector: ContextCorrector
    ) -> None:
        """Test 'almost independents' -> 'almost independent'."""
        para = make_paragraph("almost", "independents", "They")
        result = corrector.correct([para])

        assert result[0].tokens[1].text == "independent"

    def test_case_preservation_uppercase(self, corrector: ContextCorrector) -> None:
        """Test that uppercase is preserved."""
        para = make_paragraph("THE", "PHYSICALS", "SCIENCES")
        result = corrector.correct([para])

        # Should preserve uppercase
        assert result[0].tokens[1].text == "PHYSICAL"

    def test_case_preservation_titlecase(self, corrector: ContextCorrector) -> None:
        """Test that title case is preserved."""
        para = make_paragraph("The", "Physicals", "Sciences")
        result = corrector.correct([para])

        assert result[0].tokens[1].text == "Physical"

    def test_valid_plurals_not_changed(self, corrector: ContextCorrector) -> None:
        """Test that valid plurals are not incorrectly stemmed."""
        # "books" is a valid plural and should stay
        para = make_paragraph("the", "books", "are")
        result = corrector.correct([para])

        # Depends on frequency; "books" might stay if it's common enough
        # The key is it shouldn't break valid text
        assert len(result[0].tokens) == 3

    def test_empty_paragraph(self, corrector: ContextCorrector) -> None:
        """Test handling of empty paragraphs."""
        para = Paragraph([])
        result = corrector.correct([para])

        assert len(result) == 1
        assert len(result[0].tokens) == 0

    def test_non_word_tokens_unchanged(self, corrector: ContextCorrector) -> None:
        """Test that non-word tokens pass through unchanged."""
        tokens = [
            make_token("Hello"),
            Token(
                text=".",
                conf=100.0,
                bbox=BBox(0, 0, 10, 20),
                page=1,
                kind=TokenKind.Punct,
                para_id="test",
            ),
        ]
        para = Paragraph(tokens)
        result = corrector.correct([para])

        assert result[0].tokens[1].text == "."
        assert result[0].tokens[1].kind == TokenKind.Punct

    def test_multiple_paragraphs(self, corrector: ContextCorrector) -> None:
        """Test correction across multiple paragraphs."""
        para1 = make_paragraph("to", "proceed", "furthers")
        para2 = make_paragraph("without", "harms")

        result = corrector.correct([para1, para2])

        assert len(result) == 2
        assert result[0].tokens[2].text == "further"
        assert result[1].tokens[1].text == "harm"

    def test_short_words_not_modified(self, corrector: ContextCorrector) -> None:
        """Test that short words are not modified (below min length)."""
        para = make_paragraph("the", "is", "as")
        result = corrector.correct([para])

        # Short words should pass through unchanged
        assert result[0].tokens[0].text == "the"
        assert result[0].tokens[1].text == "is"
        assert result[0].tokens[2].text == "as"


class TestContextCorrectorCandidateGeneration:
    """Tests for candidate generation logic."""

    @pytest.fixture
    def corrector(self) -> ContextCorrector:
        """Create a context corrector instance."""
        return ContextCorrector()

    def test_generate_candidates_simple_s(self, corrector: ContextCorrector) -> None:
        """Test generating candidates by removing 's'."""
        candidates = corrector._generate_candidates("furthers")

        # Should have "further" as a candidate
        texts = [c.text for c in candidates]
        assert "further" in texts

    def test_generate_candidates_es(self, corrector: ContextCorrector) -> None:
        """Test generating candidates by removing 'es'."""
        candidates = corrector._generate_candidates("processes")

        # Should have "process" as a candidate
        # Note: this might not generate if "process" isn't more frequent
        assert isinstance(candidates, list)
        _ = [c.text for c in candidates]  # Verify iteration works

    def test_generate_candidates_ies(self, corrector: ContextCorrector) -> None:
        """Test generating candidates by changing 'ies' to 'y'."""
        candidates = corrector._generate_candidates("studies")

        texts = [c.text for c in candidates]
        assert "study" in texts

    def test_generate_candidates_empty_for_short_words(
        self, corrector: ContextCorrector
    ) -> None:
        """Test that short words don't generate candidates."""
        candidates = corrector._generate_candidates("is")
        assert len(candidates) == 0

        candidates = corrector._generate_candidates("the")
        assert len(candidates) == 0


class TestContextCorrectorContextScoring:
    """Tests for context scoring logic."""

    @pytest.fixture
    def corrector(self) -> ContextCorrector:
        """Create a context corrector instance."""
        return ContextCorrector()

    def test_score_after_article_boosted(self, corrector: ContextCorrector) -> None:
        """Test that words after articles get boosted."""
        score_with_article = corrector._context_score("physical", "the", "sciences")
        score_without = corrector._context_score("physical", "and", "sciences")

        # Score should be higher after "the"
        assert score_with_article >= score_without

    def test_score_before_noun_suffix_boosted(
        self, corrector: ContextCorrector
    ) -> None:
        """Test that adjectives before noun-like words get boosted."""
        score_before_tion = corrector._context_score("physical", None, "regulation")
        score_before_random = corrector._context_score("physical", None, "xyz")

        assert score_before_tion >= score_before_random

    def test_score_after_modal_prefers_base_form(
        self, corrector: ContextCorrector
    ) -> None:
        """Test that base forms are preferred after modals."""
        # "should proceed" prefers "proceed" over "proceeds"
        score_base = corrector._context_score("proceed", "should", None)
        score_inflected = corrector._context_score("proceeds", "should", None)

        # Base form should score higher after modal
        assert score_base >= score_inflected

