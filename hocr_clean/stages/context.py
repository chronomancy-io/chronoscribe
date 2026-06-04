"""Stage 7: Context-aware inflection correction using word frequencies.

This stage corrects OCR errors where a word was misread as a valid but
contextually wrong inflected form (e.g., "furthers" instead of "further",
"harms" instead of "harm").

Uses the wordfreq library to score word candidates based on frequency,
preferring more common forms when the context suggests an error.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from wordfreq import word_frequency

from hocr_clean.stages.layout import Paragraph
from hocr_clean.stages.parse import Token, TokenKind

if TYPE_CHECKING:
    pass


@dataclass(frozen=True)
class InflectionCandidate:
    """A candidate word form with its frequency score."""

    text: str
    frequency: float
    is_original: bool = False


class ContextCorrector:
    """Stage 7: Context-aware inflection correction using word frequencies.

    This corrector identifies words that may be OCR errors where a valid
    but contextually incorrect inflected form was recognized. It uses
    word frequency data to prefer more common forms.

    Key patterns detected:
    - Spurious plural 's' (furthers -> further, harms -> harm)
    - Spurious 'es' (physicals -> physical)
    - Spurious adjective 's' before nouns (particulars -> particular)
    """

    # Minimum frequency ratio: candidate must be this many times more frequent
    # than the original to trigger a correction
    MIN_FREQUENCY_RATIO = 10.0

    # Minimum absolute frequency for a correction candidate
    MIN_CANDIDATE_FREQUENCY = 1e-6

    # Words that should never be "corrected" (valid plurals, verbs, etc.)
    PROTECTED_WORDS: frozenset[str] = frozenset(
        [
            # Common valid plurals/verbs that might be incorrectly stemmed
            "is",
            "was",
            "has",
            "does",
            "goes",
            "this",
            "thus",
            "plus",
            "yes",
            "his",
            "its",
            "us",
            "as",
            "less",
            "pass",
            "class",
            "cross",
            "process",
            "access",
            "success",
            "address",
            "express",
            "progress",
            "stress",
            "press",
            "mass",
            "boss",
            "loss",
            "gross",
            "analysis",
            "basis",
            "crisis",
            "thesis",
            "hypothesis",
            "synthesis",
            "diagnosis",
            "emphasis",
            "genesis",
            "axis",
            "oasis",
            # Words ending in -ness, -less, -ous, etc.
            "unless",
            "wireless",
            "endless",
            "countless",
            "various",
            "previous",
            "obvious",
            "serious",
            "curious",
            "nervous",
            "famous",
            "enormous",
            # Scientific/technical terms that are valid
            "cybernetics",
            "mechanics",
            "dynamics",
            "physics",
            "mathematics",
            "statistics",
            "genetics",
            "electronics",
            "economics",
            "logistics",
        ]
    )

    # Patterns for generating stem candidates
    # Each tuple: (suffix to strip, replacement suffix, min_word_length). Applies to a
    # word made entirely of word characters whose stem before the suffix is >= 4 chars.
    INFLECTION_RULES: list[tuple[str, str, int]] = [
        ("s", "", 5),  # words -> word
        ("es", "", 6),  # boxes -> box
        ("ies", "y", 6),  # studies -> study
        ("ed", "", 5),  # walked -> walk
        ("ing", "", 6),  # walking -> walk
    ]

    def __init__(self, language: str = "en") -> None:
        """Initialize the context corrector.

        Args:
            language: Language code for word frequency lookups (default: 'en')
        """
        self.language = language

    def correct(self, paragraphs: list[Paragraph]) -> list[Paragraph]:
        """Apply context-aware correction to all paragraphs.

        Args:
            paragraphs: List of paragraphs to process

        Returns:
            List of corrected paragraphs
        """
        return [self._correct_paragraph(para) for para in paragraphs]

    def _correct_paragraph(self, para: Paragraph) -> Paragraph:
        """Correct inflection errors in a single paragraph.

        Args:
            para: Paragraph to correct

        Returns:
            Corrected paragraph
        """
        if not para.tokens:
            return para

        corrected_tokens: list[Token] = []
        tokens = para.tokens

        for i, token in enumerate(tokens):
            # Skip non-word tokens
            if token.kind != TokenKind.Word:
                corrected_tokens.append(token)
                continue

            # Skip protected words
            if token.text.lower() in self.PROTECTED_WORDS:
                corrected_tokens.append(token)
                continue

            # Get context words
            prev_word = self._get_prev_word(tokens, i)
            next_word = self._get_next_word(tokens, i)

            # Try to correct
            corrected = self._correct_token(token, prev_word, next_word)
            corrected_tokens.append(corrected)

        return Paragraph(corrected_tokens)

    def _correct_token(
        self,
        token: Token,
        prev_word: str | None,
        next_word: str | None,
    ) -> Token:
        """Attempt to correct a single token based on context.

        Args:
            token: Token to potentially correct
            prev_word: Previous word in context (or None)
            next_word: Next word in context (or None)

        Returns:
            Original or corrected token
        """
        text = token.text
        text_lower = text.lower()

        # Get frequency of original word
        original_freq = word_frequency(text_lower, self.language)

        # Generate stem candidates
        candidates = self._generate_candidates(text)

        if not candidates:
            return token

        # Score each candidate
        best_candidate: InflectionCandidate | None = None
        best_score = 0.0

        for candidate in candidates:
            # Skip if candidate is same as original
            if candidate.text.lower() == text_lower:
                continue

            # Get candidate frequency
            cand_freq = word_frequency(candidate.text.lower(), self.language)

            # Skip very rare candidates
            if cand_freq < self.MIN_CANDIDATE_FREQUENCY:
                continue

            # Calculate score based on frequency ratio
            if original_freq > 0:
                ratio = cand_freq / original_freq
            else:
                ratio = cand_freq * 1e8  # Treat zero-freq original as very rare

            # Apply context boost if candidate fits better
            context_boost = self._context_score(candidate.text, prev_word, next_word)

            score = ratio * context_boost

            if score > best_score:
                best_score = score
                best_candidate = candidate

        # Only correct if the best candidate is significantly better
        if best_candidate and best_score >= self.MIN_FREQUENCY_RATIO:
            # Preserve original case pattern
            corrected_text = self._preserve_case(text, best_candidate.text)

            return Token(
                text=corrected_text,
                conf=max(token.conf, 75.0),  # Mark as corrected
                bbox=token.bbox,
                page=token.page,
                kind=token.kind,
                para_id=getattr(token, "para_id", ""),
            )

        return token

    def _generate_candidates(self, text: str) -> list[InflectionCandidate]:
        """Generate potential stem candidates for a word.

        Args:
            text: Word to generate candidates for

        Returns:
            List of candidate forms
        """
        candidates: list[InflectionCandidate] = []
        text_lower = text.lower()
        # The old patterns anchored \w{4,}<suffix>$, so the whole word must be word
        # characters and the stem before the suffix must be at least 4 chars long.
        is_word = bool(text_lower) and all(c.isalnum() or c == "_" for c in text_lower)

        for suffix, repl, min_len in self.INFLECTION_RULES:
            if len(text) < min_len or not is_word:
                continue
            if not text_lower.endswith(suffix):
                continue
            stem_core = text_lower[: len(text_lower) - len(suffix)]
            if len(stem_core) < 4:
                continue
            stem = stem_core + repl
            # Check it's a valid word (has some frequency)
            freq = word_frequency(stem, self.language)
            if freq > 0:
                candidates.append(InflectionCandidate(text=stem, frequency=freq))

        return candidates

    def _context_score(
        self,
        candidate: str,
        prev_word: str | None,
        next_word: str | None,
    ) -> float:
        """Score a candidate based on surrounding context.

        Args:
            candidate: Candidate word
            prev_word: Previous word (or None)
            next_word: Next word (or None)

        Returns:
            Context score multiplier (>= 1.0)
        """
        score = 1.0
        cand_lower = candidate.lower()

        # Boost if candidate is an adjective followed by a noun
        # (e.g., "physical sciences" is better than "physicals sciences")
        if next_word:
            next_lower = next_word.lower()
            # Common noun suffixes that suggest preceding adjective
            if next_lower.endswith(("tion", "ment", "ness", "ity", "ence", "ance")):
                score *= 1.5
            # Plural nouns often follow adjectives
            if next_lower.endswith("s") and len(next_lower) > 3:
                score *= 1.3

        # Boost if preceded by common adjective-introducing words
        if prev_word:
            prev_lower = prev_word.lower()
            if prev_lower in ("the", "a", "an", "this", "that", "these", "those"):
                # After articles, prefer adjectives/nouns
                score *= 1.2
            if prev_lower in (
                "is",
                "are",
                "was",
                "were",
                "be",
                "been",
                "being",
            ) and not cand_lower.endswith("s"):
                # After copula, prefer adjectives
                score *= 1.3
            if prev_lower in (
                "to",
                "will",
                "would",
                "could",
                "should",
                "may",
                "might",
            ) and not cand_lower.endswith(("s", "ed", "ing")):
                # After modal/to, prefer base verb form
                score *= 1.5

        return score

    def _get_prev_word(self, tokens: list[Token], idx: int) -> str | None:
        """Get the previous word token's text.

        Args:
            tokens: Token list
            idx: Current index

        Returns:
            Previous word text or None
        """
        for i in range(idx - 1, -1, -1):
            if tokens[i].kind == TokenKind.Word:
                return tokens[i].text
        return None

    def _get_next_word(self, tokens: list[Token], idx: int) -> str | None:
        """Get the next word token's text.

        Args:
            tokens: Token list
            idx: Current index

        Returns:
            Next word text or None
        """
        for i in range(idx + 1, len(tokens)):
            if tokens[i].kind == TokenKind.Word:
                return tokens[i].text
        return None

    def _preserve_case(self, original: str, replacement: str) -> str:
        """Apply the case pattern of original to replacement.

        Args:
            original: Original word with case pattern
            replacement: Replacement word (lowercase)

        Returns:
            Replacement with case pattern matching original
        """
        if original.isupper():
            return replacement.upper()
        if original.istitle():
            return replacement.capitalize()
        if original[0].isupper() and original[1:].islower():
            return replacement.capitalize()
        return replacement
