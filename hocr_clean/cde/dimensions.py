"""Dimensional encoding of OCR patterns.

Defines domain terms and dimensional axes used for CDE corrections
in the confidence filtering stage.
"""

from __future__ import annotations

from typing import Literal

# Type aliases for dimension values
ConfidenceBin = Literal["high", "medium", "low"]
LayoutContext = Literal["end_of_line", "start_para", "mid_line", "isolated"]
DomainStatus = Literal["domain_core", "generic"]


class OCRDimensions:
    """Define all 5 dimensions for CDE correction.

    This class encapsulates the dimensional encoding scheme that transforms
    continuous OCR correction decisions into discrete O(1) table lookups.
    """

    # Confidence bin thresholds
    CONF_BINS: dict[str, tuple[int, int]] = {
        "high": (85, 100),
        "medium": (70, 84),
        "low": (0, 69),
    }

    # Visual confusion matrix: characters that OCR commonly confuses
    VISUAL_CONFUSIONS: dict[str, list[str]] = {
        # Numeric/Letter confusions
        "1": ["l", "I", "|"],
        "0": ["O", "o", "Q"],
        "5": ["S", "s"],
        "8": ["B"],
        "2": ["Z", "z"],
        "6": ["G", "b"],
        "9": ["g", "q"],
        # Letter confusions
        "l": ["1", "I", "|", "i"],
        "I": ["l", "1", "|"],
        "O": ["0", "Q", "D"],
        "o": ["0", "e", "c"],
        "m": ["rn", "nn", "ni"],
        "rn": ["m"],
        "nn": ["m"],
        "w": ["vv", "uu"],
        "vv": ["w"],
        "c": ["e", "o"],
        "e": ["c", "o"],
        "a": ["d", "o"],
        "d": ["a", "cl"],
        "g": ["q", "9"],
        "q": ["g", "9"],
        "h": ["b", "n"],
        "n": ["h", "ri"],
        "u": ["v", "n"],
        "v": ["u", "y"],
        "y": ["v"],
        "f": ["t"],
        "t": ["f"],
        "s": ["5"],
        "S": ["5", "8"],
        "B": ["8", "13"],
        "D": ["O", "0"],
        "G": ["6", "C"],
        "Z": ["2"],
        # Punctuation confusions
        ".": [",", "'"],
        ",": [".", "'"],
        ":": [";"],
        ";": [":"],
        "'": ["`", ",", "."],
        '"': ["''", "``"],
    }

    # Layout context categories
    LAYOUT_CONTEXT: list[str] = [
        "end_of_line",
        "start_para",
        "mid_line",
        "isolated",
    ]

    # Coleman Collection domain terminology - gets boosted confidence
    # Covers: Dimensional, Logical, Cybernetic, Biological, Visual foundations
    DOMAIN_TERMS: frozenset[str] = frozenset(
        [
            # Cybernetic (Ashby)
            "homeostat",
            "homeostasis",
            "homeostatic",
            "ultrastability",
            "ultrastable",
            "variety",
            "requisite",
            "regulator",
            "regulation",
            "feedback",
            "servo",
            "servomechanism",
            "cybernetics",
            "cybernetic",
            "equilibrium",
            "perturbation",
            "attenuator",
            "amplifier",
            "transducer",
            "effector",
            "receptor",
            "disturbance",
            # Logical (Boole, Carroll)
            "syllogism",
            "syllogisms",
            "syllogistic",
            "proposition",
            "propositions",
            "predicate",
            "predication",
            "copula",
            "disjunction",
            "conjunction",
            "negation",
            "implication",
            "boolean",
            "algebra",
            "algebraic",
            # Dimensional (Abbott, Hinton)
            "tesseract",
            "hypercube",
            "flatland",
            "lineland",
            "spaceland",
            "polytope",
            "hyperplane",
            "dimension",
            "dimensional",
            "dimensionality",
            # Biological (Thompson, Cook)
            "morphology",
            "morphological",
            "gnomonic",
            "phyllotaxis",
            "fibonacci",
            "logarithmic",
            "spiral",
            "helix",
            "helical",
            "symmetry",
            "bilateral",
            # Visual (Jones, Rood)
            "chromatic",
            "polychromatic",
            "ornament",
            "arabesque",
            "tessellation",
            # Systems/General
            "transformation",
            "trajectory",
            "deterministic",
            "stochastic",
            "stability",
            "constraint",
            "entropy",
            "isomorphism",
            "isomorphic",
        ]
    )

    @classmethod
    def quantize_confidence(cls, conf: float) -> ConfidenceBin:
        """Quantize continuous confidence to discrete bin.

        Args:
            conf: Confidence score (0-100)

        Returns:
            Confidence bin: 'high', 'medium', or 'low'
        """
        if conf >= 85:
            return "high"
        elif conf >= 70:
            return "medium"
        else:
            return "low"

    @classmethod
    def has_visual_confusion(cls, text: str) -> bool:
        """Check if any character in text has known visual confusions.

        Args:
            text: Token text to check

        Returns:
            True if any character has known lookalikes
        """
        return any(char in cls.VISUAL_CONFUSIONS for char in text)

    @classmethod
    def get_confusable_chars(cls, char: str) -> list[str]:
        """Get list of characters that could be confused with given char.

        Args:
            char: Character to look up

        Returns:
            List of potentially confused characters
        """
        return cls.VISUAL_CONFUSIONS.get(char, [])

    @classmethod
    def is_domain_term(cls, word: str) -> bool:
        """Check if word is a domain-specific term.

        Args:
            word: Word to check (case-insensitive)

        Returns:
            True if word is in Coleman Collection terminology
        """
        return word.lower() in cls.DOMAIN_TERMS

    @classmethod
    def get_domain_status(cls, word: str) -> DomainStatus:
        """Get domain status for a word.

        Args:
            word: Word to classify

        Returns:
            'domain_core' or 'generic'
        """
        if cls.is_domain_term(word):
            return "domain_core"
        return "generic"
