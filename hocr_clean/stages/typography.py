"""Stage 4: Typography Normalizer - Fix ligatures, quotes, dashes, ellipses."""

from __future__ import annotations

from hocr_clean.stages.layout import Paragraph
from hocr_clean.stages.parse import Token


class TypographyNormalizer:
    """Normalize typography issues in OCR output."""

    # Ligature replacements
    LIGATURE_MAP: dict[str, str] = {
        "ﬁ": "fi",
        "ﬂ": "fl",
        "ﬀ": "ff",
        "ﬃ": "ffi",
        "ﬄ": "ffl",
        "ﬅ": "st",
        "ﬆ": "st",
        "Ꜳ": "AA",
        "ꜳ": "aa",
        "Æ": "AE",
        "æ": "ae",
        "Œ": "OE",
        "œ": "oe",
    }

    # Quote normalization (curly to straight for consistency)
    QUOTE_MAP: dict[str, str] = {
        "'": "'",  # Right single quote
        "‚": "'",  # Single low-9 quote
        "‛": "'",  # Single high-reversed-9 quote
        """: '"',  # Left double quote
        """: '"',  # Right double quote
        "„": '"',  # Double low-9 quote
        "‟": '"',  # Double high-reversed-9 quote
    }

    # Dash normalization - convert to proper Unicode dashes
    DASH_MAP: dict[str, str] = {
        "‐": "-",  # Unicode hyphen to ASCII hyphen
        "‑": "-",  # Non-breaking hyphen to ASCII hyphen
        "‒": "–",  # Figure dash to en-dash
        "−": "-",  # Minus sign to hyphen
    }

    # Patterns for dash sequences that should become em-dashes
    # Applied after single-character replacements

    # Ellipsis normalization
    ELLIPSIS_MAP: dict[str, str] = {
        "…": "...",  # Horizontal ellipsis
        "⋯": "...",  # Midline horizontal ellipsis
    }

    def normalize(self, paragraphs: list[Paragraph]) -> list[Paragraph]:
        """Apply typography fixes to all paragraphs.

        Args:
            paragraphs: List of paragraphs to process

        Returns:
            List of paragraphs with normalized typography
        """
        normalized: list[Paragraph] = []

        for para in paragraphs:
            normalized_tokens = [self._normalize_token(t) for t in para.tokens]
            # Apply quote balancing across whole paragraph
            normalized_tokens = self._balance_quotes(normalized_tokens)
            normalized.append(Paragraph(normalized_tokens))

        return normalized

    def _normalize_token(self, token: Token) -> Token:
        """Fix character-level issues in a single token.

        Args:
            token: Token to normalize

        Returns:
            New token with normalized text
        """
        text = token.text

        # Apply ligature replacements
        for lig, replacement in self.LIGATURE_MAP.items():
            text = text.replace(lig, replacement)

        # Apply quote normalization
        for old, new in self.QUOTE_MAP.items():
            text = text.replace(old, new)

        # Apply dash normalization
        for old, new in self.DASH_MAP.items():
            text = text.replace(old, new)

        # Convert double-hyphen to em-dash (common in typewritten/OCR text)
        text = text.replace("--", "—")

        # Apply ellipsis normalization
        for old, new in self.ELLIPSIS_MAP.items():
            text = text.replace(old, new)

        # Fix common OCR errors with spaces
        text = self._fix_spacing_issues(text)

        # Return new token with same metadata but normalized text
        return Token(
            text=text,
            conf=token.conf,
            bbox=token.bbox,
            page=token.page,
            kind=token.kind,
            para_id=getattr(token, 'para_id', ''),
        )

    def _fix_spacing_issues(self, text: str) -> str:
        """Fix common spacing issues in OCR output.

        Args:
            text: Text to fix

        Returns:
            Fixed text
        """
        # Remove leading/trailing spaces within a token
        text = text.strip()

        # Fix double spaces
        while "  " in text:
            text = text.replace("  ", " ")

        return text

    def _balance_quotes(self, tokens: list[Token]) -> list[Token]:
        """Balance quotes across a paragraph.

        This tracks open/close state and converts straight quotes
        to proper curly quotes based on context.

        Args:
            tokens: List of tokens in paragraph

        Returns:
            Tokens with balanced quotes
        """
        # Curly quote characters
        OPEN_DOUBLE = "\u201c"  # "
        CLOSE_DOUBLE = "\u201d"  # "
        OPEN_SINGLE = "\u2018"  # '
        CLOSE_SINGLE = "\u2019"  # '

        # Track quote state
        double_quote_open = False
        single_quote_open = False

        result: list[Token] = []

        for token in tokens:
            new_text = ""

            for i, ch in enumerate(token.text):
                if ch == '"':
                    if double_quote_open:
                        new_text += CLOSE_DOUBLE
                    else:
                        new_text += OPEN_DOUBLE
                    double_quote_open = not double_quote_open
                elif ch == "'":
                    # Check if it's likely an apostrophe vs quote
                    if self._is_apostrophe(token.text, i):
                        new_text += CLOSE_SINGLE  # Apostrophe uses closing quote
                    elif single_quote_open:
                        new_text += CLOSE_SINGLE
                        single_quote_open = False
                    else:
                        new_text += OPEN_SINGLE
                        single_quote_open = True
                else:
                    new_text += ch

            result.append(
                Token(
                    text=new_text,
                    conf=token.conf,
                    bbox=token.bbox,
                    page=token.page,
                    kind=token.kind,
                    para_id=getattr(token, 'para_id', ''),
                )
            )

        return result

    def _is_apostrophe(self, text: str, pos: int) -> bool:
        """Determine if a single quote at position is an apostrophe.

        Args:
            text: Full token text
            pos: Position of the quote character

        Returns:
            True if likely an apostrophe
        """
        # Apostrophe is typically between letters (e.g., "don't", "it's")
        has_letter_before = pos > 0 and text[pos - 1].isalpha()
        has_letter_after = pos < len(text) - 1 and text[pos + 1].isalpha()

        # Common contractions pattern
        if has_letter_before and has_letter_after:
            return True

        # Possessive at end (e.g., "James'")
        return bool(has_letter_before and pos == len(text) - 1)

