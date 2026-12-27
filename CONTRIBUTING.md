# Contributing to CartoCanvas

Thanks for your interest in improving CartoCanvas!

## Environment

This project uses [uv](https://docs.astral.sh/uv/).

```bash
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

- **Hermetic unit tests** live in `tests/` and run with plain `pytest`.
  They must never require network access.
- **Visual/network scenarios** live in `examples/testing/` (basemaps, WMS, MVT
  downloads, full `CartoMap.generar()`) and run with
  `uv run python examples/testing/run_all.py` in the nightly `integration.yml`
  workflow. Do not add slow/network tests to the default suite.
- **Runnable examples**, sample data and the gallery generators are organized
  under `examples/` (see `examples/README.md`).

## Conventions

- Public API names stay in **Spanish** (`CartoMap`, `Geometria`, `Leyenda`,
  `RasterRampa`, `RasterPaleta`, `Clase`, `TextoLeyenda`, `Dato`, `Estilo`,
  `CapaBase`). Do not rename them.
- All new code, comments, and documentation are written in **English** (except
  existing Spanish user-facing strings).
- `Estilo`, `Geometria`, `Clase`, `RasterRampa`, `RasterPaleta`, `TextoLeyenda`,
  `Leyenda`, and `Dato` are **frozen dataclasses**: return a new copy instead of
  mutating them in place.
- Raise the package's own exceptions (`CartoCanvasError`, `GeometryError`,
  `LayerError`, `RasterError`, `LayoutError`, `CRSError`, `SinDatosValidosError`)
  at the edges instead of leaking `rasterio`/`pyproj`/`requests` errors.

## Releasing

Releases are cut from `v*` tags by the maintainers. Do not push tags yourself.
Bump the version in `src/cartocanvas/_version.py` and add a CHANGELOG entry.
