# File Naming Convention Guide

## Standard for Chrono-* Repositories

This document defines the file naming conventions for all repositories in the chrono-* family. Apply these rules consistently across chronosat, chronoforth, chronocom, chronoboids, chronoengine, chronouo, and any future repositories.

---

## The Two-Tier Convention

### Tier 1: GitHub Special Files — UPPERCASE

GitHub recognizes and specially renders certain files. These use **SCREAMING_CASE** by Unix tradition (uppercase files sort first in directory listings, making them immediately visible).

| File | Purpose | GitHub Behavior |
|------|---------|-----------------|
| `README.md` | Project overview | Rendered on repo homepage |
| `LICENSE` | License text | Auto-detected, badge shown |
| `CONTRIBUTING.md` | Contribution guide | Linked in PR/Issue UI |
| `CODE_OF_CONDUCT.md` | Community standards | Recognized in Community tab |
| `SECURITY.md` | Security policy | Recognized in Security tab |
| `CHANGELOG.md` | Release history | Often parsed by release tools |
| `ARCHITECTURE.md` | System design | Follows pattern (not GitHub-special) |
| `PERFORMANCE.md` | Complexity analysis | Follows pattern (not GitHub-special) |

**Rule:** Root-level documentation that describes the *project itself* uses UPPERCASE.

### Tier 2: Secondary Documentation — lowercase-with-hyphens

All other documentation in `docs/` uses **kebab-case** (lowercase with hyphens):

| Convention | Example | Reason |
|------------|---------|--------|
| Lowercase | `pipeline-spec.md` | Avoids case-sensitivity issues across OS |
| Hyphens | `coleman-collection.md` | URL-friendly (spaces become `%20`, underscores less readable) |
| Descriptive | `data-flow.mermaid` | Self-documenting |
| Concise | `diagrams.md` not `all-diagrams-index.md` | Scannable |

**Rule:** Supporting documentation uses lowercase with hyphens.

---

## Directory Structure

```
repository/
├── README.md                    # UPPERCASE: GitHub special
├── LICENSE                      # UPPERCASE: GitHub special
├── ARCHITECTURE.md              # UPPERCASE: Follows pattern
├── PERFORMANCE.md               # UPPERCASE: Follows pattern
├── CONTRIBUTING.md              # UPPERCASE: GitHub special
├── CHANGELOG.md                 # UPPERCASE: GitHub special (optional)
├── repo-config.yaml             # lowercase: config file
├── pyproject.toml               # lowercase: config file
│
├── docs/                        # lowercase directory
│   ├── standardization.md       # lowercase: secondary doc
│   ├── diagrams.md              # lowercase: secondary doc
│   ├── api-reference.md         # lowercase: secondary doc
│   ├── user-guide.md            # lowercase: secondary doc
│   └── diagrams/                # lowercase directory
│       ├── component-diagram.mermaid
│       ├── data-flow.mermaid
│       └── dependency-graph.mermaid
│
├── src/                         # lowercase directory
│   └── module_name/             # Python: snake_case for packages
│       ├── __init__.py
│       └── core.py              # lowercase: source files
│
└── tests/                       # lowercase directory
    ├── test_core.py             # Python: test_ prefix convention
    └── fixtures/                # lowercase directory
        └── sample-data.json     # lowercase: test data
```

---

## Language-Specific Conventions

### Python Repositories (chronosat, chronoscribe)

| Type | Convention | Example |
|------|------------|---------|
| Package directories | `snake_case` | `hocr_clean/` |
| Module files | `snake_case.py` | `decision_table.py` |
| Test files | `test_snake_case.py` | `test_confidence.py` |
| Config files | `lowercase` | `pyproject.toml` |

### Rust Repositories (chronoengine)

| Type | Convention | Example |
|------|------------|---------|
| Crate directories | `snake_case` | `render_core/` |
| Source files | `snake_case.rs` | `shader_compiler.rs` |
| Config files | `lowercase` | `Cargo.toml` |

### Go Repositories (chronouo)

| Type | Convention | Example |
|------|------------|---------|
| Package directories | `lowercase` | `server/` |
| Source files | `snake_case.go` | `game_state.go` |
| Test files | `snake_case_test.go` | `game_state_test.go` |

### TypeScript Repositories (chronoboids)

| Type | Convention | Example |
|------|------------|---------|
| Source directories | `kebab-case` or `camelCase` | `src/` |
| Source files | `kebab-case.ts` or `camelCase.ts` | `boid-simulation.ts` |
| Component files | `PascalCase.tsx` | `BoidRenderer.tsx` |
| Config files | `lowercase` | `tsconfig.json` |

### Assembly Repositories (chronoforth)

| Type | Convention | Example |
|------|------------|---------|
| Source directories | `lowercase` | `src/` |
| Source files | `lowercase.asm` | `sat_solver.asm` |
| Include files | `lowercase.inc` | `macros.inc` |

### UnrealScript Repositories (chronocom)

| Type | Convention | Example |
|------|------------|---------|
| Class files | `PascalCase.uc` | `TacticalAIController.uc` |
| Config files | `PascalCase.ini` | `XComMod.ini` |

---

## Diagram Files

All diagram files use **kebab-case** regardless of language:

| Type | Convention | Example |
|------|------------|---------|
| Mermaid | `kebab-case.mermaid` | `data-flow.mermaid` |
| PlantUML | `kebab-case.puml` | `class-diagram.puml` |
| Draw.io | `kebab-case.drawio` | `system-overview.drawio` |
| SVG exports | `kebab-case.svg` | `architecture.svg` |

---

## Quick Reference: Renaming Checklist

When standardizing an existing repository:

### 1. Identify Files to Rename

```bash
# Find non-standard docs/ files
find docs/ -name "*.md" | grep -E "[A-Z]|_"

# Should return nothing if standardized
```

### 2. Rename with git mv

```bash
# Preserves git history
git mv docs/OLD_NAME.md docs/new-name.md
git mv docs/snake_case.md docs/kebab-case.md
```

### 3. Update References

```bash
# Find all references to old filename
grep -r "OLD_NAME.md" --include="*.md" .
grep -r "snake_case.md" --include="*.md" .

# Update each reference
```

### 4. Verify Links

```bash
# Check for broken links (requires markdown-link-check)
npx markdown-link-check docs/*.md
```

---

## Summary Table

| Location | Case Style | Example |
|----------|------------|---------|
| Root docs | UPPERCASE | `README.md`, `ARCHITECTURE.md` |
| `docs/` files | kebab-case | `user-guide.md`, `api-reference.md` |
| `docs/diagrams/` | kebab-case | `data-flow.mermaid` |
| Python packages | snake_case | `hocr_clean/` |
| Python modules | snake_case | `decision_table.py` |
| Config files | lowercase | `pyproject.toml`, `repo-config.yaml` |
| Test files | language-specific | `test_parse.py`, `parse_test.go` |

---

## Why This Convention?

1. **UPPERCASE for visibility** — Root documentation stands out in directory listings
2. **Lowercase for compatibility** — Avoids case-sensitivity issues (macOS vs Linux)
3. **Hyphens for URLs** — `docs/user-guide.md` becomes cleaner URLs than underscores
4. **Consistency across repos** — Same mental model for all chrono-* projects
5. **Tool compatibility** — Follows conventions expected by GitHub, npm, pip, etc.

---

*Standardized with [chronoboiler](https://github.com/the-chronomancer/chronoboiler) v1.0.0*

