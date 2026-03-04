# Contributing to Chronoscribe

## Code Review Process

All PRs must satisfy the SOLID principles checklist and pass automated checks.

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

- 80%+ test coverage
- All type checks pass
- No linting errors
- SOLID principles satisfied

---

*Standardized with [chronoboiler](https://github.com/the-chronomancer/chronoboiler) v1.0.0*