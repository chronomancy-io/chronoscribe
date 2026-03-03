"""Coleman Dimensional Encoding module for OCR correction."""

from hocr_clean.cde.capitalization import CapitalizationNormalizer
from hocr_clean.cde.decision_table import CDEDecisionTable
from hocr_clean.cde.dimensions import OCRDimensions
from hocr_clean.cde.ocr_patterns import OCRPatternCorrector

__all__ = [
    "CDEDecisionTable",
    "OCRDimensions",
    "OCRPatternCorrector",
    "CapitalizationNormalizer",
]

