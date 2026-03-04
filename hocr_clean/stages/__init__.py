"""Processing stages for hOCR cleaning pipeline.

Each stage implements a consistent interface:
- Accepts input data (tokens or paragraphs)
- Applies transformations
- Returns processed data
"""

from typing import Any, Protocol

from hocr_clean.stages.confidence import CDEHighConfidenceFilter
from hocr_clean.stages.context import ContextCorrector
from hocr_clean.stages.domain import DomainPhraseFixer
from hocr_clean.stages.hyphenation import HyphenationFixer
from hocr_clean.stages.layout import HeaderFooterDetector, Paragraph, ParagraphGrouper
from hocr_clean.stages.parse import BBox, HocrTokenizer, Token, TokenKind
from hocr_clean.stages.typography import TypographyNormalizer


class ProcessingStage(Protocol):
    """Interface that all processing stages must implement."""

    def process(self, data: Any) -> Any:
        """Process data and return result.

        Args:
            data: Input data (tokens, paragraphs, etc.)

        Returns:
            Processed output
        """


__all__ = [
    "HocrTokenizer",
    "BBox",
    "Token",
    "TokenKind",
    "HeaderFooterDetector",
    "ParagraphGrouper",
    "Paragraph",
    "HyphenationFixer",
    "TypographyNormalizer",
    "CDEHighConfidenceFilter",
    "DomainPhraseFixer",
    "ContextCorrector",
]
