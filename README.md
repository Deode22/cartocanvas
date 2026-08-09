# CartoCanvas

Generador de planos cartograficos profesionales (A4/A3, apaisado o vertical)
en Python puro, sin ArcPy ni QGIS. Compone una lamina completa con banda de
titulo, mapa principal, cajetin (datos, leyenda, situacion, fuentes) y exporta
a PDF y PNG.

## Caracteristicas

- **Capas base** por teselas XYZ (contextily) y WMS con cache local y
  reintentos.
- **Capas de datos**: rasters de una banda (rampa continua o paleta discreta)
  y geometrias vectoriales (GeoDataFrame, GeoJSON/shapefile, WKT o shapely).
- **CRS automatico**: con `crs="auto"` se resuelve el huso UTM WGS84 del
  centro de los datos.
- **Escala 1:N redonda** y reticula en el mapa principal y en la situacion.
- **Cajetin configurable**: norte, barra de escala, filas de datos
  automaticas (Escala, Proyeccion, Centro) mas personalizadas, leyenda y
  fuentes.
- **Layouts JSON** editables para A4/A3 apaisado o vertical, sin tocar el
  codigo de dibujo.
- El **eje de situacion** dibuja las mismas capas de datos que el principal
  (con el marcador del centro opcional).

## Instalacion

```bash
pip install cartocanvas
```

Dependencias: numpy, matplotlib, rasterio, contextily, requests, pyproj,
xyzservices, pillow, shapely, geopandas.

## Uso

```python
import cartocanvas as cc

plano = cc.CartoMap(
    salida="plano.pdf",
    titulo="Estudio de erosion",
    subtitulo="Comarca X",
    empresa="ACME S.A.",
    leyenda=cc.Leyenda(
        titulo="EROSION",
        entradas=[
            cc.RasterRampa(
                "rusle.tif", colormap="viridis", vmin=0, vmax=50,
                etiqueta="RUSLE (t/ha·año)",
            ),
            cc.Geometria(
                "parcela.geojson", relleno="#3b6ea5", borde="#1f3864",
                etiqueta="Parcela", crs="EPSG:25830",
            ),
        ],
    ),
    datos=[cc.Dato("Superficie", "")],
)
plano.generar()  # genera plano.pdf (+ plano_preview.png)
```

Configuracion habitual:

```python
plano = cc.CartoMap(
    salida="plano.pdf",
    titulo="...", subtitulo="...", empresa="...",
    crs="auto",                    # o "EPSG:25830", "EPSG:4326", ...
    layout="a4_landscape",         # a4_landscape | a4_portrait | a3_landscape | a3_portrait
    escala_situacion=8_000_000,
    marcador_centro=True,          # False para ocultar el punto central de la situacion
    capas_principales=None,        # None = por defecto (Esri + IGN WMS)
    capas_situacion=None,          # None = por defecto (relieve Esri + IGN WMS)
    cache_dir=".cache",            # cache de WMS
    datos=[cc.Dato("Superficie", "")],
)
```

Las geometrias no exigen un motor concreto: geopandas las lee con el engine
(fiona/pyogrio) que tengas instalado. Si solo usas rasters, no se importa
geopandas.

## Estructura

```
src/cartocanvas/
├── canvas.py      # CartoMap: configuracion y pipeline completo
├── layout.py      # composicion en mm y layouts JSON
├── layers.py      # capas base (XYZ/WMS) y carga de datos
├── styles.py      # Estilo, leyenda y entradas (raster/geometria)
├── crs.py         # resolucion UTM y utilidades de proyeccion
├── grid.py        # reticulas
├── export.py      # exportacion PDF/PNG
├── defaults.py    # valores por defecto
├── exceptions.py  # errores especificos
└── assets/layouts/*.json
```

## Licencia

MIT (ver `LICENSE`).
