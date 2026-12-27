# CartoCanvas

CartoCanvas generates professional cartographic plans (A4/A3) in pure Python,
with no ArcPy or QGIS dependency. It composes a complete sheet with a
deterministic, responsive layout engine: configurable title card, main map,
cartouche (dynamic legend, metadata, locator map, notes, logo and sources) and
exports both a vector PDF and a high-resolution PNG.

The visual system follows a modern cartographic/editorial language: a single
poster-style title card for every template (a translucent tinted fill with
coloured corporate-navy title, muted subtitle and a slim terracotta accent
bar), soft map plates, measured typography, zebra metadata tables, legend
column dividers and configurable title shading, opacity and text colours.

## Features

- **Horizontal (landscape) families**, default orientation `horizontal`:
  - `normalized` — technical/official sheet with the **map occupying two
    thirds of the sheet height**, a poster-style title card and a measured
    bottom cartouche band (metadata · legend/notes · locator · north/scale)
    plus a sources strip.
  - `poster` — editorial sheet with a **3/4 map + 1/4 vertical side panel**,
    configurable on the right (default) or left (`panel_position="left"`).
  - `default` - classic layout with the title band above the map and a side
    cartouche, kept for backwards compatibility.
  - `iso-norm` (`iso_normalized`) - ISO 5457/7200 technical sheet with fixed
    20/10 mm borders, a clean 0.7 mm frame (no reference grid or centring
    marks), monochrome chrome and a bottom-right ISO 7200 title block with
    measured text fitting and readable label/value typography. Available in
    landscape; vertical dispatches to `vertical_iso_normalized`.
- **Purpose-built vertical (portrait) families**, always with the **cartouche
  at the bottom** (never squashed landscape layouts):
  - `vertical_normalized` — technical portrait sheet: map on top, bottom
    title card, two-column cartouche (metadata/scale/logo + legend, notes and
    locator).
  - `vertical_poster` — editorial portrait poster: large full-width title card
    on top, wide map, two-column bottom cartouche card.
  - `vertical_commercial` - commercial/infographic portrait: dark title card,
    wide map and bottom cartouche with notes strip and logo contact row.
  - `vertical_iso_normalized` - portrait variant of `iso-norm`.
- **Backwards-compatible orientation dispatch**: `normalized` + vertical maps
  to `vertical_normalized`; `poster`/`default` + vertical maps to
  `vertical_poster`; `iso-norm` + vertical maps to
  `vertical_iso_normalized`. Explicit vertical templates reject a horizontal
  orientation with a clear `LayoutError`.
- **Poster title style everywhere, fully configurable**: every template uses
  the editorial poster title card by default: a translucent tinted fill (the
  corporate colour at 10 % opacity), coloured corporate-navy title, muted
  subtitle/metadata and a slim terracotta accent bar. With
  `cc.TitleStyle(...)` (or `cc.Style(title_style=...)`) you can set the
  background colour and its opacity, and the title/subtitle/metadata/accent
  colours. On `iso-norm`, chrome is forced to monochrome black/grey while
  data layers keep their colours.
- **Switchable blocks** with automatic space redistribution: title, subtitle,
  organisation, legend, locator map, scale bar, north arrow, metadata table,
  notes, logo and sources.
- **Numeric scale paired with the scale bar**: the representative fraction
  `1:N` is drawn with the graphic scale bar, not repeated in the metadata
  table.
- **Dynamic legend** that measures labels and ranges, selects 1–4 columns,
  compresses the row pitch down to a readable minimum, and truncates with an
  `… +N` summary only as a last resort. It never draws outside its panel.
- **Overflow control** on every text block: real font metrics, wrapping,
  controlled shrinking and ellipsis truncation. The scale bar adapts its
  labels (`all`, `even` or `ends`) to avoid overlaps in narrow panels.
- **Cartographic rigour**: rounded 1:N scale with its graphic bar, a
  responsive graticule whose bottom and left edges each keep roughly the same
  number of coordinate labels (about six, using nice round UTM steps chosen
  per axis and capped on small panels), clean two-tone north arrow without any
  pivot dot, CRS/EPSG, centre, drawing code, version, author, date and data
  sources. See
  [`docs/design_standards.md`](docs/design_standards.md) for ISO 5457 /
  ISO 7200 / ISO 19115 / IGN / OGC rules, composition and the editorial
  system.
- **Base layers** from XYZ tiles (contextily), WMS and MVT vector tiles with
  local cache and retries.
- **Data layers**: single-band rasters (continuous ramp or discrete palette)
  and vector geometries (GeoDataFrame, GeoJSON/shapefile, WKT or shapely).
- **Automatic CRS**: with `crs="auto"` the WGS 84 UTM zone of the data centroid
  is resolved for you.
- **High-resolution exports**: PDF with embedded TrueType text (selectable and
  searchable) and PNG at the same configured DPI (300 DPI by default).

## Installation

```bash
pip install cartocanvas
```

Runtime dependencies: numpy, matplotlib, rasterio, contextily, requests, pyproj,
xyzservices, pillow, shapely, geopandas, mapbox-vector-tile.

## Quick start

```python
import cartocanvas as cc

map_obj = cc.CartoMap(
    output="plano.pdf",                 # also writes plano_preview.png
    title="Estudio de erosión de suelos",
    subtitle="Vega de Granada · escenario actual",
    company="CartoCanvas S.L.",
    layout="normalized",                # horizontal by default; see templates
    format="A4",                       # A4 | A3
    legend=cc.Legend(
        title="EROSIÓN",
        entries=[
            cc.RasterRamp(
                "rusle.tif", colormap="RdYlGn_r", vmin=0, vmax=100,
                label="RUSLE (t/ha·año)",
            ),
            cc.Geometry(
                "parcela.geojson", fill="#1d4ed8", stroke="#1e3a8a",
                opacity=0.2, label="Zona de estudio",
            ),
        ],
    ),
    metadata=[cc.DataRow("Superficie", ""), cc.DataRow("Escenario", "Actual")],
    notes="Datos de ejemplo para revisión.",
    data_source="Modelo RUSLE 2026",
    drawing_code="CC-ER-001",
    version="1.0",
    author="Unidad de Cartografía",
    dpi=300,                            # PDF raster layers and PNG resolution
)
map_obj.generate()
```

`generate()` returns the PDF path, or the PNG path when `output` ends in
`.png`. To choose the export paths explicitly:

```python
map_obj = cc.CartoMap(
    output="output/plano.pdf",
    output_png="output/plano.png",       # optional explicit PNG path
    dpi=300,                             # default 300 DPI
    dpi_png=150,                         # optional PNG-only resolution
)
```

## Title appearance

All templates use the editorial poster title card by default: a translucent
tinted background (corporate colour at 10 % opacity), coloured title and
subtitle, muted metadata and a terracotta accent bar. Customise its background
shading, opacity and text colours once on the map or on the reusable `Style`:

```python
map_obj = cc.CartoMap(
    output="plano.pdf",
    title="Estudio de erosión de suelos",
    subtitle="Vega de Granada · escenario actual",
    company="CartoCanvas S.L.",
    title_style=cc.TitleStyle(
        background_color="#0f2a4a",           # None inherits Style.corporate_color
        background_opacity=0.18,             # 0..1 translucency of the title card
        text_color="#0f2a4a",           # None inherits Style.corporate_color
        subtitle_color="#555555",       # None inherits Style.muted_color
        meta_color="#555555",            # None inherits Style.muted_color
        accent_color="#C8553D",          # None inherits Style.accent_color
        show_accent=True,
    ),
    ...
)

# Equivalent reusable form:
style = cc.Style(
    corporate_color="#1f3864",
    title_style=cc.TitleStyle(background_opacity=0.14),
)
```

`TitleStyle` is frozen: create a new one instead of mutating it. Invalid
opacity values raise `ValueError`, and `CartoMap(title_style=...)` must be an
`TitleStyle` instance. `iso-norm` sheets override the title/accent chrome to
monochrome black/grey regardless of the configured corporate colour.

## Templates and paper sizes

| Template | Orientation | A4 | A3 | Description |
|---|---|---|---|---|
| `normalized` | landscape | yes | yes | Map on top (2/3 of sheet height); title card and bottom cartouche band |
| `poster` | landscape | yes | yes | 3/4 map + 1/4 vertical side panel (left or right) |
| `default` | landscape | yes | yes | Classic: title band above map + side cartouche |
| `vertical_normalized` | portrait | yes | yes | Technical portrait sheet; bottom title card + cartouche |
| `vertical_poster` | portrait | yes | yes | Editorial poster; top full-width title card + bottom cartouche |
| `vertical_commercial` | portrait | yes | yes | Commercial infographic; title card + bottom cartouche |
| `iso_normalized` | landscape | yes | yes | ISO 5457/7200 technical sheet (`iso-norm`): clean margins, monochrome chrome, ISO 7200 title block |
| `vertical_iso_normalized` | portrait | yes | yes | Portrait ISO 5457/7200 technical sheet |

All families work in A4 and A3. A3 scales geometry by √2 and typography by
1.2. The default orientation is `horizontal` for landscape families and
`vertical` for portrait families. `iso_norm=True` upgrades `normalized` to
`iso_normalized`; ISO poster variants are intentionally not provided.
In `iso-norm`, chrome (north arrow, scale bar, panel headers and highlights)
is forced to black/grey, while data layers keep their colours.

```python
cc.CartoMap(layout="normalized", format="A3", ...)                 # landscape
cc.CartoMap(layout="vertical_normalized", format="A4", ...)        # portrait
cc.CartoMap(layout="vertical_poster", format="A3", ...)            # portrait
cc.CartoMap(layout="vertical_commercial", format="A4", ...)        # portrait
cc.CartoMap(layout="poster", format="A4", panel_position="left", ...)   # side panel left
cc.CartoMap(layout="iso-norm", format="A4", ...)                   # ISO technical
cc.CartoMap(layout="iso-norm", format="A4", orientation="vertical", ...)

# Backwards compatible: portrait request on a landscape family dispatches
# to the corresponding portrait family instead of squashing the layout.
cc.CartoMap(layout="poster", format="A4", orientation="vertical", ...)
```

Spanish aliases are also accepted: `normalizada`, `cartel`/`editorial`,
`clasica`, `vertical_normalizada`, `vertical_comercial`, `iso-norm`,
`vertical_iso_normalized`, etc. `vertical_commercial` also accepts
`comercial`, `commercial`, `vertical_comercial` and `comercial_vertical`.

In `normalized` landscape sheets the map zone keeps at least two thirds of the
sheet height with the standard information blocks (the cartouche band is
capped to reserve that share). Disabling blocks lets the map grow beyond two
thirds, keeping the layout responsive.

## Switchable blocks

Use the frozen `Blocks` dataclass or a dictionary with Spanish or English
aliases. A block without content (notes without text, sources without layers
or `data_source`, logo without organisation) is omitted automatically.

```python
map_obj = cc.CartoMap(
    output="plano_minimo.pdf",
    title="Plano mínimo",
    layout="vertical_normalized",
    blocks=cc.Blocks(
        title=True, subtitle=False, company=False, legend=True,
        locator=False, scale=True, north=False, metadata=False,
        sources=False, notes=False, logo=False,
    ),
    ...
)

# English aliases and partial dictionaries are accepted too:
map_obj = cc.CartoMap(
    ...,
    blocks={"legend": True, "locator": False, "metadata": False},
)
```

Removing a block recalculates the layout: the map expands, bottom-band columns
share the freed width, sidebar rows resize, and portrait cartouches collapse
their columns instead of leaving empty cards. In the technical portrait
template notes keep their natural height and the locator fills the freed row,
while the legend panel never grows into a large empty box.

## Geometry, raster and CRS options

```python
map_obj = cc.CartoMap(
    output="plano.pdf",
    crs="auto",                    # or "EPSG:25830", "EPSG:4326", ...
    locator_scale=250_000,      # locator map scale (default 8_000_000)
    center_marker=True,          # False hides the locator centre marker
    main_layers=None,        # None = defaults (PNOA Máxima Actualidad, IGN WMS)
    locator_layers=None,          # None = defaults (Esri Community Map / ArcGIS)
    cache_dir=".cache",            # tile/WMS cache directory
    binding_margin=0.0,     # optional ISO 5457 binding margin in mm
)
```

Geometries do not require a specific IO engine: geopandas reads them with
whatever engine (fiona/pyogrio) you have installed. If you only use rasters,
geopandas is never imported.

## Examples and visual review galleries

Runnable examples and their sample data live under [`examples/`](examples/README.md),
organized into `basic/`, `gallery/`, `testing/` and `data/`.

1. **Hermetic template gallery** — renders all current families
   (`normalized`, `poster`, `default`, `vertical_normalized`,
   `vertical_poster`, `vertical_commercial`) in A4/A3 and the `minimum`,
   `estandar` and `extremo` scenarios, in both PDF and PNG:

   ```bash
   uv run python examples/gallery/generate_gallery.py
   ```

   Output: `output/review/` (git-ignored) with names such as
   `vertical_poster_A4_vertical_estandar.pdf` and `.png`.

2. **Real-data Spain gallery** — renders real municipal boundaries of the Vega
   de Granada (`examples/data/`) over the default Esri/IGN basemaps and vector
   locator tiles, exercising every family with real geometries and network
   layers:

   ```bash
   uv run python examples/gallery/generate_spain_gallery.py
   ```

   Output: `output/review/espana/` (git-ignored) with samples such as
   `espana_vertical_commercial_A3_vertical_estandar.pdf` and `.png`.

3. **Branded A4 showcase gallery** — renders four PNG maps (300 DPI) for
   Estudio (`normalized` horizontal/vertical with the RUSLE raster) and
   Company Inc. (`poster` horizontal/vertical with Vega de Granada
   due-diligence localization):

   ```bash
   uv run python examples/gallery/generate_brand_gallery.py
   ```

   Output: `output/review/brand/` (git-ignored).

4. **Esparraguera MUP Nº 132 suite** — renders seven studies (location,
   August 2026 Sentinel-2 NDVI and NDMI, D8 flow accumulation, TRI,
   preferential accumulation zones and 2017 vegetation height) in Spanish with
   the Estudio identity, each in normalized/poster horizontal/vertical A4:

   ```bash
   uv run python examples/gallery/generate_esparraguera_gallery.py
   ```

   Output: `output_esparraguera/` (git-ignored), with PDF and PNG maps.

The visual test suite in `examples/testing/` covers individual features and
writes its outputs to `examples/output/`. Run it with:

```bash
uv run python examples/testing/run_all.py
```

The stress scenarios cover long titles, 37-class legends, 20 metadata rows and
long notes/sources. Real-data samples confirm the aspect ratio, graticule,
basemap attribution, geometry overlay and locator behaviour with Spanish
municipal geometries.

## Documentation

- [`docs/wiki/index.md`](docs/wiki/index.md) — complete English wiki and user
  guide: installation, quick start, templates, blocks, styles, data layers,
  legends, base maps, CRS/extent, exports, localisation, examples, standards,
  API reference and development guide.
- [`docs/guia_uso.md`](docs/guia_uso.md) — guía de uso en español: start
  rápido sin red, plantillas, blocks, legend dinámica, estilos, exportación,
  errores frecuentes y verificación de galerías.
- [`docs/design_standards.md`](docs/design_standards.md) — reglas
  cartográficas y editoriales aplicadas (ISO 216, ISO 5457, ISO 7200,
  ISO 19115, IGN/OGC) y arquitectura de plantillas.
- [`examples/README.md`](examples/README.md) — index of runnable examples,
  galleries, sample data and the visual test suite.

### Documentation site

The MkDocs Material site is configured in [`mkdocs.yml`](mkdocs.yml) with a
custom light theme, bundled fonts and showcase assets under `docs/`.

```bash
# Docker (static site served by nginx on http://localhost:9123)
docker compose -f docs/docker-compose.yml up --build

# Local development with live reload (Python 3.11+)
uv sync --extra docs
uv run mkdocs serve
```

## Development

```bash
uv sync --extra dev
uv run ruff check src/ tests/ examples/
uv run mypy src/cartocanvas
uv run pytest -q
```

The default `pytest` suite in `tests/` is hermetic. Network/basemap visual
checks live in `examples/testing/` and run in the `integration` workflow. See
`CONTRIBUTING.md` for details.

## License

MIT. See `LICENSE`.
