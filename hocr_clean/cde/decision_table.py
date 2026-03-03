"""Decision table for CDE-based OCR pattern matching.

Uses dimensional encoding to create O(1) lookup tables for pattern corrections.
Maps OCR error patterns to high-confidence replacements.
"""

from __future__ import annotations

from typing import Literal

from hocr_clean.cde.dimensions import (
    ConfidenceBin,
    DomainStatus,
    LayoutContext,
    OCRDimensions,
)

# Type for CDE signature tuple
CDESignature = tuple[ConfidenceBin, bool, bool, LayoutContext, DomainStatus]

# Type for correction actions
Action = Literal["keep", "attempt_fix", "keep_with_boost", "flag"]


class CDEDecisionTable:
    """Pre-computed decision rules for OCR correction.

    This implements Coleman Dimensional Encoding by building a lookup table
    that maps 5-dimensional signatures to correction actions.
    """

    def __init__(
        self,
        dict_set: set[str],
        domain_terms: set[str] | None = None,
    ) -> None:
        """Initialize decision table.

        Args:
            dict_set: Set of valid dictionary words (lowercase)
            domain_terms: Optional set of domain-specific terms to override defaults
        """
        self.dict = dict_set
        self.domain_terms = domain_terms or set(OCRDimensions.DOMAIN_TERMS)
        self.table: dict[CDESignature, Action] = self._build_table()

    def _build_table(self) -> dict[CDESignature, Action]:
        """Create lookup table for all dimension combinations.

        Returns:
            Dictionary mapping signatures to actions
        """
        table: dict[CDESignature, Action] = {}

        conf_bins: list[ConfidenceBin] = ["high", "medium", "low"]
        confusion_values: list[bool] = [True, False]
        dict_values: list[bool] = [True, False]
        contexts: list[LayoutContext] = [
            "end_of_line",
            "start_para",
            "mid_line",
            "isolated",
        ]
        domains: list[DomainStatus] = ["domain_core", "generic"]

        for conf_bin in conf_bins:
            for confusion in confusion_values:
                for in_dict in dict_values:
                    for context in contexts:
                        for domain in domains:
                            key: CDESignature = (
                                conf_bin,
                                confusion,
                                in_dict,
                                context,
                                domain,
                            )
                            action = self._decide(
                                conf_bin, confusion, in_dict, context, domain
                            )
                            table[key] = action

        return table

    def _decide(
        self,
        conf_bin: ConfidenceBin,
        confusion: bool,
        in_dict: bool,
        context: LayoutContext,
        domain: DomainStatus,
    ) -> Action:
        """Determine action based on dimension values.

        This implements the core decision logic for CDE.

        Args:
            conf_bin: Confidence bin (high/medium/low)
            confusion: Whether token has visual confusions
            in_dict: Whether token is in dictionary
            context: Layout context
            domain: Domain status

        Returns:
            Action to take
        """
        # Rule 1: High confidence - always trust OCR
        if conf_bin == "high":
            return "keep"

        # Rule 2: Domain terms get special treatment
        if domain == "domain_core":
            # Ashby terms: boost confidence even at medium/low
            if in_dict or conf_bin == "medium":
                return "keep_with_boost"
            # Low confidence + not in dict + Ashby: still try to keep
            return "keep_with_boost"

        # Rule 3: Medium confidence + in dictionary - likely valid
        if conf_bin == "medium" and in_dict:
            return "keep"

        # Rule 4: Medium confidence + not in dict + no confusion - keep
        if conf_bin == "medium" and not in_dict and not confusion:
            return "keep"

        # Rule 5: Medium confidence + not in dict + confusion - try to fix
        if conf_bin == "medium" and not in_dict and confusion:
            return "attempt_fix"

        # Rule 6: Low confidence + in dictionary - keep (trust dict)
        if conf_bin == "low" and in_dict:
            return "keep"

        # Rule 7: Low confidence + not in dict + visual confusion - fix
        if conf_bin == "low" and not in_dict and confusion:
            return "attempt_fix"

        # Rule 8: Low confidence + not in dict + no confusion
        # Could be a proper noun or technical term - keep but could flag
        if conf_bin == "low" and not in_dict and not confusion:
            # End of line is more error-prone
            if context == "end_of_line":
                return "attempt_fix"
            return "keep"

        # Default: keep as-is
        return "keep"

    def lookup(self, signature: CDESignature) -> Action:
        """O(1) lookup of action for a signature.

        Args:
            signature: 5-tuple of dimension values

        Returns:
            Action to take
        """
        return self.table.get(signature, "keep")

    def get_signature(
        self,
        conf: float,
        text: str,
        in_dict: bool,
        context: LayoutContext,
    ) -> CDESignature:
        """Build signature from raw values.

        Args:
            conf: Confidence score (0-100)
            text: Token text
            in_dict: Whether token is in dictionary
            context: Layout context

        Returns:
            CDESignature tuple
        """
        conf_bin = OCRDimensions.quantize_confidence(conf)
        confusion = OCRDimensions.has_visual_confusion(text)
        domain = OCRDimensions.get_domain_status(text)

        return (conf_bin, confusion, in_dict, context, domain)

    @property
    def table_size(self) -> int:
        """Return number of entries in decision table."""
        return len(self.table)

