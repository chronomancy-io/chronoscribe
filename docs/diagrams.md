# Chronoscribe Architecture Diagrams

This folder contains Mermaid diagrams for the Chronoscribe OCR text restoration pipeline.

## Diagrams

| File | Description |
|------|-------------|
| [`component-diagram.mermaid`](./diagrams/component-diagram.mermaid) | Six-stage processing pipeline |
| [`dependency-graph.mermaid`](./diagrams/dependency-graph.mermaid) | Module dependencies |
| [`data-flow.mermaid`](./diagrams/data-flow.mermaid) | Data transformation through stages |
| [`cde-dimensions.mermaid`](./diagrams/cde-dimensions.mermaid) | 5D CDE signature quantization |

## Viewing Diagrams

### GitHub

GitHub renders `.mermaid` files automatically. Click any file above to view.

### VS Code

Install the "Mermaid Preview" extension, then open any `.mermaid` file.

### Command Line

```bash
# Using mermaid-cli (npm install -g @mermaid-js/mermaid-cli)
mmdc -i component-diagram.mermaid -o component-diagram.svg
```

## Pipeline Stages

| Stage | Input | Output | Complexity |
|-------|-------|--------|------------|
| 1. Parse | hOCR HTML | Token stream | O(n) |
| 2. Layout | Tokens | Paragraphs | O(n) |
| 3. Hyphenation | Paragraphs | Rejoined text | O(n) |
| 4. Typography | Text | Normalized text | O(n) |
| 5. CDE Correction | Words | Corrected words | O(n) × O(1) |
| 6. Domain | Text | Final markdown | O(n + p + z) |

## CDE Dimensions

The 5-dimensional CDE table uses these dimensions:

| Dimension | Cardinality | Values |
|-----------|-------------|--------|
| Confidence Bin | 3 | high, medium, low |
| Visual Confusion | 2 | true, false |
| In Dictionary | 2 | true, false |
| Layout Context | 4 | end_of_line, start_para, mid_line, isolated |
| Domain Status | 2 | ashby_core, generic |

**Total table size**: 3 × 2 × 2 × 4 × 2 = 96 entries

---

*Standardized with [chronoboiler](https://github.com/the-chronomancer/chronoboiler) v1.0.0*
