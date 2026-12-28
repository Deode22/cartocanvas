# CartoCanvas examples

Full library documentation is available at [cartocanvas.nemoralis.dev](https://cartocanvas.nemoralis.dev).

Everything runnable lives here, with all sample data in one place:

```text
examples/
├── basic/       Single-map examples using the public API
├── gallery/     Visual review galleries (synthetic and real data)
├── testing/     Visual scenario suite and its runner
└── data/        Sample raster and vector datasets
```

Generated files go to the repository-level `output/` or `examples/output/`
folders, which are git-ignored. Run commands from the repository root.

## Basic examples

| Script | What it shows | Network |
|---|---|---|
| `basic/run_demo.py` | Offline raster map with basemaps disabled | No |
| `basic/ejemplo_rusle.py` | Raster with a continuous colour ramp | Yes (basemaps) |
| `basic/ejemplo_geometria.py` | Vector polygon with fill and outline | Yes (basemaps) |

```bash
uv run python examples/basic/run_demo.py
uv run python examples/basic/ejemplo_rusle.py
uv run python examples/basic/ejemplo_geometria.py
```

## Galleries

- `gallery/generate_gallery.py` renders all six template families × A4/A3 ×
  `minimum`/`estandar`/`extremo` in PDF and PNG, hermetically (no network).
  Output: `output/review/`.
- `gallery/generate_spain_gallery.py` renders real Vega de Granada municipal
  geometries over the default Esri World Imagery and Esri Community Map
  basemaps. Output:
  `output/review/espana/`.
- `gallery/generate_brand_gallery.py` renders four branded A4 PNG showcase
  maps with Esri World Imagery as the main basemap and ArcGIS Esri
  Community Map at 1:8,000,000 in the situation map: Estudio (`normalized`
  horizontal/vertical, sunset-orange RUSLE study) and Company Inc. (`poster`
  horizontal/vertical, soft-green due-diligence localization). Output:
  `output/review/brand/`.
- `gallery/generate_esparraguera_gallery.py` renders the Esparraguera MUP
  Nº 132 suite in Spanish with the Estudio identity: location, August 2026
  Sentinel-2 NDVI/NDMI, D8 flow accumulation, TRI, preferential accumulation
  zones and 2017 vegetation height, each in normalized/poster horizontal and
  vertical A4. Output: `output_esparraguera/` (PDF + PNG).
- `gallery/generate_esparraguera_gallery.py <study>` regenerates a single
  study folder (e.g. `ndvi_agosto_2026`, `tri`, `localizacion`).
- `gallery/generate_esparraguera_monochrome.py` renders four flat black-style
  A4 normalized PNGs for Localización, NDVI, NDMI and Altura de la vegetación
  (black corporate layout, no shadow plates, original coloured data overlays
  and raster ramps/classes) to `output_esparraguera/monocromo/`.
- `gallery/generate_dist_gallery.py` renders the English product showcase
  suite for Esparraguera (location/TRI/accumulation zones plus ISO-norm TRI,
  horizontal and vertical, corporate `#BF935E`, PNG only) to
  `examples/output_dist/` using `assets/logo.png`.
- `gallery/generate_slope_gallery.py` renders the English Esparraguera slope
  suite (five classes: 0-15, 15-30, 30-45, 45-60 and >60 %, clipped to the
  MUP geometry mask, turbo ramp, 10 m DEM) in normalized, poster and iso-norm
  models, horizontal and vertical, to `examples/output_dist/`.

```bash
uv run python examples/gallery/generate_gallery.py
uv run python examples/gallery/generate_spain_gallery.py
uv run python examples/gallery/generate_brand_gallery.py
uv run python examples/gallery/generate_esparraguera_gallery.py
uv run python examples/gallery/generate_esparraguera_monochrome.py
uv run python examples/gallery/generate_dist_gallery.py
uv run python examples/gallery/generate_slope_gallery.py
```

## Visual test suite (`testing/`)

`testing/` groups every visual test scenario and its shared helpers
(`_comun.py`). Run the whole suite or a single scenario:

```bash
uv run python examples/testing/run_all.py
uv run python examples/testing/run_all.py test_datos
```

Each scenario writes `examples/output/<test>/<test>.pdf` (and its PNG preview).
These examples use the default basemaps, so the integration workflow runs them
with network access.

| Scenario | What it checks |
|---|---|
| `test_datos` | Custom metadata rows |
| `test_titulos` | Title, subtitle and organisation band |
| `test_escala_situacion` | Near and far locator map scales |
| `test_color_corporativo` | Custom corporate colour (`Style`) |
| `test_fuentes` | Alternative title/body fonts |
| `test_leyenda` | Raster ramp, geometry and text legend rows |
| `test_rampa` | Colour ramps and `vmin`/`vmax` stretching |
| `test_paleta_discreta` | Discrete palette with few and many classes |
| `test_transparencia` | Raster opacity |
| `test_geometria` | Vector fill/outline and opacity |
| `test_estilos` | `default`, `normalized` and `poster` layouts in A4/A3 |
| `test_idioma` | Fixed labels in English and Spanish (`lang="EN"`/`"ES"`) |

## Data (`data/`)

| File | Description |
|---|---|
| `A_rusle_actual.tif` | Single-band RUSLE raster (EPSG:32630) |
| `zona_estudio.geojson` | Study-area polygon (EPSG:25830) |
| `vega_granada_municipios.geojson` | Seven real municipalities of the Vega de Granada (OpenStreetMap, ODbL) |
| `logo_estudio.png` | Estudio brand logo (transparent background) |
| `logo_company.png` | Company Inc. brand logo (transparent background) |
| `esparraguera.geojson` | MUP Nº 132 Esparraguera boundary, Castellón (199,88 ha) |
| `MDT_esparraguera.tif` | 2 m digital terrain model (EPSG:25831) |
| `MDSnV_esparraguera.tif` | 2017 vegetation-height surface model, MDSnV (EPSG:25831) |
| `esparraguera.qmd` | QGIS layer metadata for the MUP boundary |
