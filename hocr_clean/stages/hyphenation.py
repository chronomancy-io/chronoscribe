"""Stage 3: Hyphenation Fixer - Rejoin words split across line breaks."""

from __future__ import annotations

import string
from itertools import takewhile
from pathlib import Path

from hocr_clean.stages.layout import Paragraph
from hocr_clean.stages.parse import BBox, Token, TokenKind

_ASCII_LETTERS = frozenset(string.ascii_letters)


def _leading_letters(text: str) -> str:
    """Return the leading run of ASCII letters (replaces ``^[a-zA-Z]+``)."""
    return "".join(takewhile(lambda c: c in _ASCII_LETTERS, text))


class HyphenationFixer:
    """Rejoin hyphenated words that were split across line breaks.

    Handles cases where OCR may have combined multiple words into one token
    (e.g., "gists, sociologists" instead of separate tokens).
    """

    def __init__(self, dictionary: set[str] | Path | str) -> None:
        """Initialize fixer with dictionary.

        Args:
            dictionary: Either a set of valid words, or path to dictionary file
        """
        if isinstance(dictionary, set):
            self.dict = dictionary
        else:
            self.dict = self._load_dictionary(Path(dictionary))

    def _load_dictionary(self, path: Path) -> set[str]:
        """Load dictionary from file.

        Args:
            path: Path to dictionary file (one word per line)

        Returns:
            Set of lowercase words
        """
        words: set[str] = set()
        with open(path, encoding="utf-8") as f:
            for line in f:
                word = line.strip().lower()
                if word and not word.startswith("#"):
                    words.add(word)
        return words

    def fix(self, paragraphs: list[Paragraph]) -> list[Paragraph]:
        """Fix hyphenation in all paragraphs.

        Args:
            paragraphs: List of paragraphs to process

        Returns:
            List of paragraphs with hyphenation fixed
        """
        fixed_paragraphs: list[Paragraph] = []

        for para in paragraphs:
            fixed_tokens = self._fix_paragraph(para.tokens)
            fixed_paragraphs.append(Paragraph(fixed_tokens))

        return fixed_paragraphs

    def _fix_paragraph(self, tokens: list[Token]) -> list[Token]:
        """Process a single paragraph's tokens.

        Args:
            tokens: List of tokens in paragraph

        Returns:
            List of tokens with hyphenation fixed
        """
        if not tokens:
            return []

        result: list[Token] = []
        i = 0

        while i < len(tokens):
            token = tokens[i]

            # Check for end-of-line hyphen
            if self._is_hyphenated(token) and i + 1 < len(tokens):
                next_token = tokens[i + 1]

                # Check if next token is on a new line (y position differs)
                # Also accept if within same paragraph (tokens linearized from hOCR lines)
                is_new_line = (
                    next_token.bbox.y0 > token.bbox.y1
                    or token.para_id == next_token.para_id
                )

                if is_new_line:
                    # Try to merge - handle case where next token has multiple words
                    merge_result = self._try_merge(token, next_token)

                    if merge_result:
                        merged_token, remaining_text = merge_result
                        result.append(merged_token)

                        # If there's remaining text, create a new token for it
                        if remaining_text:
                            remainder = Token(
                                text=remaining_text,
                                conf=next_token.conf,
                                bbox=next_token.bbox,
                                page=next_token.page,
                                kind=next_token.kind,
                                para_id=next_token.para_id,
                            )
                            result.append(remainder)

                        i += 2
                        continue

            result.append(token)
            i += 1

        return result

    def _try_merge(self, first: Token, second: Token) -> tuple[Token, str] | None:
        """Try to merge hyphenated token with next token.

        Handles cases where the second token contains multiple words
        (e.g., "gists, sociologists" from OCR).

        Args:
            first: Token ending with hyphen
            second: Next token

        Returns:
            Tuple of (merged_token, remaining_text) or None if merge fails
        """
        prefix = first.text[:-1]  # Remove trailing hyphen

        # First try: merge with entire next token
        full_candidate = prefix + second.text
        if self._is_valid_word(full_candidate):
            merged = self._merge_tokens(first, second, full_candidate)
            return (merged, "")

        # Second try: merge with just the first word of next token
        first_word = _leading_letters(second.text)
        if first_word:
            candidate = prefix + first_word

            if self._is_valid_word(candidate):
                # Get remaining text after the first word
                remaining = second.text[len(first_word) :]

                # Check for trailing punctuation that should attach to merged word
                punct_to_attach = ""
                if remaining and remaining[0] in ",.;:!?":
                    punct_to_attach = remaining[0]
                    remaining = remaining[1:]

                # Strip leading space from remaining
                remaining = remaining.lstrip(" ")

                # Attach any punctuation to the merged word
                merged_text = candidate + punct_to_attach
                merged = self._merge_tokens(first, second, merged_text)
                return (merged, remaining)

        return None

    def _is_hyphenated(self, token: Token) -> bool:
        """Check if token ends with a hyphen.

        Args:
            token: Token to check

        Returns:
            True if token ends with hyphen
        """
        return token.text.endswith("-") and len(token.text) > 1

    def _is_valid_word(self, word: str) -> bool:
        """Check if word is in dictionary.

        Args:
            word: Word to validate

        Returns:
            True if word is valid
        """
        return word.lower() in self.dict

    def _merge_tokens(self, first: Token, second: Token, merged_text: str) -> Token:
        """Merge two tokens into one.

        Args:
            first: First token (with trailing hyphen)
            second: Second token (continuation)
            merged_text: Combined text

        Returns:
            New merged token
        """
        # Average confidence
        avg_conf = (first.conf + second.conf) / 2.0

        # Combined bounding box
        merged_bbox = BBox(
            x0=min(first.bbox.x0, second.bbox.x0),
            y0=min(first.bbox.y0, second.bbox.y0),
            x1=max(first.bbox.x1, second.bbox.x1),
            y1=max(first.bbox.y1, second.bbox.y1),
        )

        return Token(
            text=merged_text,
            conf=avg_conf,
            bbox=merged_bbox,
            page=first.page,
            kind=TokenKind.Word,
        )
