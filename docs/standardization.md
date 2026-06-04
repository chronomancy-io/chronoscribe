# Repository Standardization

This repository follows the Minimal Sufficient Statistic Framework for repository standardization.

## Framework Dimensions

1. **STRUCTURE:** README, ARCHITECTURE, PERFORMANCE, CONTRIBUTING
2. **SEMANTICS:** Language-specific commands (repo-config.yaml)
3. **VALIDATION:** SOLID principles, complexity proofs, benchmarks
4. **AUTOMATION:** GitHub Actions CI/CD pipeline
5. **COHERENCE:** Shared .editorconfig, .gitignore, .gitattributes

## Standards Applied

- ✓ Universal documentation templates
- ✓ Semantic parameter configuration
- ✓ SOLID principles checklist (in CONTRIBUTING.md; not auto-enforced)
- ✗ Performance regression testing — **not implemented** (no benchmark suite or CI gate)
- ✓ Consistent formatting and version control

## Key Files

| File | Purpose |
|------|---------|
| [README.md](../README.md) | Project overview and quick start |
| [ARCHITECTURE.md](../ARCHITECTURE.md) | System design and component breakdown |
| [PERFORMANCE.md](../PERFORMANCE.md) | Complexity analysis and benchmarks |
| [CONTRIBUTING.md](../CONTRIBUTING.md) | Code review and contribution guidelines |
| [repo-config.yaml](../repo-config.yaml) | Semantic configuration |

## Validation

All checks are automated via GitHub Actions:

```bash
# Run locally
pytest tests/ -v --cov=hocr_clean    # Tests with coverage
mypy hocr_clean/ --strict             # Type checking
ruff check hocr_clean/ tests/         # Linting
```

## Standardization Source

| Property | Value |
|----------|-------|
| Framework | [chronoboiler](https://github.com/the-chronomancer/chronoboiler) |
| Version | v1.0.0 |
| Applied | December 2025 |

## Compliance Checklist

### Structure ✓

- [x] README.md with Overview, Quick Start, Architecture/Performance links
- [x] ARCHITECTURE.md with component diagram, SOLID principles, dependency graph
- [x] PERFORMANCE.md with complexity classification, benchmarks, memory profile
- [x] CONTRIBUTING.md with SOLID checklist, testing requirements

### Semantics ✓

- [x] repo-config.yaml with language, commands, CDE metadata
- [x] Build command: `pip install -e .`
- [x] Test command: `pytest tests/ -v`
- [ ] Benchmark command — **no benchmark suite exists** (`tests/benchmarks/` not present);
  reproduce timings with the snippets in [PERFORMANCE.md](../PERFORMANCE.md) instead

### Validation

- [ ] `.github/SOLID_CHECKLIST.md` — **does not exist** (the SOLID checklist lives inline in
  [CONTRIBUTING.md](../CONTRIBUTING.md))
- [ ] `.github/pull_request_template.md` — **does not exist**
- [x] Complexity classification in PERFORMANCE.md (layout header detection: O(n²) found and fixed to O(n))
- [ ] Performance regression thresholds — **not defined / not enforced** in CI

### Automation

- [x] .github/workflows/ci.yml with lint (ruff), type (mypy), test (pytest+coverage),
  `pip-audit`, and Bandit jobs — **no benchmark job**
- [ ] Branch protection — not configured in this repo
- [ ] Coverage enforcement — coverage is reported, **not gated** at any threshold

### Coherence ✓

- [x] .editorconfig for consistent formatting
- [x] .gitignore for Python artifacts
- [x] .gitattributes for line ending normalization

## Questions?

See the [chronoboiler](https://github.com/the-chronomancer/chronoboiler) repository for the full framework documentation.

---

*Standardized with [chronoboiler](https://github.com/the-chronomancer/chronoboiler) v1.0.0*

