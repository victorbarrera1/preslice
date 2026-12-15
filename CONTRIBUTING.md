# Contributing to preslice

Thanks for helping! preslice is small on purpose: no runtime dependencies, Python 3.11+, and math a print shop can read before trusting it with its prices.

## Setup

```bash
git clone https://github.com/victorbarrera1/preslice && cd preslice
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,mcp]"
pytest
ruff check . && ruff format --check .
```

Tests never call a slicer. `tests/shapes.py` builds meshes in memory and `tests/data/` holds the header comments of sliced files. `scripts/make_examples.py` rebuilds `examples/` and, with `--check`, compares the estimates with a real PrusaSlicer run. It needs `prusa-slicer` on your PATH.

## Branches (git flow)

- `main` holds released versions only, each one tagged (`v0.1.0`, ...).
- `develop` is where the next version comes together.
- Work on `feature/<short-name>` branches created from `develop`, and open your PR against `develop`.
- Releases go through `release/<version>` and are merged into `main` and back into `develop`.
- Urgent fixes for a release go through `hotfix/<version>` from `main`.

## Commits

Small commits, one topic each, in the form `type(scope): description`, for example `feat(laminados): read IdeaMaker G-code`. Types: `feat`, `fix`, `docs`, `test`, `refactor`, `chore`.

## Adding a slicer

1. Add the comment lines it writes to `parse_gcode_text` in `src/preslice/sliced.py`. Read grams when the slicer writes them, and convert length to grams only when it doesn't.
2. Add a file to `tests/data/` with the first and last lines of a real G-code from that slicer. Strip the moves: only the comments matter.
3. Add a test to `tests/test_sliced.py` and a row to the README table.

## Sharing calibration results

The most useful contribution may not be code. If you calibrate preslice on your own printer, open an issue with the printer, slicer, material and the accuracy line that `preslice learn` printed. It tells everyone how far the estimates can be trusted.

## What makes a good PR

- A test for every behavior change.
- No new runtime dependencies. Dev-only tools are fine.
- Update `CHANGELOG.md` under **Unreleased**.
