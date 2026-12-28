# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.3.1] - 2026-12-28

### Changed
- Hosted documentation site published at
  `https://cartocanvas.nemoralis.dev`. README badges and links,
  `examples/README.md`, package metadata (`Homepage` / `Documentation`) and
  the MkDocs configuration now point to the site.

## [0.3.0] - 2026-12-27

### Changed
- Default main basemap switched from PNOA Máxima Actualidad (IGN WMS,
  Spain-only) to Esri World Imagery global XYZ satellite tiles. PNOA WMS
  remains supported as an explicit `main_layers` option for Spanish
  orthophoto coverage; outside Spain the IGN WMS returns a `ServiceException`
  which is surfaced as `LayerError`.
- **English public API migration**: all public classes, style fields, legend
  dataclasses, `CartoMap` configuration fields, methods, helpers and internal
  function names are now English (`DataRow`, `Legend`, `LegendClass`,
  `RasterRamp`, `RasterPalette`, `Geometry`, `LegendText`, `Blocks`, `Style`,
  `TitleStyle`, `BaseLayer`, `CartoMap.generate()`, `export_map`,
  `format_text`, `format_integer`, `translate`, etc.). Fixed map labels remain
  localizable with `lang="EN"` / `lang="ES"`. Documentation, wiki, tests and
  examples were migrated with the canonical English API.

### Added
- MkDocs Material documentation site under `docs/` with a custom light theme
  (`#18191A`, `#F7F7F7`, `#BF935E`, `#D9C0A3`, `#D9CDBF`), bundled IBM Plex
  fonts, branded logo/favicon, showcase gallery and custom home page. Includes
  `docs/Dockerfile`, `docs/nginx.conf` and `docs/docker-compose.yml` for static
  deployment on `http://localhost:9123` and a `docs` optional dependency extra.
- ISO 5457 / ISO 7200 layout family: `iso_normalized` (`iso-norm` alias) and
  portrait `vertical_iso_normalized` only (no ISO poster variants). Fixed
  20 mm left and 10 mm other borders, a clean 0.7 mm frame with no reference
  grid or centring marks, monochrome chrome (north arrow, scale bar, panel
  headers and highlights in black/grey, data in colour) and a flat bottom-right
  ISO 7200 title block with measured wrapping and readable label/value type.
  Mandatory fields: legal owner, identification number, revision, ISO issue
  date, sheet count, title, supplementary title, creator, approval person,
  document type, projection, scale and sheet size/orientation.
  `CartoMap.iso_norm=True` upgrades `normalized` to `iso_normalized`; new
  `aprobador` and `tipo_documento` metadata fields feed the title block.

### Fixed
- Legend columns now reserve the full width of the widest label/range instead
  of truncating with ellipses, and narrow ISO/panel layouts collapse to fewer
  columns with compressed row pitch when needed.
- Poster/normalized panels fit all metadata rows, notes and source lines by
  prioritising natural heights for prose/sources and using compact metadata
  row pitch; no `. +N` or ellipsis truncation on the published slope suite.

## [0.2.0] - 2026-12-25

### Added
- Three purpose-built portrait templates with the cartouche always at the
  bottom: `vertical_normalized` (technical), `vertical_poster` (editorial,
  title card on top) and `vertical_commercial` (commercial banner, locator
  and logo contact row). Vertical sheets are no longer squashed landscape
  layouts; landscape families asked for vertical dispatch to these families.
- Unified editorial poster-style title card for every template by default:
  translucent tinted fill (corporate colour at 10 % opacity), coloured
  corporate-navy title, muted subtitle/metadata, terracotta accent bar and the
  `PLANO CARTOGRÁFICO` eyebrow on portrait heroes. Configurable through the
  frozen `EstiloTitulo` dataclass (or `Estilo.estilo_titulo`): background
  colour and opacity, title/subtitle/metadata/accent colours and an optional
  drop shadow (colour, opacity and offset).
- Real-data Spain validation gallery
  (`examples/gallery/generate_spain_gallery.py`) using real Vega de Granada
  municipal geometries over PNOA Máxima Actualidad and Esri Community Map
  vector locator tiles, output in `output/review/espana/`.
- Deterministic responsive layout engine with three landscape family
  templates (`normalized`, `poster`, `default`) for A4/A3, plus the three
  portrait families above. Default orientation is landscape for landscape
  families and portrait for portrait families.
- Frozen `Bloques` toggles (Spanish names and English aliases) for title,
  subtitle, organisation, legend, locator, scale, north arrow, metadata,
  sources, notes and logo, with automatic space redistribution.
- Dynamic legend sizing (`legend.py`, `templates.py`) with 1–4 columns,
  range-aware minimum column width, pitch compression and `… +N` truncation.
- Poster sidebar with a 3/4 map + 1/4 panel split, configurable left/right
  panel, single elevated card and sparse-content card wrapping.
- Optional ISO 5457 binding margin (`margen_encuadernacion`), notes, logo
  block, source strip, drawing code, version and author metadata.
- Hermetic full render matrix (3 templates × A4/A3 × landscape/portrait ×
  3 stress scenarios × PDF/PNG) and gallery generator
  (`examples/gallery/generate_gallery.py` → `output/review/`).
- `docs/design_standards.md` reviewing ISO 216, ISO 5457, ISO 7200,
  ISO 19115, IGN/OGC and editorial design rules.
- Cached real-font text metrics (`metrics.py`) and text wrapping helpers.

### Changed
- Export writes a high-resolution PNG at the configured DPI (300 by default)
  with an optional `salida_png` path, and embeds TrueType text in the PDF
  (`pdf.fonttype=42`) with document metadata.
- Visual identity refreshed: poster-style title cards everywhere, soft map
  shadow plates, card headers with accent tabs, clean two-tone north arrow,
  zebra metadata tables and legend column dividers. The technical portrait
  template balances notes and locator so the map stays dominant.
- `normalized` landscape now caps its cartouche band so the main map occupies
  two thirds of the sheet height (A4 and A3) with the standard information
  blocks; removing blocks lets the map grow beyond that share. Its cartouche
  uses four measured columns (metadata, legend/notes, locator, north/scale).
- The representative fraction `1:N` is drawn with the graphic scale bar
  (including a stacked compact mode for narrow columns) instead of being
  repeated in the metadata table.
- Scale bar labels adapt to the panel width and are measured with real font
  metrics, preventing overlaps such as `300400 m`.
- `README.md` rewritten with template, block, title-style, size and export
  examples.
- Added the Spanish task-oriented usage guide `docs/guia_uso.md` (quick start
  without network, templates, blocks, dynamic legend, styles, exports, error
  reference and gallery verification) and linked it from the README.
- Reorganized `examples/` into `basic/`, `gallery/`, `testing/` and `data/`,
  with a single `examples/README.md` index. Test/visual scenarios now live
  together in `examples/testing/` with `run_all.py`; sample datasets are in
  `examples/data/`.
- PyPI release preparation: cleaned package metadata, fixed the publish
  workflow to sync dev build dependencies, and pointed the integration
  workflow at the visual test suite.
- Branded A4 showcase gallery (`examples/gallery/generate_brand_gallery.py`)
  producing four 300 DPI PNG maps: Estudio (ISO-style normalized, sunset
  orange, RUSLE soil-loss raster) and Company Inc. (poster style, soft green,
  Vega de Granada due-diligence localization).
- Logo rendering now trims transparent padding and draws the actual logo image
  in editorial title bands instead of only the monogram placeholder.
- Default main basemap switched to PNOA Máxima Actualidad (IGN WMS,
  `OI.OrthoimageCoverage`); the situation map uses ArcGIS Esri Community Map
  and a 1:8,000,000 provincial context scale in the branded showcase gallery.
- Added the Esparraguera MUP Nº 132 gallery
  (`examples/gallery/generate_esparraguera_gallery.py`): location, August
  2026 cloud-free Sentinel-2 NDVI/NDMI, D8 flow accumulation, TRI,
  preferential accumulation zones and 2017 MDSnV vegetation height, in Spanish
  with the Estudio identity across normalized/poster horizontal and vertical
  A4 maps in `output_esparraguera/`.
- Added four flat black-style Esparraguera examples
  (`examples/gallery/generate_esparraguera_monochrome.py`) with a black
  corporate layout, no shadows and the original coloured geometry/raster
  data styles (`output_esparraguera/monocromo/`), plus the optional
  `Estilo.sombra_placa` switch to disable the main-map plate shadow.
- Branded showcase soil-loss raster opacity lowered to 60 % over the PNOA
  orthophoto; map data rows gain more top/bottom breathing room inside their
  panel.
- Removed the title-card drop-shadow feature (`EstiloTitulo.sombra_*`), the
  `N` label on the north arrow, and data geometries/rasters from the
  situation map (basemap + study-area frame/marker only).

### Removed
- The QR block (`Bloques.qr`, `CartoMap.qr_texto`, `_dibujar_qr`) and the
  `qrcode` dependency, along with its space in every template and gallery.
- Legacy planning/audit documents (`plan.md`, `docs/audit_summary.md`),
  generated tile caches and review outputs, and placeholder repository URLs.

### Fixed
- Horizontal `poster` title card subtitles now keep their `subtitulo` role,
  rendering with the muted subtitle colour and normal weight; previously they
  inherited the bold title style and could overflow the panel edge on short
  side panels.
- Geometry CRS resolution for `CartoMap._scan` now honours `Geometria.crs`
  for Shapely/WKT sources (the same rule already used when loading layers),
  and rejects empty geometries with `GeometryError`. Missing/unreadable
  rasters now raise `RasterError` instead of a raw rasterio error.
- Main-map coordinate grid is now responsive: the grid step is selected per
  axis with nice round UTM values so the bottom and left edges always show
  roughly the same number of labels (about six) across extents, paper sizes,
  orientations and templates, instead of leaving edges with only one to three
  coordinates. Small panels cap the count to avoid label collisions.
- Removed the red accent pivot dot from the north arrow so it stays neutral
  and legible at small sizes.
- Source strips now re-wrap to the final allocated height so long
  attributions never overflow a compressed sidebar card.
- Text blocks wrap, shrink or truncate within their measured boxes instead of
  drawing past panel borders.
- Locator map extent matches its inner rectangle exactly (no letterboxing) and
  enforces a legible minimum study-area marker.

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


