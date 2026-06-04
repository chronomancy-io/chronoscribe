# Chronoscribe Architecture Diagrams

This folder contains Mermaid diagrams for the Chronoscribe OCR text restoration pipeline.

## Diagrams

| File | Description |
|------|-------------|
| [`component-diagram.mermaid`](./diagrams/component-diagram.mermaid) | Seven-stage processing pipeline |
| [`dependency-graph.mermaid`](./diagrams/dependency-graph.mermaid) | Module dependencies |
| [`data-flow.mermaid`](./diagrams/data-flow.mermaid) | Data transformation through stages |
| [`cde-dimensions.mermaid`](./diagrams/cde-dimensions.mermaid) | 5-axis CDE signature quantization |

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
| 2. Layout | Tokens | Paragraphs | **O(n²) as called** (header filter; see PERFORMANCE.md) |
| 3. Hyphenation | Paragraphs | Rejoined text | O(n) |
| 4. Typography | Text | Normalized text | O(n) |
| 5. CDE Correction | Words | Corrected words | O(n) × O(1) lookup |
| 6. Domain | Words / text | Corrected text | O(n) tokens + O(n × p) regex phrase loop (p ≈ 17) |
| 7. Context | Words | Inflection-corrected text | O(n) |

> The domain stage uses a compiled-regex `.sub()` loop, **not** Aho-Corasick, so phrase
> matching is O(n × p) rather than O(n + p + z). The declared `pyahocorasick` dependency is
> unused. See [../ARCHITECTURE.md](../ARCHITECTURE.md).

## CDE Dimensions

The CDE correction table uses these 5 quantized axes:

| Dimension | Cardinality | Values |
|-----------|-------------|--------|
| Confidence Bin | 3 | high, medium, low |
| Visual Confusion | 2 | true, false |
| In Dictionary | 2 | true, false |
| Layout Context | 4 | end_of_line, start_para, mid_line, isolated |
| Domain Status | 2 | domain_core, generic |

**Total table size**: 3 × 2 × 2 × 4 × 2 = 96 entries (verified via
`CDEDecisionTable.table_size`)

---

*Standardized with [chronoboiler](https://github.com/the-chronomancer/chronoboiler) v1.0.0*
