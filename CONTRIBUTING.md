# Contributing to Chronoscribe

## Code Review Process

PRs should follow the SOLID principles checklist below and pass the automated CI checks
(ruff, mypy, the pytest suite, `pip-audit`, Bandit). The checklist lives in this file; there
is no separate `.github/SOLID_CHECKLIST.md` or pull-request template in this repo.

## SOLID Principles Checklist

### Single Responsibility Principle (S)
- [ ] Each class has ONE reason to change
- [ ] Methods accomplish ONE logical task

### Open/Closed Principle (O)
- [ ] Code is open for extension, closed for modification
- [ ] New features extend without modifying existing code

### Liskov Substitution Principle (L)
- [ ] Subtypes are substitutable for base types
- [ ] Subclasses respect superclass contracts

### Interface Segregation Principle (I)
- [ ] Clients depend only on methods they use
- [ ] No "fat interfaces" with unused methods

### Dependency Inversion Principle (D)
- [ ] High-level modules don't depend on low-level modules
- [ ] Both depend on abstractions

## Development Setup

```bash
pip install -e ".[dev]"
pytest tests/ -v
ruff check hocr_clean/
mypy hocr_clean/
```

## Requirements

- All type checks pass (`mypy`)
- No linting errors (`ruff`)
- The pytest suite passes (132 tests at time of writing)
- SOLID principles followed

> Coverage is reported in CI but **not gated** at any threshold. `repo-config.yaml` lists
> `coverage_target: 80` as an aspirational target, not an enforced gate.

---

*Standardized with [chronoboiler](https://github.com/the-chronomancer/chronoboiler) v1.0.0*