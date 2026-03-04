"""CDE Context Disambiguator - Resolve ambiguous OCR when both options are valid words.

This module handles the case where OCR produces a valid word, but context suggests
a different valid word was intended (e.g., "lo" vs "to").

CDE Dimensions:
1. Character Confusion: Which characters are visually similar? (l/t, rn/m, etc.)
2. Both Valid: Are both the OCR output and alternative valid words?
3. Context: What do surrounding words suggest?

Decision: Use word lists and simple string matching for context rules.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class AmbiguousPair:
    """A pair of words that are both valid but OCR-confusable."""

    ocr_form: str  # What OCR might produce
    intended_form: str  # What was likely intended
    confusion_type: str  # Description of the confusion

    # Context words that suggest the intended form (simple string matching)
    left_words: frozenset[str]  # Words that commonly precede the intended form
    right_words: frozenset[str]  # Words that commonly follow the intended form
    always_replace: bool = False  # If True, always replace regardless of context


# Words that commonly precede "to" (for "lo" -> "to" disambiguation)
TO_LEFT_CONTEXT: frozenset[str] = frozenset(
    [
        "proportion",
        "addition",
        "according",
        "due",
        "similar",
        "equal",
        "related",
        "prior",
        "next",
        "close",
        "refer",
        "lead",
        "listen",
        "speak",
        "want",
        "need",
        "have",
        "go",
        "going",
        "come",
        "try",
        "trying",
        "seem",
        "appear",
        "likely",
        "able",
        "unable",
        "willing",
        "ready",
        "used",
        "order",
        "as",
        "in",
        "up",
        "down",
        "back",
        "forward",
        "out",
        "over",
        "about",
        "enough",
        "subject",
    ]
)

# Words that commonly follow "to"
TO_RIGHT_CONTEXT: frozenset[str] = frozenset(
    [
        "the",
        "a",
        "an",
        "its",
        "his",
        "her",
        "their",
        "our",
        "my",
        "this",
        "that",
        "these",
        "those",
        "be",
        "do",
        "make",
        "have",
        "get",
        "give",
        "take",
        "put",
        "see",
        "find",
        "know",
        "think",
        "it",
        "them",
        "him",
        "her",
        "us",
        "me",
        "you",
        "what",
        "which",
        "whom",
        "where",
        "when",
        "how",
        "why",
    ]
)

# Words that commonly precede "by" (for "dy" -> "by" disambiguation)
BY_LEFT_CONTEXT: frozenset[str] = frozenset(
    [
        "presented",
        "written",
        "authored",
        "edited",
        "published",
        "made",
        "created",
        "designed",
        "built",
        "owned",
        "signed",
        "approved",
    ]
)

# Known ambiguous pairs with context disambiguation rules
# These are cases where character confusion produces two valid words
AMBIGUOUS_PAIRS: list[AmbiguousPair] = [
    AmbiguousPair(
        ocr_form="lo",
        intended_form="to",
        confusion_type="l/t confusion",
        left_words=TO_LEFT_CONTEXT,
        right_words=TO_RIGHT_CONTEXT,
    ),
    AmbiguousPair(
        ocr_form="dy",
        intended_form="by",
        confusion_type="D/B confusion",
        left_words=BY_LEFT_CONTEXT,
        right_words=frozenset(),
    ),
    # These are almost always OCR errors - "lhe" is not a real word
    AmbiguousPair(
        ocr_form="lhe",
        intended_form="the",
        confusion_type="l/t confusion",
        left_words=frozenset(),
        right_words=frozenset(),
        always_replace=True,
    ),
    AmbiguousPair(
        ocr_form="lhat",
        intended_form="that",
        confusion_type="l/t confusion",
        left_words=frozenset(),
        right_words=frozenset(),
        always_replace=True,
    ),
    AmbiguousPair(
        ocr_form="lhis",
        intended_form="this",
        confusion_type="l/t confusion",
        left_words=frozenset(),
        right_words=frozenset(),
        always_replace=True,
    ),
    AmbiguousPair(
        ocr_form="lhen",
        intended_form="then",
        confusion_type="l/t confusion",
        left_words=frozenset(),
        right_words=frozenset(),
        always_replace=True,
    ),
    AmbiguousPair(
        ocr_form="lhere",
        intended_form="there",
        confusion_type="l/t confusion",
        left_words=frozenset(),
        right_words=frozenset(),
        always_replace=True,
    ),
    AmbiguousPair(
        ocr_form="lhey",
        intended_form="they",
        confusion_type="l/t confusion",
        left_words=frozenset(),
        right_words=frozenset(),
        always_replace=True,
    ),
    AmbiguousPair(
        ocr_form="lhese",
        intended_form="these",
        confusion_type="l/t confusion",
        left_words=frozenset(),
        right_words=frozenset(),
        always_replace=True,
    ),
    AmbiguousPair(
        ocr_form="lhose",
        intended_form="those",
        confusion_type="l/t confusion",
        left_words=frozenset(),
        right_words=frozenset(),
        always_replace=True,
    ),
    AmbiguousPair(
        ocr_form="lhrough",
        intended_form="through",
        confusion_type="l/t confusion",
        left_words=frozenset(),
        right_words=frozenset(),
        always_replace=True,
    ),
    AmbiguousPair(
        ocr_form="lhus",
        intended_form="thus",
        confusion_type="l/t confusion",
        left_words=frozenset(),
        right_words=frozenset(),
        always_replace=True,
    ),
]


class ContextDisambiguator:
    """Disambiguate OCR output when both forms are valid words.

    Uses simple word-list context matching instead of regex.
    """

    # Common proper nouns (names) that should stay capitalized
    PROPER_NOUNS: frozenset[str] = frozenset(
        [
            # Common first names
            "John",
            "James",
            "William",
            "Robert",
            "Richard",
            "Charles",
            "Thomas",
            "George",
            "Edward",
            "Henry",
            "Joseph",
            "David",
            "Michael",
            "Peter",
            "Paul",
            "Mary",
            "Elizabeth",
            "Anne",
            "Margaret",
            "Sarah",
            "Jane",
            # Common surnames that appear in publisher names or author names
            "Wiley",
            "Sons",
            "Ross",
            "Ashby",
            "Shannon",
            "Weaver",
            "Turing",
            "Von",
            "Neumann",
            "Bateson",
            "Maturana",
            "Varela",
            # Place names
            "London",
            "York",
            "New",
            "Boston",
            "Cambridge",
            "Oxford",
            "Massachusetts",
            "England",
            "America",
            # Institutions
            "Marine",
            "Biological",
            "Laboratory",
            "Library",
            "University",
            "Institute",
            "College",
            "Press",
            "Publishers",
        ]
    )

    def __init__(self) -> None:
        """Initialize disambiguator with known ambiguous pairs."""
        self.pairs = AMBIGUOUS_PAIRS

    def _is_proper_noun(self, word: str) -> bool:
        """Check if a word is a known proper noun.

        Args:
            word: Word to check (should be capitalized)

        Returns:
            True if it's a known proper noun
        """
        return word in self.PROPER_NOUNS

    def disambiguate(self, text: str) -> str:
        """Apply context-based disambiguation to text.

        Args:
            text: Input text

        Returns:
            Text with ambiguous words resolved
        """
        result = text

        for pair in self.pairs:
            # Find all occurrences of the OCR form using word boundary detection
            result = self._replace_with_context(result, pair)

        return result

    def _replace_with_context(self, text: str, pair: AmbiguousPair) -> str:
        """Replace OCR form with intended form based on context.

        Preserves all whitespace structure including newlines.
        """
        # Split preserving whitespace as separate tokens
        tokens = self._split_preserving_whitespace(text)
        result_tokens: list[str] = []

        # Get just the words for context lookup
        words_only = [t for t in tokens if t and not t[0].isspace()]

        word_idx = 0
        for token in tokens:
            if not token or token[0].isspace():
                # Whitespace token - preserve as-is
                result_tokens.append(token)
            else:
                # Word token
                prefix, core, suffix = self._split_punctuation(token)
                core_lower = core.lower()

                if core_lower == pair.ocr_form:
                    should_replace = pair.always_replace

                    if not should_replace:
                        # Get context words
                        left_word = (
                            words_only[word_idx - 1].lower() if word_idx > 0 else ""
                        )
                        left_word = self._strip_all_punct(left_word)
                        right_word = (
                            words_only[word_idx + 1].lower()
                            if word_idx + 1 < len(words_only)
                            else ""
                        )
                        right_word = self._strip_all_punct(right_word)

                        if (
                            left_word in pair.left_words
                            or right_word in pair.right_words
                        ):
                            should_replace = True

                    if should_replace:
                        replacement = self._preserve_case(core, pair.intended_form)
                        result_tokens.append(prefix + replacement + suffix)
                    else:
                        result_tokens.append(token)
                else:
                    result_tokens.append(token)

                word_idx += 1

        return "".join(result_tokens)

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

    @staticmethod
    def _split_punctuation(word: str) -> tuple[str, str, str]:
        """Split word into (prefix_punct, core, suffix_punct)."""
        prefix = ""
        suffix = ""
        core = word

        while core and not core[0].isalnum():
            prefix += core[0]
            core = core[1:]

        while core and not core[-1].isalnum():
            suffix = core[-1] + suffix
            core = core[:-1]

        return prefix, core, suffix

    @staticmethod
    def _strip_all_punct(word: str) -> str:
        """Remove all punctuation from word."""
        return "".join(c for c in word if c.isalnum())

    def _preserve_case(self, original: str, replacement: str) -> str:
        """Preserve case pattern from original.

        Args:
            original: Original word
            replacement: Replacement word

        Returns:
            Replacement with original's case pattern
        """
        if original.isupper():
            return replacement.upper()
        if original.istitle():
            return replacement.capitalize()
        return replacement.lower()

    def fix_missing_sentence_boundaries(self, text: str) -> str:
        """Fix missing periods before capitalized words.

        OCR often drops periods, especially at line breaks. This detects
        patterns like "word Only" where a sentence boundary was missed.

        CDE Dimension: The capitalized word following a lowercase word
        with no punctuation is a strong signal of a missed period.

        Args:
            text: Input text

        Returns:
            Text with sentence boundaries restored
        """
        # Words that commonly start sentences
        SENTENCE_STARTERS: frozenset[str] = frozenset(
            [
                "only",
                "after",
                "before",
                "when",
                "if",
                "the",
                "a",
                "an",
                "this",
                "that",
                "these",
                "those",
                "it",
                "he",
                "she",
                "they",
                "we",
                "but",
                "and",
                "or",
                "so",
                "yet",
                "for",
                "nor",
                "however",
                "therefore",
                "thus",
                "hence",
                "moreover",
                "furthermore",
                "nevertheless",
                "meanwhile",
                "finally",
                "first",
                "second",
                "third",
                "next",
                "then",
                "now",
                "here",
                "there",
                "where",
                "what",
                "why",
                "how",
                "in",
                "on",
                "at",
                "by",
                "with",
                "from",
                "to",
            ]
        )

        # Words that commonly precede prepositions/adverbs without needing a period
        # (e.g., "Presented By", "Written By", "Made In")
        PREPOSITION_CONTEXT: frozenset[str] = frozenset(
            [
                "presented",
                "written",
                "made",
                "published",
                "edited",
                "owned",
                "authored",
                "compiled",
                "translated",
                "illustrated",
                "designed",
                "manufactured",
                "printed",
                "sold",
                "distributed",
                "produced",
                "created",
                "founded",
                "established",
                "directed",
                "sponsored",
            ]
        )

        result = []
        i = 0

        while i < len(text):
            result.append(text[i])

            # Look for pattern: lowercase letter followed by whitespace followed by capital
            if text[i].islower() and i + 1 < len(text):
                # Check for whitespace after
                j = i + 1
                while j < len(text) and text[j].isspace():
                    j += 1

                # If we have whitespace followed by capital letter
                if j > i + 1 and j < len(text) and text[j].isupper():
                    # Extract the capitalized word
                    word_end = j
                    while word_end < len(text) and text[word_end].isalpha():
                        word_end += 1

                    cap_word = text[j:word_end]

                    # Check if it's a sentence starter and has lowercase letters after first
                    is_sentence_starter = (
                        len(cap_word) > 1
                        and cap_word[1:].islower()
                        and cap_word.lower() in SENTENCE_STARTERS
                    )
                    if is_sentence_starter:
                        # Get the preceding word
                        word_start = i
                        while word_start > 0 and text[word_start - 1].isalpha():
                            word_start -= 1
                        prev_word = text[word_start : i + 1].lower()

                        # Don't insert period if this is a "Presented By" style phrase
                        if prev_word not in PREPOSITION_CONTEXT:
                            # Insert period after the lowercase letter
                            result.append(".")

            i += 1

        return "".join(result)

    def fix_broken_paragraphs(self, text: str) -> str:
        """Merge paragraphs that were incorrectly split by OCR/layout.

        CDE Dimensions:
        1. Ending word: Does paragraph end with a determiner/preposition?
        2. Starting word: Does next paragraph start with lowercase or continuation word?

        Decision: If (ends_with_determiner AND next_starts_continuation) -> MERGE

        Args:
            text: Input text with paragraph breaks (double newlines)

        Returns:
            Text with broken paragraphs merged
        """
        # Words that can't end a sentence (determiners, prepositions, conjunctions,
        # and adjectives/participles that require a following noun)
        CANT_END_SENTENCE = {
            # Determiners
            "the",
            "a",
            "an",
            "this",
            "these",
            "that",
            "those",
            "such",
            "each",
            "every",
            "either",
            "neither",
            "both",
            "all",
            "any",
            "some",
            "no",
            "another",
            "other",
            # Possessives
            "its",
            "his",
            "her",
            "their",
            "our",
            "my",
            "your",
            # Prepositions
            "of",
            "in",
            "on",
            "at",
            "to",
            "for",
            "with",
            "by",
            "from",
            "as",
            "into",
            "through",
            "during",
            "before",
            "after",
            "above",
            "below",
            "between",
            "under",
            "over",
            "about",
            "against",
            "among",
            "around",
            "behind",
            "beside",
            "beyond",
            "within",
            "without",
            "upon",
            "toward",
            "towards",
            "throughout",
            # Conjunctions
            "and",
            "or",
            "but",
            "nor",
            "so",
            "yet",
            "if",
            "when",
            "where",
            "while",
            "although",
            "because",
            "since",
            "unless",
            "until",
            "whether",
            "whereas",
            # Relative pronouns (when introducing clauses)
            "which",
            "who",
            "whom",
            "whose",
            # Adverbs that modify following words
            "not",
            "only",
            "just",
            "even",
            "also",
            "still",
            "already",
            "always",
            "never",
            "often",
            "sometimes",
            "usually",
            "perhaps",
            "probably",
            "certainly",
            "definitely",
            "merely",
            "simply",
            "rather",
            "quite",
            "very",
            "too",
            "much",
            "more",
            "most",
            "less",
            "least",
            "few",
            "little",
            "many",
            "several",
            "various",
            # Adjectives/participles that require a following noun
            "determining",
            "controlling",
            "following",
            "corresponding",
            "remaining",
            "existing",
            "underlying",
            "resulting",
            "preceding",
            "accompanying",
            "increasing",
            "decreasing",
            "varying",
            "changing",
            "living",
            "moving",
            "growing",
            "developing",
            "emerging",
            # Note: Words like "essential", "fundamental", "important" CAN end sentences
            # so they are NOT included here. Only include words that MUST have a following noun.
        }

        # Split into paragraphs
        paragraphs = text.split("\n\n")
        if len(paragraphs) <= 1:
            return text

        result = []
        i = 0

        while i < len(paragraphs):
            para = paragraphs[i]

            # Check if this paragraph should merge with next
            if i + 1 < len(paragraphs):
                # Get last word of current paragraph
                words = para.split()
                if words:
                    last_word = words[-1].lower().rstrip(".,;:!?")

                    # Get first word of next paragraph
                    next_para = paragraphs[i + 1]
                    next_words = next_para.split()

                    if next_words:
                        # CDE Decision: Merge if ends with determiner
                        # Key insight: If a paragraph ends with "the", "a", "of", etc.,
                        # it CANNOT be a complete sentence, so we must merge regardless
                        # of whether the next word is capitalized (OCR often capitalizes
                        # words at page/column boundaries)
                        should_merge = last_word in CANT_END_SENTENCE

                        if should_merge:
                            # Merge: combine with single space
                            # Only lowercase the first word if it's NOT a proper noun
                            next_stripped = next_para.lstrip()
                            if next_stripped:
                                first_word_end = 0
                                for j, c in enumerate(next_stripped):
                                    if not c.isalpha():
                                        first_word_end = j
                                        break
                                else:
                                    first_word_end = len(next_stripped)
                                first_word = next_stripped[:first_word_end]
                                # Check if it's a proper noun (common name) - keep capitalized
                                # Otherwise lowercase it (OCR capitalization error)
                                if (
                                    first_word
                                    and first_word[0].isupper()
                                    and not self._is_proper_noun(first_word)
                                ):
                                    next_stripped = (
                                        first_word[0].lower() + next_stripped[1:]
                                    )
                            merged = para.rstrip() + " " + next_stripped

                            # Chain merge: Replace next paragraph with merged result
                            # and continue checking (handles multi-paragraph breaks)
                            paragraphs[i + 1] = merged
                            i += 1
                            continue

            result.append(para)
            i += 1

        return "\n\n".join(result)


def disambiguate_context(text: str) -> str:
    """Convenience function for context disambiguation.

    Args:
        text: Input text

    Returns:
        Disambiguated text
    """
    disambiguator = ContextDisambiguator()
    return disambiguator.disambiguate(text)
