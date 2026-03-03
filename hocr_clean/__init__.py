"""OCR text restoration pipeline using Coleman Dimensional Encoding.

This package provides a 7-stage pipeline for cleaning hOCR output from
Internet Archive scans into publication-quality markdown.

Stages:
    1. parse: hOCR HTML -> Token stream
    2. layout: Header/footer detection, paragraph grouping
    3. hyphenation: Rejoin hyphenated words
    4. typography: Normalize ligatures, quotes, dashes
    5. confidence: CDE decision table for intelligent correction
    6. domain: Aho-Corasick phrase matching for domain terms
    7. context: N-gram context-aware inflection correction
"""

from hocr_clean.stages.layout import Paragraph
from hocr_clean.stages.parse import BBox, Token, TokenKind

__version__ = "0.1.0"
__all__ = ["BBox", "Token", "TokenKind", "Paragraph", "__version__"]

