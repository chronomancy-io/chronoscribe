"""Stage 5: Confidence-Based Correction using CDE Decision Table.

This stage applies Coleman Dimensional Encoding to make intelligent
correction decisions based on 5 quantized dimensions.
"""

from __future__ import annotations

from pathlib import Path

from hocr_clean.cde.decision_table import CDEDecisionTable
from hocr_clean.cde.dimensions import LayoutContext, OCRDimensions
from hocr_clean.stages.layout import Paragraph
from hocr_clean.stages.parse import Token


class CDEHighConfidenceFilter:
    """Stage 5: Apply CDE for intelligent OCR correction."""

    # Threshold above which we skip CDE lookup (fast path)
    HIGH_CONF_THRESHOLD = 85

    def __init__(
        self,
        dict_set: set[str],
        domain_terms: set[str] | None = None,
    ) -> None:
        """Initialize CDE filter.

        Args:
            dict_set: Set of valid dictionary words (lowercase)
            domain_terms: Optional set of domain-specific terms
        """
        self.dict = dict_set
        self.domain_terms = domain_terms or set()
        self.decision_table = CDEDecisionTable(dict_set, domain_terms)

    @classmethod
    def from_files(
        cls,
        dict_path: str | Path,
        domain_path: str | Path | None = None,
    ) -> CDEHighConfidenceFilter:
        """Create filter from dictionary and domain term files.

        Args:
            dict_path: Path to dictionary file
            domain_path: Optional path to domain terms file

        Returns:
            Configured CDEHighConfidenceFilter
        """
        # Load dictionary
        dict_set: set[str] = set()
        with open(dict_path, encoding="utf-8") as f:
            for line in f:
                word = line.strip().lower()
                if word and not word.startswith("#"):
                    dict_set.add(word)

        # Load domain terms
        domain_terms: set[str] | None = None
        if domain_path:
            domain_terms = set()
            with open(domain_path, encoding="utf-8") as f:
                for line in f:
                    term = line.strip().lower()
                    if term and not term.startswith("#"):
                        domain_terms.add(term)

        return cls(dict_set, domain_terms)

    def filter(self, paragraphs: list[Paragraph]) -> list[Paragraph]:
        """Apply CDE correction to all paragraphs.

        Args:
            paragraphs: List of paragraphs to process

        Returns:
            List of corrected paragraphs
        """
        result: list[Paragraph] = []

        for para in paragraphs:
            corrected_tokens = self._filter_paragraph(para.tokens)
            result.append(Paragraph(corrected_tokens))

        return result

    def _filter_paragraph(self, tokens: list[Token]) -> list[Token]:
        """Process tokens through CDE decision table.

        Args:
            tokens: List of tokens in paragraph

        Returns:
            List of corrected tokens
        """
        output: list[Token] = []

        for i, token in enumerate(tokens):
            # Fast path: high confidence tokens pass through
            if token.conf >= self.HIGH_CONF_THRESHOLD:
                output.append(token)
                continue

            # Quantize dimensions for CDE lookup
            in_dict = token.text.lower() in self.dict
            context = self._infer_context(token, i, tokens)
            signature = self.decision_table.get_signature(
                token.conf, token.text, in_dict, context
            )
            action = self.decision_table.lookup(signature)

            # Apply action
            if action == "keep":
                output.append(token)
            elif action == "attempt_fix":
                fixed = self._find_best_candidate(token)
                output.append(fixed if fixed else token)
            elif action == "keep_with_boost":
                # Boost confidence to mark as validated
                boosted = Token(
                    text=token.text,
                    conf=max(token.conf, 75.0),
                    bbox=token.bbox,
                    page=token.page,
                    kind=token.kind,
                    para_id=getattr(token, 'para_id', ''),
                )
                output.append(boosted)
            else:
                # Default: keep
                output.append(token)

        return output

    def _infer_context(
        self, token: Token, idx: int, tokens: list[Token]
    ) -> LayoutContext:
        """Infer layout context for a token.

        Args:
            token: Current token
            idx: Index in token list
            tokens: Full token list

        Returns:
            Layout context classification
        """
        # Check if isolated (single token paragraph)
        if len(tokens) == 1:
            return "isolated"

        # Check if start of paragraph
        if idx == 0:
            return "start_para"

        # Check if end of line (next token on different y)
        if idx + 1 < len(tokens):
            next_token = tokens[idx + 1]
            # Vertical drop indicates end of line
            if next_token.bbox.y0 > token.bbox.y1:
                return "end_of_line"

        # Check if last token
        if idx == len(tokens) - 1:
            return "end_of_line"

        return "mid_line"

    def _find_best_candidate(self, token: Token) -> Token | None:
        """Generate candidates and pick best match.

        Uses single-character substitution to find valid dictionary words.

        Args:
            token: Token to correct

        Returns:
            Corrected token or None if no good candidate found
        """
        text = token.text
        candidates: list[str] = []

        # Try single-character substitutions
        for ch_idx in range(len(text)):
            original_char = text[ch_idx].lower()

            # Get visually confusable characters
            confusables = OCRDimensions.get_confusable_chars(original_char)

            for candidate_ch in confusables:
                # Build candidate word
                if text[ch_idx].isupper():
                    candidate_ch = candidate_ch.upper()
                candidate = text[:ch_idx] + candidate_ch + text[ch_idx + 1 :]

                # Check if valid
                if candidate.lower() in self.dict:
                    candidates.append(candidate)

        # Also try common letter substitutions
        for ch_idx in range(len(text)):
            for candidate_ch in "abcdefghijklmnopqrstuvwxyz":
                # Preserve case
                if text[ch_idx].isupper():
                    candidate_ch = candidate_ch.upper()
                candidate = text[:ch_idx] + candidate_ch + text[ch_idx + 1 :]

                if candidate.lower() in self.dict and candidate not in candidates:
                    candidates.append(candidate)

        # Only return if we have exactly one candidate (unambiguous fix)
        if len(candidates) == 1:
            return Token(
                text=candidates[0],
                conf=75.0,  # Mark as corrected
                bbox=token.bbox,
                page=token.page,
                kind=token.kind,
                para_id=getattr(token, 'para_id', ''),
            )

        # Multiple candidates - ambiguous, don't change
        return None

