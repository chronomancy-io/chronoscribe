"""CLI entrypoint for hOCR cleaning pipeline.

Usage:
    python -m hocr_clean.cli input.hocr.html -o output.md
    hocr-clean input.hocr.html -o output.md --dict data/dict.txt
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from hocr_clean.render import MarkdownRenderer
from hocr_clean.stages.confidence import CDEHighConfidenceFilter
from hocr_clean.stages.context import ContextCorrector
from hocr_clean.stages.domain import DomainPhraseFixer
from hocr_clean.stages.hyphenation import HyphenationFixer
from hocr_clean.stages.layout import HeaderFooterDetector, ParagraphGrouper
from hocr_clean.stages.parse import HocrTokenizer
from hocr_clean.stages.typography import TypographyNormalizer


def create_parser() -> argparse.ArgumentParser:
    """Create argument parser for CLI.

    Returns:
        Configured ArgumentParser
    """
    parser = argparse.ArgumentParser(
        prog="hocr-clean",
        description="Clean hOCR HTML to readable Markdown using Coleman Dimensional Encoding",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    # Basic usage
    hocr-clean input.hocr.html -o output.md

    # With custom dictionary
    hocr-clean input.hocr.html -o output.md --dict data/dict.txt

    # With domain-specific terms (for CDE confidence boosting)
    hocr-clean input.hocr.html -o output.md --domain-terms data/ashby_terms.txt

    # Verbose mode
    hocr-clean input.hocr.html -o output.md --verbose
""",
    )

    parser.add_argument(
        "hocr_file",
        type=Path,
        help="Input hOCR HTML file",
    )

    parser.add_argument(
        "--output",
        "-o",
        type=Path,
        default=Path("output.md"),
        help="Output Markdown file (default: output.md)",
    )

    parser.add_argument(
        "--dict",
        type=Path,
        default=None,
        help="Dictionary file for hyphenation and spell checking",
    )

    # Note: Domain corrections and terms are now built into the CDE modules:
    # - hocr_clean/cde/ocr_patterns.py (get_minimal_corrections)
    # - hocr_clean/cde/dimensions.py (DOMAIN_TERMS)
    # - hocr_clean/cde/context_disambiguator.py (AMBIGUOUS_PAIRS)
    # - hocr_clean/cde/capitalization.py (LIGATURE_MAP)

    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Enable verbose output",
    )

    parser.add_argument(
        "--stats",
        action="store_true",
        help="Print processing statistics",
    )

    return parser


def load_dictionary(path: Path | None) -> set[str]:
    """Load dictionary from file.

    Args:
        path: Path to dictionary file

    Returns:
        Set of lowercase words
    """
    if path is None:
        # Try default locations
        default_paths = [
            Path("data/dict.txt"),
            Path("/usr/share/dict/words"),
        ]
        for p in default_paths:
            if p.exists():
                path = p
                break

    if path is None or not path.exists():
        print("Warning: No dictionary found, hyphenation and CDE correction limited")
        return set()

    words: set[str] = set()
    with open(path, encoding="utf-8") as f:
        for line in f:
            word = line.strip().lower()
            if word and not word.startswith("#"):
                words.add(word)

    return words


def process_file(
    hocr_path: Path,
    dict_set: set[str],
    verbose: bool = False,
) -> tuple[str, dict[str, float]]:
    """Process an hOCR file through the full pipeline.

    Args:
        hocr_path: Path to input hOCR file
        dict_set: Dictionary word set
        verbose: Enable verbose output

    Returns:
        Tuple of (markdown_output, stats_dict)
    """
    stats: dict[str, float] = {}
    total_start = time.perf_counter()

    # Stage 1: Parse
    if verbose:
        print("Stage 1: Parsing hOCR...", end=" ", flush=True)
    start = time.perf_counter()

    with open(hocr_path, encoding="utf-8") as f:
        hocr_html = f.read()

    tokenizer = HocrTokenizer()
    tokens = tokenizer.parse(hocr_html)

    stats["parse_time"] = time.perf_counter() - start
    stats["token_count"] = len(tokens)
    if verbose:
        print(f"done ({len(tokens)} tokens, {stats['parse_time']:.2f}s)")

    # Stage 2: Layout
    if verbose:
        print("Stage 2: Layout analysis...", end=" ", flush=True)
    start = time.perf_counter()

    detector = HeaderFooterDetector(tokens)
    headers = detector.detect()
    tokens = [t for t in tokens if not detector.is_header_footer(t)]

    grouper = ParagraphGrouper(tokens)
    paragraphs = grouper.group()

    stats["layout_time"] = time.perf_counter() - start
    stats["paragraph_count"] = len(paragraphs)
    stats["header_count"] = len(headers)
    if verbose:
        print(
            f"done ({len(paragraphs)} paragraphs, {len(headers)} headers removed, "
            f"{stats['layout_time']:.2f}s)"
        )

    # Stage 3: Hyphenation
    if verbose:
        print("Stage 3: Hyphenation fix...", end=" ", flush=True)
    start = time.perf_counter()

    if dict_set:
        hyphen_fixer = HyphenationFixer(dict_set)
        paragraphs = hyphen_fixer.fix(paragraphs)

    stats["hyphenation_time"] = time.perf_counter() - start
    if verbose:
        print(f"done ({stats['hyphenation_time']:.2f}s)")

    # Stage 4: Typography
    if verbose:
        print("Stage 4: Typography normalization...", end=" ", flush=True)
    start = time.perf_counter()

    typo_normalizer = TypographyNormalizer()
    paragraphs = typo_normalizer.normalize(paragraphs)

    stats["typography_time"] = time.perf_counter() - start
    if verbose:
        print(f"done ({stats['typography_time']:.2f}s)")

    # Stage 5: Confidence (CDE)
    if verbose:
        print("Stage 5: CDE confidence filter...", end=" ", flush=True)
    start = time.perf_counter()

    if dict_set:
        # Domain terms are built into OCRDimensions.DOMAIN_TERMS
        cde_filter = CDEHighConfidenceFilter(dict_set)
        paragraphs = cde_filter.filter(paragraphs)
        stats["cde_table_size"] = cde_filter.decision_table.table_size

    stats["confidence_time"] = time.perf_counter() - start
    if verbose:
        print(f"done ({stats['confidence_time']:.2f}s)")

    # Stage 6: Domain (CDE pattern-based + phrase corrections)
    if verbose:
        print("Stage 6: Domain corrections...", end=" ", flush=True)
    start = time.perf_counter()

    # Always run domain fixer - it uses CDE pattern matching with dictionary
    # Corrections are built into get_minimal_corrections() in ocr_patterns.py
    domain_fixer = DomainPhraseFixer(dict_set=dict_set)
    paragraphs = domain_fixer.fix(paragraphs)
    stats["domain_patterns"] = domain_fixer.pattern_count

    stats["domain_time"] = time.perf_counter() - start
    if verbose:
        print(f"done ({stats['domain_time']:.2f}s)")

    # Stage 7: Context-aware inflection correction
    if verbose:
        print("Stage 7: Context correction...", end=" ", flush=True)
    start = time.perf_counter()

    context_corrector = ContextCorrector()
    paragraphs = context_corrector.correct(paragraphs)

    stats["context_time"] = time.perf_counter() - start
    if verbose:
        print(f"done ({stats['context_time']:.2f}s)")

    # Render (with CDE capitalization normalization if dict available)
    if verbose:
        print("Rendering Markdown...", end=" ", flush=True)
    start = time.perf_counter()

    renderer = MarkdownRenderer(dict_set=dict_set)
    markdown = renderer.render(paragraphs)

    stats["render_time"] = time.perf_counter() - start
    if verbose:
        print(f"done ({stats['render_time']:.2f}s)")

    stats["total_time"] = time.perf_counter() - total_start
    stats["output_chars"] = len(markdown)

    return markdown, stats


def print_stats(stats: dict[str, float]) -> None:
    """Print processing statistics.

    Args:
        stats: Statistics dictionary
    """
    print("\n--- Processing Statistics ---")
    print(f"Tokens parsed:      {stats.get('token_count', 0):,}")
    print(f"Paragraphs:         {stats.get('paragraph_count', 0):,}")
    print(f"Headers removed:    {stats.get('header_count', 0):,}")
    print(f"CDE table size:     {stats.get('cde_table_size', 0):,}")
    print(f"Domain patterns:    {stats.get('domain_patterns', 0):,}")
    print(f"Output characters:  {stats.get('output_chars', 0):,}")
    print()
    print("Stage timings:")
    print(f"  Parse:            {stats.get('parse_time', 0):.3f}s")
    print(f"  Layout:           {stats.get('layout_time', 0):.3f}s")
    print(f"  Hyphenation:      {stats.get('hyphenation_time', 0):.3f}s")
    print(f"  Typography:       {stats.get('typography_time', 0):.3f}s")
    print(f"  CDE Confidence:   {stats.get('confidence_time', 0):.3f}s")
    print(f"  Domain:           {stats.get('domain_time', 0):.3f}s")
    print(f"  Render:           {stats.get('render_time', 0):.3f}s")
    print("  ─────────────────────────")
    print(f"  Total:            {stats.get('total_time', 0):.3f}s")


def main() -> int:
    """Main CLI entrypoint.

    Returns:
        Exit code (0 for success, non-zero for error)
    """
    parser = create_parser()
    args = parser.parse_args()

    # Validate input file
    if not args.hocr_file.exists():
        print(f"Error: Input file not found: {args.hocr_file}", file=sys.stderr)
        return 1

    # Load resources
    dict_set = load_dictionary(args.dict)

    if args.verbose:
        print(f"Input:  {args.hocr_file}")
        print(f"Output: {args.output}")
        print(f"Dictionary: {len(dict_set):,} words")
        print()

    try:
        # Process file (all CDE corrections are built-in, no external files needed)
        markdown, stats = process_file(
            args.hocr_file,
            dict_set,
            args.verbose,
        )

        # Write output
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(markdown)

        print(f"✅ Wrote {args.output}")

        # Print stats if requested
        if args.stats:
            print_stats(stats)

        return 0

    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        if args.verbose:
            import traceback

            traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())

