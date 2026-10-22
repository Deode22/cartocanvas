# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.1] - 2026-09-24

### Fixed
- Geometry loading: an empty geometry (no valid features) now raises
  `GeometryError` instead of producing a silent blank map.
- Raster loading: a missing/unreadable file now raises `RasterError` instead of a
  raw `rasterio` `RasterioIOError`.
- Grid step selection (`_paso`) no longer raises `StopIteration` for very large
  extents (1:200,000 / 1:500,000 scales); it falls back to the coarsest step.
- WMS requests now apply the axis order required by WMS 1.3.0 for geographic CRS
  (lat, lon) so the returned image is not flipped, and query parameters are
  passed to `requests` for correct URL encoding.
- RGBA reprojection uses premultiplied alpha and initializes the output to
  transparent, removing garbage/black edges.
- Layout validation (`_validar_layout`) is enforced on `Layout.cargar` and
  rejects zones that fall outside the page.
- Scale bar rendering guards against extreme scales and formats numbers per
  locale (thousands separator).
- `Dato` is frozen (use `replace`-style construction) and supervisor-situation
  title blocks render in Spanish/English correctly.

### Changed
- `RasterDatos` exposes `pix_m2` (real pixel area from the source resolution) and
  `area_km2` derived from it, instead of a hardcoded resolution constant.
- `_autofill_superficie` returns a new `datos` list instead of mutating it.
- MVT rendering extracted into `mvt.py` (pure, network-free evaluation of
  Mapbox-GL expressions: `interpolate`, `step`, `match`, `coalesce`, `concat`,
  `to-string`, `format`, `get`, `has`, filters, `hsl`/`hsla` colors, `literal`).
- Package metadata: dynamic version via `src/cartocanvas/_version.py`, MIT
  `license-files`, `project.urls`, ruff/mypy configuration, `py.typed`.

### Added
- Hermetic test suite (`tests/`) covering styles, CRS, layers, geometry, grid,
  layout, i18n, and MVT expression evaluation.
- `integration.yml`, `ci.yml` (Python 3.10–3.13), `publish.yml` (trusted
  publishing) and `dependabot.yml` GitHub Actions workflows.
- AGENTS.md, CONTRIBUTING.md, SECURITY.md.

[0.1.1]: https://github.com/tu-usuario/cartocanvas/releases/tag/v0.1.1
