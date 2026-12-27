# Contributing to CartoCanvas

Thanks for your interest in improving CartoCanvas!

## Environment

This project uses [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/Deode22/cartocanvas.git
cd cartocanvas
uv sync --extra dev
```

## Development loop

Before opening a pull request, make sure these are green:

```bash
uv run ruff check src/ tests/ examples/
uv run mypy src/cartocanvas
uv run pytest -q
uv run python -m build
uv run twine check dist/*
```

## Tests and examples

- **Hermetic unit tests** live in `tests/` and run with plain `pytest`. They must never require network access.
- **Visual/network scenarios** live in `examples/testing/` (basemaps, WMS, MVT downloads, full `CartoMap.generate()`) and run with `uv run python examples/testing/run_all.py` in the nightly `integration.yml` workflow. Do not add slow network tests to the default suite.
- **Runnable examples**, sample data and gallery generators are organized under `examples/` (see `examples/README.md`).

## Conventions

- The public API is **English** (`CartoMap`, `Geometry`, `Legend`, `RasterRamp`, `RasterPalette`, `LegendClass`, `LegendText`, `DataRow`, `Style`, `TitleStyle`, `Blocks`, `BaseLayer`). Do not rename public symbols back to Spanish.
- New code, comments and documentation are written in English. Fixed map labels remain localizable through `lang="EN"` / `lang="ES"`.
- `Geometry`, `Legend`, `LegendClass`, `RasterRamp`, `RasterPalette`, `LegendText`, `DataRow`, `Style` and `TitleStyle` are frozen dataclasses: return a new copy instead of mutating them in place.
- Raise the package's own exceptions (`CartoCanvasError`, `GeometryError`, `LayerError`, `RasterError`, `LayoutError`, `CRSError`, `NoValidDataError`) at the edges instead of leaking `rasterio`, `pyproj` or `requests` errors.

## Releasing

Releases are cut from `v*` tags by the maintainers. Bump `src/cartocanvas/_version.py`, add a `CHANGELOG.md` entry, and push the tag to trigger the PyPI publish workflow.
