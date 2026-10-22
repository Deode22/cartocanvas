# CartoCanvas — Plan de refactorización y preparación para PyPI

Auditoría completa del paquete (sept 2026) y plan aprobado en 5 fases.

## Fase A — Fixes críticos y mayores (con tests de regresión)

| ID | Problema | Fix |
|----|----------|-----|
| A1 | Geometría vacía produce bounds NaN → StopIteration/ValueError silencioso en `cargar_geometria`/`_a_gdf` (layers.py:1009-1023) | Validar `gdf.empty` → `GeometryError` |
| A2 | `RasterDatos.area_km2` hardcodea 100 m²/pixel (layers.py:892-894); raster de 25 m → área 5× mayor | Calcular área desde la resolución real (transform de salida) |
| A3 | `grid._paso` sin fallback → `StopIteration` (grid.py:19-20); crashea a 1:200.000/1:500.000; `_escala_y_extent` sin clamp >1:500.000 | Fallback al último paso + ampliar `PASOS_RETICULA`; clamp/error claro sobre la escala máxima |
| A4 | Raster inexistente → `RasterioIOError` crudo (rama `FileNotFoundError` muerta, layers.py:929-930) | Capturar `OSError` → `RasterError` |
| A5 | Errores de red no envueltos; una tesela MVT rota tira todo el basemap; una `Session` por tesela (64 handshakes) | Envolver red → `LayerError`; saltar teselas fallidas con `try/except`; sesión por hilo (`threading.local`) |
| A6 | WMS 1.3.0 axis-swap solo EPSG:4326 (no 4258/4269); query sin URL-encode | Axis-swap en todos los CRS geográficos (orden lat,lon) + `urlencode` |
| A7 | Parser MVT limitado (sin `interpolate`/`match`/`hsl`/anclas); `{s}` subdominio roto | Extraer a `mvt.py` con expresiones `interpolate`/`match`/`get`/`coalesce`, colores `hsl`/`hsla`, fallback `{s}` |
| A8 | Caches `_ESTILO_CACHE`/`_FUENTE_CACHE` sin límite ni locks; escritura disco no atómica | Caches acotados con locks + escritura a archivo temporal + rename |
| A9 | Layout JSON sin validación → excepciones no controladas; `filas_cajetin["situacion"]` sin guarda (canvas.py:366) | `_validar_layout` → `LayoutError` (zonas obligatorias, positivas, dentro de página) + `.get` en canvas |
| A10 | Barra de escala gigante latente; SITUACIÓN sin separador de miles; `_texto_atribucion` IndexError; fringing RGBA unpremultiplied; `Image.LANCZOS` deprecado; `salida = np.empty_like` con ruido | Guards + clamp barra; formato `1:8.000.000`; atribución defensiva; premultiply alpha; `Image.Resampling.LANCZOS` (pillow>=9.1); `np.zeros_like` + `init_dest_nodata=0` |

## Fase B — Refactor (sin romper la API pública ES)

- B11: Tipado de funciones públicas + config `[tool.mypy]` + `py.typed`.
- B12: Eliminar código muerto (`swatch_fig`, `hex_a_rgba`, campos `margen`/`cabecera`, imports `time`/`field`); hacer que `CRSError` se lance de verdad en `resolve_crs`.
- B13: Extraer el renderer MVT (~300 líneas) de `layers.py` a `mvt.py` re-exportando símbolos públicos.
- B14: Dataclasses `frozen=True` (`Estilo`, `Clase`, `Dato`, entradas de leyenda, `Leyenda`); adaptar `_autofill_superficie` para reemplazar en vez de mutar.

## Fase C — Metadatos y tooling

- C15: `pyproject.toml`: versión de fuente única (`_version.py` + `[tool.setuptools.dynamic]`), `license-files=["LICENSE"]`, `project.urls`, clasificadores 3.10–3.13 + keywords bilingües, extras dev (ruff, mypy, pytest-cov, build, twine), `.python-version`.
- C16: configs `[tool.ruff]`, `[tool.mypy]`, `[tool.pytest.ini_options]` (marker `integration`), `[tool.coverage]`.

## Fase D — Scaffolding profesional

- D17: README.md EN (badges, quickstart, layouts/estilos, notas de red/cache/fuentes, troubleshooting); corregir la sección *Structure* desactualizada.
- D18: AGENTS.md (mapa del repo, arquitectura del pipeline, convenciones ES/EN, gotchas, comandos).
- D19: CONTRIBUTING.md (setup uv, comandos de test, lint/typecheck, política de PR/tag/changelog).
- D20: SECURITY.md.
- D21: GitHub Actions: `ci.yml` (matriz 3.10–3.13: ruff, mypy, pytest unit con umbral, build, twine check), `integration.yml` (cron + workflow_dispatch), `publish.yml` (tags `v*`, trusted publishing).
- D22: `.github/dependabot.yml`.

## Fase E — Higiene y release (sin push)

- E23: `.gitignore` (quitar `*.pdf/*.png` globales; añadir `examples/output/`, `examples/.cache/`, `*.pkl`, `.coverage`, `htmlcov/`).
- E24: `git rm -r --cached examples/.cache` (897 ficheros, se mantienen en disco).
- E25: Commits lógicos del desfase (estilos, canvas, layout, tests) + fixes; bump `v0.1.1`; CHANGELOG en formato Keep a Changelog.
- E26: Sin remote/push; dejar `publish.yml` listo y documentar `gh repo create`.

## Verificación final

- `uv run python -m pytest` (unit, sin red) con umbral de cobertura.
- `uv run ruff check` y `uv run mypy`.
- `python -m build` + `twine check`.
- Render end-to-end con raster de 25 m para confirmar fixes de área/escala.