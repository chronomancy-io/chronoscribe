"""CDE Capitalization Normalizer.

This module implements capitalization correction using the CDE framework.

The key insight: Mid-word capitals are almost always OCR errors. We can
detect them with a simple pattern and correct them using dictionary validation.

CDE Dimensions:
1. Position: Where is the capital? (start, mid-word, after-hyphen)
2. Context: What kind of word is it? (acronym, proper noun, regular word)
3. Dictionary: Is the lowercase version a valid word?

Decision Table:
| Position | Context     | In Dict | Action           |
|----------|-------------|---------|------------------|
| start    | any         | any     | keep             |
| mid      | acronym     | any     | keep             |
| mid      | regular     | yes     | lowercase        |
| mid      | regular     | no      | try corrections  |
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto

# Quote handling for _fix_title_case_in_quotes: opening quote -> required closing quote.
_OPEN_TO_CLOSE_QUOTE = {'"': '"', "“": "”"}
_CLOSE_QUOTES = frozenset({'"', "”"})


def _alpha_words(content: str) -> list[str]:
    """Return runs of ``[A-Za-z][A-Za-z'-]*`` (a letter then letters/apostrophes/hyphens)."""
    words: list[str] = []
    i = 0
    length = len(content)
    while i < length:
        ch = content[i]
        if ch.isascii() and ch.isalpha():
            start = i
            i += 1
            while i < length and (
                content[i] in "'-" or (content[i].isascii() and content[i].isalpha())
            ):
                i += 1
            words.append(content[start:i])
        else:
            i += 1
    return words


def _capitalize_first_alpha(content: str) -> str:
    """Upper-case the first alphabetic character (if lower); leave the rest as is."""
    for idx, ch in enumerate(content):
        if ch.isalpha():
            if ch.islower():
                return content[:idx] + ch.upper() + content[idx + 1 :]
            return content
    return content


class CapPosition(Enum):
    """Position of capital letter in word."""

    START = auto()  # First character
    MID = auto()  # Middle of word
    AFTER_HYPHEN = auto()  # After hyphen (e.g., "X-Ray")
    ALL_CAPS = auto()  # Entire word is caps


class WordContext(Enum):
    """Context classification for the word."""

    ACRONYM = auto()  # All caps or mixed like "PhD", "DNA"
    PROPER_NOUN = auto()  # Capitalized first letter only
    CAMEL_CASE = auto()  # Intentional camelCase (rare in prose)
    OCR_ERROR = auto()  # Mid-word cap that looks like OCR error


@dataclass
class CapAnalysis:
    """Analysis of a word's capitalization."""

    word: str
    position: CapPosition
    context: WordContext
    mid_cap_indices: list[int]  # Positions of mid-word capitals


class CapitalizationNormalizer:
    """CDE-based capitalization normalizer.

    Uses dimensional analysis to detect and fix OCR capitalization errors
    while preserving intentional capitalization (acronyms, proper nouns).
    """

    # Common acronyms and intentionally mixed-case words to preserve
    PRESERVE_PATTERNS: set[str] = {
        "PhD",
        "DNA",
        "RNA",
        "CPU",
        "GPU",
        "AI",
        "ML",
        "UK",
        "US",
        "USA",
        "IEEE",
        "ACM",
        "MIT",
        "UCLA",
        "NASA",
        "NATO",
        "UNESCO",
        "MHz",
        "GHz",
        "kHz",
        "mV",
        "pH",
        "dB",
        "kB",
        "MB",
        "GB",
        "TB",
        "JavaScript",
        "TypeScript",
        "GitHub",
        "YouTube",
        "LinkedIn",
        "McDonald",
        "MacBook",
        "iPhone",
        "iPad",
        "iOS",
        "macOS",
    }

    def __init__(self, dict_set: set[str] | None = None) -> None:
        """Initialize normalizer.

        Args:
            dict_set: Dictionary of valid words (lowercase)
        """
        self.dict_set = dict_set or set()

    def normalize(self, text: str) -> str:
        """Normalize capitalization in text.

        Args:
            text: Input text

        Returns:
            Text with OCR capitalization errors fixed
        """
        # Process word by word, preserving whitespace
        result: list[str] = []
        tokens = self._split_preserving_whitespace(text)

        for token in tokens:
            if token.isspace() or not token:
                result.append(token)
            else:
                result.append(self._normalize_word(token))

        normalized = "".join(result)
        return self._fix_title_case_in_quotes(normalized)

    @staticmethod
    def _split_preserving_whitespace(text: str) -> list[str]:
        """Split text into tokens preserving whitespace as separate tokens."""
        tokens: list[str] = []
        current = ""
        in_space = False

        for c in text:
            is_space = c.isspace()
            if is_space != in_space:
                if current:
                    tokens.append(current)
                current = c
                in_space = is_space
            else:
                current += c

        if current:
            tokens.append(current)

        return tokens

    def _normalize_word(self, word: str) -> str:
        """Normalize a single word.

        Args:
            word: Word to normalize

        Returns:
            Normalized word
        """
        # Skip empty or very short
        if len(word) < 2:
            return word

        # Analyze the word
        analysis = self._analyze(word)

        # Apply decision table
        return self._apply_decision(analysis)

    def _analyze(self, word: str) -> CapAnalysis:
        """Analyze word capitalization.

        Args:
            word: Word to analyze

        Returns:
            CapAnalysis with dimensional breakdown
        """
        # Find mid-word capitals (after position 0)
        mid_caps = [i for i, c in enumerate(word) if i > 0 and c.isupper()]

        # Determine position
        if word.isupper():
            position = CapPosition.ALL_CAPS
        elif not mid_caps:
            position = CapPosition.START
        elif "-" in word:
            # Check if caps are after hyphens
            hyphen_pos = {i + 1 for i, c in enumerate(word) if c == "-"}
            if all(i in hyphen_pos for i in mid_caps):
                position = CapPosition.AFTER_HYPHEN
            else:
                position = CapPosition.MID
        else:
            position = CapPosition.MID

        # Determine context
        context = self._classify_context(word, position, mid_caps)

        return CapAnalysis(
            word=word,
            position=position,
            context=context,
            mid_cap_indices=mid_caps,
        )

    def _classify_context(
        self,
        word: str,
        position: CapPosition,
        mid_caps: list[int],
    ) -> WordContext:
        """Classify the word context.

        Args:
            word: The word
            position: Capital position
            mid_caps: Indices of mid-word capitals

        Returns:
            Word context classification
        """
        # Check against known patterns
        if word in self.PRESERVE_PATTERNS:
            return WordContext.ACRONYM

        # All caps = acronym
        if position == CapPosition.ALL_CAPS:
            return WordContext.ACRONYM

        # No mid caps = proper noun (first letter cap only)
        if not mid_caps:
            return WordContext.PROPER_NOUN

        # Mid-word caps are almost always OCR errors in prose text
        # The key insight: natural prose rarely has mid-word caps
        # Real camelCase only appears in code/technical identifiers

        # Check if it looks like an intentional identifier (all letters, no spaces)
        # AND is a known term (e.g., JavaScript, GitHub)
        if word in self.PRESERVE_PATTERNS:
            return WordContext.CAMEL_CASE

        # Otherwise, mid-word caps = OCR error
        return WordContext.OCR_ERROR

    def _apply_decision(self, analysis: CapAnalysis) -> str:
        """Apply CDE decision table.

        Args:
            analysis: Word analysis

        Returns:
            Corrected word
        """
        word = analysis.word

        # Decision: Keep as-is
        if analysis.position in (CapPosition.START, CapPosition.ALL_CAPS):
            return word

        if analysis.position == CapPosition.AFTER_HYPHEN:
            return word

        if analysis.context in (WordContext.ACRONYM, WordContext.CAMEL_CASE):
            return word

        if analysis.context == WordContext.PROPER_NOUN:
            return word

        # Decision: OCR error - try to fix
        if analysis.context == WordContext.OCR_ERROR:
            return self._fix_ocr_caps(analysis)

        return word

    def _fix_ocr_caps(self, analysis: CapAnalysis) -> str:
        """Fix OCR capitalization error.

        Strategy:
        1. Try ligature expansion / word splitting first
        2. Try simple lowercase normalization
        3. Fall back to simple lowercase

        Args:
            analysis: Word analysis

        Returns:
            Fixed word
        """
        word = analysis.word

        # Try OCR pattern correction first
        # This handles ligature expansion (H = li) and word splits (technicalJournal)
        corrected = self._try_ligature_expansion(word, analysis.mid_cap_indices)
        if corrected:
            # Word split returns space-separated words
            if " " in corrected:
                return corrected
            # Single word - check dictionary
            if corrected.lower() in self.dict_set:
                return corrected

        # Preserve first letter case, lowercase the rest
        normalized = word[0] + word[1:].lower() if len(word) > 0 else word

        # Check if normalized version is valid
        if normalized.lower() in self.dict_set:
            return normalized

        # Fall back to simple normalization
        return normalized

    @staticmethod
    def _fix_title_case_in_quotes(text: str) -> str:
        """Capitalize the first word of quoted titles in context.

        Applies only when a quoted string follows the word "title" and
        already contains other capitalized words, which strongly suggests
        a title-case context rather than a quoted sentence.
        """
        low = text.lower()
        out: list[str] = []
        i = 0
        length = len(text)
        while True:
            idx = low.find("title", i)
            if idx < 0:
                out.append(text[i:])
                return "".join(out)

            end = idx + len("title")
            before = text[idx - 1] if idx > 0 else ""
            # \btitle\s+ : a word boundary before "title", then whitespace.
            if (
                before.isalnum()
                or before == "_"
                or end >= length
                or not text[end].isspace()
            ):
                out.append(text[i : idx + 1])
                i = idx + 1
                continue

            quote_pos = end
            while quote_pos < length and text[quote_pos].isspace():
                quote_pos += 1
            if quote_pos >= length or text[quote_pos] not in _OPEN_TO_CLOSE_QUOTE:
                out.append(text[i : idx + 1])
                i = idx + 1
                continue

            open_quote = text[quote_pos]
            content_start = quote_pos + 1
            close_pos = content_start
            while close_pos < length and text[close_pos] not in _CLOSE_QUOTES:
                close_pos += 1
            # [^"\u201d]+ needs at least one content char and a closing quote.
            if close_pos >= length or close_pos == content_start:
                out.append(text[i : idx + 1])
                i = idx + 1
                continue

            close_quote = text[close_pos]
            prefix = text[idx:quote_pos]  # "title" plus the following whitespace
            content = text[content_start:close_pos]
            segment = text[idx : close_pos + 1]  # default: the match, unchanged

            words = _alpha_words(content)
            if (
                _OPEN_TO_CLOSE_QUOTE[open_quote] == close_quote
                and not any(p in content for p in ".!?")
                and words
                and not words[0][0].isupper()
                and any(w[0].isupper() for w in words[1:])
            ):
                fixed = _capitalize_first_alpha(content)
                segment = f"{prefix}{open_quote}{fixed}{close_quote}"

            out.append(text[i:idx])
            out.append(segment)
            i = close_pos + 1

    def _try_ligature_expansion(
        self,
        word: str,
        mid_cap_indices: list[int],
    ) -> str | None:
        """Try expanding mid-word capitals as ligatures.

        Common OCR patterns:
        - H often represents "li" (equilibrium -> equiHbrium)
        - U often represents "li" or "ll"
        - L often represents "li"

        Args:
            word: Original word
            mid_cap_indices: Positions of mid-word capitals

        Returns:
            Corrected word if successful, None otherwise
        """
        # Ligature map: uppercase OCR artifact -> possible correct forms
        # Order matters: try most common corrections first
        # Single character replacements
        LIGATURE_MAP = {
            "H": ["li", "h"],  # H usually represents 'li' (equilibrium)
            "U": ["ll", "l", "li", "u"],  # U can be 'll' (controlling), 'l', 'li'
            "L": ["li", "l"],  # L usually represents 'li'
            "I": ["i", "l"],  # I/i or I/l confusion
            "B": ["b", "li"],  # B/b confusion
            "N": ["n"],  # N/n confusion
            "S": ["s"],  # S/s confusion
            "O": ["o"],  # O/o confusion
            "J": ["j"],  # For word joins
            "T": ["t", "f"],  # T/t confusion
        }

        # Multi-character patterns (check these first)
        MULTI_CHAR_MAP = {
            "tT": ["ff"],  # etTects -> effects
        }

        # Also add 'il' as a U replacement option for cases like equUibrium -> equilibrium
        # where 'il' was OCR'd as 'U'
        LIGATURE_MAP["U"] = ["il", "ll", "l", "li", "u"]

        # Try multi-character patterns first (tT -> ff, uU -> ili)
        for pattern, replacements in MULTI_CHAR_MAP.items():
            if pattern in word:
                for replacement in replacements:
                    candidate = word.replace(pattern, replacement)
                    normalized = (
                        candidate[0] + candidate[1:].lower() if candidate else candidate
                    )
                    if normalized.lower() in self.dict_set:
                        return normalized

        # Try word splitting for camelCase joins (technicalJournal -> technical journal)
        split_result = self._try_word_split(word, mid_cap_indices)
        if split_result:
            return split_result

        # Generate all possible combinations for single-char mid-caps
        candidates = self._generate_ligature_candidates(
            word, mid_cap_indices, LIGATURE_MAP
        )

        # Find first valid dictionary word
        for candidate in candidates:
            normalized = (
                candidate[0] + candidate[1:].lower() if candidate else candidate
            )
            if normalized.lower() in self.dict_set:
                return normalized

        return None

    def _generate_ligature_candidates(
        self,
        word: str,
        mid_cap_indices: list[int],
        ligature_map: dict[str, list[str]],
    ) -> list[str]:
        """Generate all ligature expansion candidates.

        Args:
            word: Original word
            mid_cap_indices: Positions of mid-word capitals
            ligature_map: Map of char -> possible expansions

        Returns:
            List of candidate words
        """
        if not mid_cap_indices:
            return [word]

        candidates: list[str] = [word]

        # Process each mid-cap position
        for idx in mid_cap_indices:
            char = word[idx] if idx < len(word) else ""
            if char not in ligature_map:
                continue

            new_candidates: list[str] = []
            for candidate in candidates:
                # Adjust index for length changes from previous substitutions
                for replacement in ligature_map[char]:
                    # Find where the char is in this candidate
                    # Simple approach: replace first occurrence of the uppercase char
                    if char in candidate:
                        pos = candidate.index(char)
                        new_word = candidate[:pos] + replacement + candidate[pos + 1 :]
                        new_candidates.append(new_word)

            candidates.extend(new_candidates)

        return candidates

    def _try_word_split(
        self,
        word: str,
        mid_cap_indices: list[int],
    ) -> str | None:
        """Try splitting a camelCase word join.

        e.g., "technicalJournal" -> "technical journal"

        Only splits when:
        - Both parts are at least 4 characters (avoid "app hed" from "appHed")
        - Both parts are valid dictionary words
        - This is more likely a word join than an OCR ligature error

        Args:
            word: Original word
            mid_cap_indices: Positions of mid-word capitals

        Returns:
            Split words if both parts are valid, None otherwise
        """
        if len(mid_cap_indices) != 1:
            return None

        split_pos = mid_cap_indices[0]

        # Require minimum 4 chars on each side to avoid false splits
        # e.g., "appHed" would be "app" (3) + "hed" (3) - too short
        if split_pos < 4 or len(word) - split_pos < 4:
            return None

        left = word[:split_pos].lower()
        right = word[split_pos:].lower()

        if left in self.dict_set and right in self.dict_set:
            return f"{left} {right}"

        return None


def normalize_capitalization(text: str, dict_set: set[str] | None = None) -> str:
    """Convenience function to normalize capitalization.

    Args:
        text: Input text
        dict_set: Optional dictionary

    Returns:
        Normalized text
    """
    normalizer = CapitalizationNormalizer(dict_set)
    return normalizer.normalize(text)
