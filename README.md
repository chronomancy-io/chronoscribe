# Chronoscribe

OCR text restoration pipeline using Coleman Dimensional Encoding for intelligent error correction on digitized historical texts.

**Key Metrics:** CER < 1%, WER < 2%, Processing: 2–5 seconds per 300-page book

## Quick Start

```bash
pip install -e .
python -m hocr_clean.cli input.hocr.html -o output.md
```

## CDE Implementation

### Dimensions

- Layout: per-token `(x, y, width, height, page)` coordinates.
- Text: raw token string and normalized form.
- Confidence: OCR confidence score per token or segment.
- Structure: block/line/word hierarchy identifiers and reading order.

### Query Workload

ChronoScribe is optimized for:

- Deterministic cleaning of hOCR into plain-text or structured formats.
- “Given coordinates, find the token/line/block at that position.”
- “Filter or correct tokens below a confidence threshold.”
- “Reconstruct reading order from spatial layout and hierarchy.”

### Minimal Sufficient Statistic

For deterministic OCR cleaning, the minimal sufficient statistic is:

- Layout,
- Text content,
- Confidence, and
- Structural hierarchy.

All downstream tasks (reflow, de-noising, format export) are deterministic transforms of these four dimensions, so this CDE is an MSS for the document cleaning workload.

## Architecture

6-stage pipeline: Parse → Layout → Hyphenation → Typography → CDE Confidence → Domain

See [ARCHITECTURE.md](./ARCHITECTURE.md) for system design and [PERFORMANCE.md](./PERFORMANCE.md) for benchmarks.

## Requirements

- Python 3.11+
- lxml, pyahocorasick

## Development

```bash
pip install -e ".[dev]"
pytest tests/
ruff check hocr_clean/
mypy hocr_clean/
```

See [CONTRIBUTING.md](./CONTRIBUTING.md) for code review process.

## License

MIT

---

*Standardized with [chronoboiler](https://github.com/the-chronomancer/chronoboiler) v1.0.0*