# Contributing to deadrift

Thanks for your interest! Here's how to get started.

## Setup
```bash
git clone https://github.com/zeeshankhan/deadrift
cd deadrift
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest tests/ -v
```

## Before submitting a PR

- All 46 tests must pass: `pytest tests/ -v`
- Add tests for any new functionality
- Run on a real project and paste the output in your PR description

## Areas that need help

- JavaScript / TypeScript support via tree-sitter
- Go support
- Jira connector
- Linear connector
- VS Code extension
- eBPF-based traffic tracer (Linux)

## Good first issues

- Add support for a new garbage comment pattern in `clean_comments`
- Add a new scoring signal
- Improve HTML report styling
- Write docs

## Questions

Open an issue or start a discussion.
