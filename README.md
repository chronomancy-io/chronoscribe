# Chronoscribe

OCR text restoration pipeline for digitized historical texts.

[![standard-readme compliant](https://img.shields.io/badge/readme%20style-standard-brightgreen.svg)](https://github.com/RichardLitt/standard-readme)
![License](https://img.shields.io/badge/License-Apache_2.0-blue)
![WASP v1.0.0](https://img.shields.io/badge/WASP-v1.0.0-blue)
![CDE v1.0.0](https://img.shields.io/badge/CDE-v1.0.0-green)
![MSS v1.0.0](https://img.shields.io/badge/MSS-v1.0.0-orange)

Uses Coleman Dimensional Encoding for intelligent error correction. CER < 1%, WER < 2%, 2-5 seconds per 300-page book.

## Background

### CDE Implementation

#### Dimensions

- **Layout**: per-token `(x, y, width, height, page)` coordinates.
- **Text**: raw token string and normalized form.
- **Confidence**: OCR confidence score per token or segment.
- **Structure**: block/line/word hierarchy identifiers and reading order.

#### Query Workload

ChronoScribe is optimized for:

- Deterministic cleaning of hOCR into plain-text or structured formats.
- "Given coordinates, find the token/line/block at that position."
- "Filter or correct tokens below a confidence threshold."
- "Reconstruct reading order from spatial layout and hierarchy."

#### Minimal Sufficient Statistic

For deterministic OCR cleaning, the minimal sufficient statistic is:

- Layout,
- Text content,
- Confidence, and
- Structural hierarchy.

All downstream tasks (reflow, de-noising, format export) are deterministic transforms of these four dimensions, so this CDE is an MSS for the document cleaning workload.

## Install

```bash
pip install -e .
```

### Requirements

- Python 3.11+
- lxml, pyahocorasick

## Usage

```bash
python -m hocr_clean.cli input.hocr.html -o output.md
```

## Architecture

6-stage pipeline: Parse → Layout → Hyphenation → Typography → CDE Confidence → Domain

See [ARCHITECTURE.md](./ARCHITECTURE.md) for system design and [PERFORMANCE.md](./PERFORMANCE.md) for benchmarks.

## Development

```bash
pip install -e ".[dev]"
pytest tests/
ruff check hocr_clean/
mypy hocr_clean/
```

## Contributing

See [CONTRIBUTING.md](./CONTRIBUTING.md) for code review process.

## License

Apache-2.0 © 2026 Jacob Coleman — See [LICENSE](LICENSE) for details.
