# CartoCanvas

CartoCanvas generates professional cartographic plans (A4/A3, landscape or
portrait) in pure Python, with no ArcPy or QGIS dependency. It composes a full
sheet with a title block, main map, cartouche (data, legend, locator map,
sources) and exports to PDF and PNG.

## Features

- **Base layers** from XYZ tiles (contextily) and WMS, with local cache and retries.
- **Data layers**: single-band rasters (continuous ramp or discrete palette) and
  vector geometries (GeoDataFrame, GeoJSON/shapefile, WKT or shapely).
- **Automatic CRS**: with `crs="auto"` the UTM zone (WGS84) of the data centroid
  is resolved for you.
- **Rounded 1:N scale** and graticule on both the main map and the locator map.
- **Configurable cartouche**: north arrow, scale bar, automatic rows (Scale,
  Projection, Center) plus custom rows, legend, and sources.
- **Editable JSON layouts** for A4/A3 landscape or portrait, without touching the
  drawing code.
- The **locator map** draws the same data layers as the main map (with an optional
  center marker).

## Installation

```bash
pip install cartocanvas
```

Runtime dependencies: numpy, matplotlib, rasterio, contextily, requests, pyproj,
xyzservices, pillow, shapely, geopandas.

## Usage

```python
import cartocanvas as cc

plano = cc.CartoMap(
    salida="plano.pdf",
    titulo="Soil erosion study",
    subtitulo="Comarca X",
    empresa="ACME S.A.",
    leyenda=cc.Leyenda(
        titulo="EROSION",
        entradas=[
            cc.RasterRampa(
                "rusle.tif", colormap="viridis", vmin=0, vmax=50,
                etiqueta="RUSLE (t/ha/year)",
            ),
            cc.Geometria(
                "parcela.geojson", relleno="#3b6ea5", borde="#1f3864",
                etiqueta="Parcel", crs="EPSG:25830",
            ),
        ],
    ),
    datos=[cc.Dato("Superficie", "")],
)
plano.generar()  # writes plano.pdf (+ plano_preview.png)
```

Common configuration:

```python
plano = cc.CartoMap(
    salida="plano.pdf",
    titulo="...", subtitulo="...", empresa="...",
    crs="auto",                    # or "EPSG:25830", "EPSG:4326", ...
    layout="a4_landscape",         # a4_landscape | a4_portrait | a3_landscape | a3_portrait
    escala_situacion=8_000_000,
    marcador_centro=True,          # False to hide the locator center marker
    capas_principales=None,        # None = defaults (Esri + IGN WMS)
    capas_situacion=None,          # None = defaults (Esri relief + IGN WMS)
    cache_dir=".cache",            # WMS cache directory
    datos=[cc.Dato("Superficie", "")],
)
```

Geometries do not require a specific engine: geopandas reads them with whatever
IO engine (fiona/pyogrio) you have installed. If you only use rasters, geopandas
is never imported.

## Development

```bash
uv sync --extra dev
uv run ruff check src/ tests/
uv run mypy src/cartocanvas
uv run pytest -q
```

Network/matplotlib-heavy paths are covered by the `integration` workflow
(marked `@pytest.mark.integration`). See `CONTRIBUTING.md` for details.

## License

MIT. See `LICENSE`.
