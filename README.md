# CartoCanvas

**Print-ready cartographic sheets as code.**  
CartoCanvas is a pure-Python layout engine that turns rasters, vector geometries and base maps into complete A4/A3 map sheets as vector PDF and high-resolution PNG, without ArcPy or PyQGIS.

[![PyPI](https://img.shields.io/pypi/v/cartocanvas.svg?style=flat-square&labelColor=18191A)](https://pypi.org/project/cartocanvas/)
[![Docs](https://img.shields.io/badge/docs-cartocanvas.nemoralis.dev-BF935E?style=flat-square&labelColor=18191A)](https://cartocanvas.nemoralis.dev)
[![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12%20%7C%203.13-3776AB?style=flat-square&labelColor=18191A&logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-22C55E?style=flat-square&labelColor=18191A)](https://github.com/Deode22/cartocanvas/blob/master/LICENSE)
[![CI](https://img.shields.io/github/actions/workflow/status/Deode22/cartocanvas/ci.yml?branch=master&style=flat-square&labelColor=18191A&label=CI)](https://github.com/Deode22/cartocanvas/actions/workflows/ci.yml)

<img src="https://raw.githubusercontent.com/Deode22/cartocanvas/master/assets/readme/preview.jpg" alt="CartoCanvas ISO 5457/7200 map sheet generated in Python" width="100%">

## Documentation

Full guides, layout diagrams, API reference and examples live at [cartocanvas.nemoralis.dev](https://cartocanvas.nemoralis.dev).

## Why CartoCanvas

- **Pipeline-native:** designed for automated Python GIS workflows that need reproducible map sheets without a desktop GIS or proprietary runtime.
- **Deterministic layout engine:** frame, graticule, title card, legend, scale bar, locator, metadata and sources are measured with real font metrics before export. Blocks reflow instead of truncating.
- **Cartographic rigour:** rounded 1:N scale paired with a graphic scale bar, responsive UTM graticules, north arrow, CRS and EPSG metadata, drawing code, version, author, date and source attributions.
- **Standards where they belong:** full ISO 5457 / ISO 7200 compliance lives in the `iso-norm` family. Every template still follows strict cartographic conventions for scale, graticules and metadata.
- **Global basemaps by default:** Esri World Imagery satellite tiles for the main map and Esri Community Map vector tiles for the locator. PNOA WMS is supported as an explicit option for Spanish orthophoto coverage.
- **PDF + PNG export:** vector PDF with embedded TrueType text and a matching high-DPI PNG from the same composition.

## Quick start

```bash
pip install cartocanvas
```

```python
import cartocanvas as cc

cc.CartoMap(
    output="output/map.pdf",              # also writes output/map_preview.png
    title="Study area map",
    subtitle="CartoCanvas quick start",
    company="CartoCanvas",
    layout="normalized",
    format="A4",                          # A4 | A3
    crs="EPSG:25830",
    legend=cc.Legend(
        title="LEGEND",
        entries=[
            cc.Geometry(
                "zona.geojson",
                fill="#1d4ed8",
                stroke="#1e3a8a",
                opacity=0.35,
                label="Study area",
            ),
        ],
    ),
    metadata=[cc.DataRow("Area", "4 km²")],
    main_layers=[],                       # [] disables base maps; None uses defaults
    locator_layers=[],                    # [] disables the locator base map
    dpi=300,
).generate()
```

`generate()` returns the PDF path, or the PNG path when `output` ends in `.png`. Both formats are always written.

For a fully offline run, keep `main_layers=[]` and `locator_layers=[]` as above. Remove them (or set them to `None`) to use the default Esri basemaps.

## Template families

Pick the layout from the deliverable you need. All families share the same data model, blocks and export pipeline.

| Layout | Native orientation | Best for | Notes |
|---|---|---|---|
| `normalized` | landscape | Technical reports and official documentation | Clean corporate sheet with a measured bottom cartouche band and full-width sources strip. |
| `poster` | landscape | Commercial design, presentations and less technical audiences | Cleaner editorial composition with a focused side panel; the panel can sit on the right or left. |
| `default` | landscape | Classic sheets and backwards compatibility | Title card above the map with a separate side cartouche. |
| `iso-norm` / `iso_normalized` | landscape | Regulated technical delivery | Full ISO 5457 / ISO 7200 sheet: 20 mm left and 10 mm other borders, clean 0.7 mm frame, monochrome chrome and bottom-right ISO 7200 title block. |
| `vertical_normalized` | portrait | Technical portrait reports | Purpose-built portrait composition with bottom cartouche. |
| `vertical_poster` | portrait | Editorial portrait posters | Large full-width title card, wide map and two-column bottom cartouche. |
| `vertical_commercial` | portrait | Commercial and infographic portrait sheets | Dark title card, wide map, notes strip and logo contact row. |
| `vertical_iso_normalized` | portrait | ISO technical sheets in portrait | Portrait variant of `iso-norm`. |

Orientation dispatch is backwards-compatible: `normalized` with a vertical request maps to `vertical_normalized`, `poster` / `default` to `vertical_poster`, and `iso-norm` to `vertical_iso_normalized`.

<img src="https://raw.githubusercontent.com/Deode22/cartocanvas/master/assets/readme/location-poster.jpg" alt="CartoCanvas poster A4 portrait map sheet" width="42%"> <img src="https://raw.githubusercontent.com/Deode22/cartocanvas/master/assets/readme/accumulation-poster.jpg" alt="CartoCanvas poster A4 landscape map sheet" width="54%">

## Features

- **Data layers:** single-band rasters with continuous ramps or discrete palettes, and vector geometries from GeoDataFrame, GeoJSON, shapefile, WKT or Shapely.
- **Base maps:** XYZ raster tiles, WMS and MVT vector tiles with local cache, retries and attribution. Defaults are Esri World Imagery (main map) and Esri Community Map (locator).
- **Automatic CRS:** `crs="auto"` picks the WGS 84 UTM zone from the data centroid; explicit EPSG codes and custom CRS definitions are accepted.
- **Dynamic legends:** measures labels and ranges, selects 1 to 4 columns, compresses row pitch when needed and never draws outside its panel.
- **Switchable blocks:** toggle title, subtitle, organisation, legend, locator map, scale bar, north arrow, metadata table, notes, logo and sources with `Blocks` or a partial dictionary.
- **Configurable visual system:** `Style` and `TitleStyle` control the palette, fonts, title card, transparency, shadows and accents.
- **Localisation:** fixed map labels in English or Spanish with `lang="EN"` / `lang="ES"`, plus formatting helpers (`format_integer`, `format_text`, `translate`, `normalize_language`).
- **Typography safety:** real font metrics, wrapping, controlled shrinking and ellipsis control keep every block inside its frame.

## Data layers and legend

```python
import cartocanvas as cc

map_obj = cc.CartoMap(
    output="output/erosion.pdf",
    title="Soil erosion study",
    subtitle="Vega de Granada",
    layout="normalized",
    format="A4",
    legend=cc.Legend(
        title="EROSION",
        entries=[
            cc.RasterRamp(
                "rusle.tif",
                colormap="RdYlGn_r",
                vmin=0,
                vmax=100,
                label="RUSLE (t/ha/year)",
            ),
            cc.Geometry(
                "study_area.geojson",
                fill="#1d4ed8",
                stroke="#1e3a8a",
                opacity=0.2,
                label="Study area",
            ),
            cc.LegendText("Prepared for internal review"),
        ],
    ),
    metadata=[cc.DataRow("Area", "")],    # empty values are auto-filled when possible
    data_source="RUSLE 2026",
).generate()
```

## Basemaps and CRS

The default main layer is global Esri World Imagery satellite imagery:

```python
from cartocanvas import BaseLayer

layer = BaseLayer(
    type="xyz",
    url=(
        "https://server.arcgisonline.com/ArcGIS/rest/services/"
        "World_Imagery/MapServer/tile/{z}/{y}/{x}"
    ),
    name="Esri World Imagery",
    max_zoom=19,
    attribution="© Esri, Maxar, Earthstar Geographics",
)
```

PNOA Máxima Actualidad is available as an explicit WMS layer for Spanish orthophoto coverage. PNOA only covers Spain; outside Spain the IGN WMS returns a service exception, which CartoCanvas surfaces as `LayerError` and degrades cleanly:

```python
main_layers = [
    cc.BaseLayer(
        type="wms",
        url="https://www.ign.es/wms-inspire/pnoa-ma",
        layer="OI.OrthoimageCoverage",
        name="PNOA Máxima Actualidad",
        attribution="© IGN · PNOA MA",
    )
]
```

Use `cache_dir=".cache"` to persist downloaded tiles and WMS responses between runs. If a remote basemap is unavailable, CartoCanvas logs a warning and still renders your raster and vector data.

## Exports and output paths

| `output` | `output_png` | Written files | `generate()` returns |
|---|---|---|---|
| `output/map.pdf` | `None` | `output/map.pdf`, `output/map_preview.png` | PDF path |
| `output/map.pdf` | `output/map.png` | `output/map.pdf`, `output/map.png` | PDF path |
| `output/map.png` | `None` | `output/map.pdf`, `output/map.png` | PNG path |
| `output/map.png` | `output/full.png` | `output/map.pdf`, `output/full.png` | PNG path |

`dpi` controls PDF raster layers and the default PNG resolution (300 DPI by default). `dpi_png` overrides the PNG-only resolution.

## Public API

Top-level exports:

```python
import cartocanvas as cc

cc.CartoMap
cc.DataRow
cc.Blocks
cc.Legend
cc.LegendClass
cc.LegendText
cc.Geometry
cc.RasterRamp
cc.RasterPalette
cc.Style
cc.TitleStyle
cc.BaseLayer

cc.CartoCanvasError
cc.CRSError
cc.GeometryError
cc.LayerError
cc.LayoutError
cc.RasterError
cc.NoValidDataError

cc.export_map
cc.format_text
cc.format_integer
cc.normalize_language
cc.translate
```

`BaseLayer.default_main_layers()` returns the Esri World Imagery default and `BaseLayer.default_locator_layers()` returns the Esri Community Map default. Pass `main_layers=[]` or `locator_layers=[]` to disable base maps per panel.

## Examples and tests

The repository includes runnable examples and sample data under [`examples/`](https://github.com/Deode22/cartocanvas/tree/master/examples):

```bash
uv run python examples/basic/run_demo.py
uv run python examples/gallery/generate_gallery.py
uv run python examples/testing/run_all.py
```

The default test suite is hermetic and never requires network access:

```bash
uv sync --extra dev
uv run ruff check src/ tests/ examples/
uv run mypy src/cartocanvas
uv run pytest -q
uv run python -m build
uv run twine check dist/*
```

Visual and network scenarios (basemaps, WMS, MVT downloads) live in `examples/testing/` and run separately in the integration workflow.

## Project layout

```text
src/cartocanvas/     Package source and bundled layout assets
tests/               Hermetic pytest suite
examples/            Runnable examples, galleries, sample data and visual tests
.github/workflows/   CI, integration and PyPI publish workflows
pyproject.toml       Package metadata and tool configuration
CHANGELOG.md         Release history
```

## License

MIT. See [`LICENSE`](https://github.com/Deode22/cartocanvas/blob/master/LICENSE).

Contributions are welcome: see [`CONTRIBUTING.md`](https://github.com/Deode22/cartocanvas/blob/master/CONTRIBUTING.md) and [`SECURITY.md`](https://github.com/Deode22/cartocanvas/blob/master/SECURITY.md).
