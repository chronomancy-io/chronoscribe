"""CDE OCR Correction - Character Confusion Matrix Approach.

This module implements OCR correction using a character-level confusion matrix,
which is more principled and has lower cognitive load than regex patterns.

The key insight: OCR errors are systematic character substitutions. We model
these as a weighted graph where edges represent likely confusions, then use
this to generate and score correction candidates.

This is the CDE philosophy applied to OCR:
- Dimension 1: Character confusion probabilities (the matrix)
- Dimension 2: Dictionary membership (validation)
- Dimension 3: Word frequency (disambiguation)
- Decision: Accept correction if it passes all dimensions
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    pass


# Character confusion matrix: maps OCR output -> likely intended characters
# This is the core "knowledge" of the system, derived from visual similarity
# Format: {observed_char: [(intended_char, weight), ...]}
# Higher weight = more likely confusion
CHAR_CONFUSIONS: dict[str, list[tuple[str, float]]] = {
    # Uppercase in mid-word (strong OCR error signal)
    "H": [("li", 0.9), ("h", 0.5)],  # H often represents "li"
    "U": [("li", 0.9), ("ll", 0.7), ("u", 0.3)],  # U often represents "li" or "ll"
    "L": [("li", 0.8), ("l", 0.6)],  # L often represents "li"
    "I": [("i", 0.9), ("l", 0.5)],   # I/i confusion
    "N": [("n", 0.9)],               # N/n confusion
    "B": [("b", 0.8), ("li", 0.3)],  # B/b confusion
    "S": [("s", 0.9)],               # S/s confusion
    "O": [("o", 0.9)],               # O/o confusion

    # Common character confusions
    "0": [("o", 0.9), ("O", 0.7)],   # Zero/O confusion
    "1": [("l", 0.9), ("i", 0.7)],   # One/l/i confusion
    "l": [("1", 0.5), ("i", 0.4)],   # l/1/i confusion
    "rn": [("m", 0.95)],             # rn often misread as m
    "m": [("rn", 0.3)],              # m sometimes is rn
    "cl": [("d", 0.7)],              # cl/d confusion
    "d": [("cl", 0.3)],              # d/cl confusion

    # Ligature confusions
    "fl": [("fi", 0.6), ("ffi", 0.4)],
    "lB": [("ffi", 0.9)],            # lB represents ffi (sufficient)
    "flB": [("ffi", 0.95)],          # flB represents ffi

    # Degraded scan confusions
    "t": [("l", 0.3)],
    "ii": [("u", 0.5)],
    "dd": [("oo", 0.7)],  # 'dd' can represent 'oo' (Wddds->Woods)
    "D": [("B", 0.6)],    # 'D' can represent 'B' (Dy->By)
    "Vfi": [("Wi", 0.9)], # 'Vfi' represents 'Wi' (Vfiley->Wiley)
    "sy": [("s", 0.5)],   # trailing 'sy' can be 's' (Sonsy->Sons)

    # h/li confusion (very common in old scans)
    "li": [("h", 0.8)],  # 'li' often represents 'h'
    "h": [("li", 0.7), ("lt", 0.6)],  # 'h' can represent 'li' or 'lt' (dechning->declining, fahering->faltering)
    "tli": [("th", 0.95)],  # 'tli' almost always should be 'th'
    "hh": [("ith", 0.9)],  # 'hh' often represents 'ith' (whh->with)

    # t/i confusion in words
    "i": [("t", 0.4)],  # 'i' sometimes represents 't' (whai->what)
}


@dataclass
class CorrectionCandidate:
    """A potential correction with its score."""
    text: str
    score: float  # Higher = more confident


class OCRPatternCorrector:
    """OCR correction using character confusion matrix + dictionary validation.

    This is a cleaner, more maintainable approach than regex patterns:
    1. Generate candidates by applying character confusions
    2. Filter to dictionary words
    3. Score by word frequency
    4. Return best candidate if confident
    """

    def __init__(self, dict_set: set[str], max_edits: int = 2) -> None:
        """Initialize corrector.

        Args:
            dict_set: Set of valid dictionary words (lowercase)
            max_edits: Maximum number of character substitutions to try
        """
        self.dict_set = dict_set
        self.max_edits = max_edits
        self.confusions = CHAR_CONFUSIONS

    def correct_word(self, word: str) -> str | None:
        """Attempt to correct a word.

        Args:
            word: Word to correct

        Returns:
            Corrected word if confident, None otherwise
        """
        # Strip leading/trailing punctuation to get the core word
        prefix = ""
        suffix = ""
        core = word

        # Strip leading punctuation
        while core and not core[0].isalnum():
            prefix += core[0]
            core = core[1:]

        # Strip trailing punctuation
        while core and not core[-1].isalnum():
            suffix = core[-1] + suffix
            core = core[:-1]

        if not core:
            return None

        # Skip purely numeric tokens - they're numbers, not OCR errors
        if core.isdigit():
            return None

        # Check for mid-word capitals - strong OCR error signal
        has_midword_caps = len(core) > 1 and any(c.isupper() for c in core[1:])

        # If no error signals and already valid, skip
        if not has_midword_caps and core.lower() in self.dict_set:
            return None

        # Generate candidates from the core word
        candidates = self._generate_candidates(core)

        # Filter to dictionary words
        valid = [c for c in candidates if c.text.lower() in self.dict_set]

        if not valid:
            return None

        # Helper to reattach punctuation
        def with_punctuation(corrected: str) -> str:
            return prefix + self._preserve_case(core, corrected) + suffix

        # If one clear winner, use it
        if len(valid) == 1:
            return with_punctuation(valid[0].text)

        # Multiple candidates - use word frequency to pick best
        best = self._pick_best(valid)
        if best:
            return with_punctuation(best.text)

        return None

    def _generate_candidates(self, word: str) -> list[CorrectionCandidate]:
        """Generate correction candidates by applying character confusions.

        Args:
            word: Original word

        Returns:
            List of candidates with scores
        """
        candidates: dict[str, float] = {}

        # Try each position in the word
        for i in range(len(word)):
            # Check single characters (try both exact and lowercase)
            char = word[i]
            for lookup_char in (char, char.lower()):
                if lookup_char in self.confusions:
                    for replacement, weight in self.confusions[lookup_char]:
                        new_word = word[:i] + replacement + word[i + 1:]
                        candidates[new_word.lower()] = max(
                            candidates.get(new_word.lower(), 0), weight
                        )

            # Check two-character sequences (try both exact and lowercase)
            if i + 1 < len(word):
                seq = word[i:i + 2]
                for lookup_seq in (seq, seq.lower()):
                    if lookup_seq in self.confusions:
                        for replacement, weight in self.confusions[lookup_seq]:
                            new_word = word[:i] + replacement + word[i + 2:]
                            candidates[new_word.lower()] = max(
                                candidates.get(new_word.lower(), 0), weight
                            )

            # Check three-character sequences (try both exact and lowercase)
            if i + 2 < len(word):
                seq = word[i:i + 3]
                for lookup_seq in (seq, seq.lower()):
                    if lookup_seq in self.confusions:
                        for replacement, weight in self.confusions[lookup_seq]:
                            new_word = word[:i] + replacement + word[i + 3:]
                            candidates[new_word.lower()] = max(
                                candidates.get(new_word.lower(), 0), weight
                            )

        # Also add simple case normalization
        if any(c.isupper() for c in word[1:]):
            normalized = word.lower()
            candidates[normalized] = max(candidates.get(normalized, 0), 0.5)

        return [
            CorrectionCandidate(text=text, score=score)
            for text, score in candidates.items()
        ]

    def _pick_best(self, candidates: list[CorrectionCandidate]) -> CorrectionCandidate | None:
        """Pick best candidate using word frequency.

        Args:
            candidates: Valid dictionary candidates

        Returns:
            Best candidate or None if ambiguous
        """
        try:
            from wordfreq import word_frequency

            # Score by frequency * confusion weight
            scored = [
                (c, word_frequency(c.text.lower(), "en") * c.score)
                for c in candidates
            ]
            scored.sort(key=lambda x: x[1], reverse=True)

            # Only return if clearly better
            if len(scored) >= 2:
                if scored[0][1] > scored[1][1] * 2:  # 2x better
                    return scored[0][0]
            elif scored:
                return scored[0][0]

            return None

        except ImportError:
            # Fall back to highest confusion score
            return max(candidates, key=lambda c: c.score)

    def _preserve_case(self, original: str, corrected: str) -> str:
        """Preserve case pattern from original.

        Args:
            original: Original word
            corrected: Corrected word (lowercase)

        Returns:
            Corrected word with original's case pattern
        """
        if original.isupper():
            return corrected.upper()
        if original.istitle():
            return corrected.capitalize()
        if len(original) > 0 and original[0].isupper():
            return corrected[0].upper() + corrected[1:] if corrected else corrected
        return corrected


def get_minimal_corrections() -> dict[str, str]:
    """Return only truly exceptional corrections.

    These are multi-word phrases and proper nouns that can't be handled
    by character-level confusion correction.

    Returns:
        Dict of {bad: good} corrections
    """
    return {
        # Multi-word phrases (spaces provide natural boundaries)
        "requisite varlety": "requisite variety",
        "feed back": "feedback",
        "feed-back": "feedback",
        "ultra stability": "ultrastability",
        "ultra stable": "ultrastable",
        "ultra-stability": "ultrastability",
        "ultra-stable": "ultrastable",
        "servo mechanism": "servomechanism",
        "servo-mechanism": "servomechanism",
        "homeo stat": "homeostat",
        "homeost at": "homeostat",

        # Proper nouns and publisher names
        "Gtoucester": "Gloucester",
        "Vfiley": "Wiley",
        "John Vfiley and Sonsy": "John Wiley and Sons",
        "Wiley and Sonsy": "Wiley and Sons",
        "Sonsy Inc": "Sons Inc",

        # Complex multi-character errors
        "conununication": "communication",
    }
