# Changelog

## [Unreleased]

- Rendimiento: cache persistente de teselas XYZ (contextily) y descarga
  paralela de teselas y WMS. La generacion pasa de ~90 s a ~7-10 s con la
  cache caliente.
- Correccion: el rectangulo de la banda de titulo tapaba titulo, subtitulo,
  empresa y fecha (zorder del fondo por encima del texto).
- Correccion: la barra de escala elegia tramos con minimo de 100 m, por lo que
  su ancho variaba mucho segun la escala del plano y las etiquetas se
  solapaban. Ahora usa tramos redondos (1, 2, 5 x 10^k m) con espaciado
  minimo en funcion del ancho de las etiquetas: la barra ocupa siempre un
  ancho parecido y las cifras no se solapan.
- Suite de tests de ejemplo en `examples/testing/` con orquestador
  `examples/fulltest.py` (10 tests, 14 planos).

## [0.1.0] - 2026-08-08

- Version inicial: modulo `cartocanvas` para generar planos cartograficos
  A4/A3 (PDF + PNG) sin ArcPy ni QGIS.
- Composicion por layouts JSON (a4/a3, apaisado/vertical).
- Capas base XYZ (Esri) y WMS (IGN) configurables con override.
- Capas de datos: rasters por banda (rampa continua o paleta discreta) y
  geometrias (GeoDataFrame/GeoJSON/WKT) con estilo de relleno y borde.
- CRS automatico (huso UTM desde los datos) o explicito.
- Estilo corporativo: color, fuentes de titulos y cuerpo.
- Filas de "Datos del plano" personalizables; Escala, Proyeccion y Centro
  automaticas.
- Barra de escala con tramos multiplos de 100 m.
