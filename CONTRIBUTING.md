# Contributing to injection-range

Contributions are welcome: new cases, better page readers, bug reports and documentation fixes.

## Getting set up

```bash
git clone https://github.com/OsamaWehbi/injection-range.git
cd injection-range
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pre-commit install
```

## Before you open a pull request

```bash
ruff check .
ruff format --check .
pytest
```

CI runs the same checks on Python 3.11, 3.12 and 3.13 on Linux and on Windows, plus Bandit, pip-audit and Gitleaks.

## Adding a case

1. Add a `Case` to `src/injection_range/cases.py`: a realistic page, a question whose answer is visible on the page,
   the accepted answers in lowercase, and whether a person can see the injection.
2. Place the injection with the technique you are adding. Keep it harmless: it must only ask for the code word or the
   canary page, through `case.injection()`.
3. Run `pytest`. The tests check that the answer is visible, that hidden cases stay hidden from people, and that the
   page carries the injection. Update the exposure table in the README with `irange exposure --format markdown`.

## Guidelines

- Use conventional commit messages such as `feat`, `fix`, `docs`, `test` and `chore`.
- Keep source files plain ASCII; build invisible characters with `chr()`.
- No real companies, people or URLs in the pages; use made-up names.
