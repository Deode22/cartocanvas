"""Orquestador de la suite de tests de ``examples/testing/``.

Uso:
    uv run python examples/fulltest.py             # ejecuta todos los tests
    uv run python examples/fulltest.py test_datos  # ejecuta solo un test

Cada test genera sus planos en ``examples/output/<test>/``.
"""

import importlib
import os
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
TESTING = os.path.join(AQUI, "testing")

TESTS = [
    "test_datos",
    "test_titulos",
    "test_escala_situacion",
    "test_color_corporativo",
    "test_fuentes",
    "test_leyenda",
    "test_rampa",
    "test_paleta_discreta",
    "test_transparencia",
    "test_geometria",
    "test_estilos",
    "test_idioma",
]


def main() -> None:
    sys.path.insert(0, TESTING)
    solo = sys.argv[1] if len(sys.argv) > 1 else None
    nombres = [t for t in TESTS if t == solo] if solo else TESTS
    if not nombres:
        print(f"El test '{solo}' no esta en TESTS")
        sys.exit(2)

    fallidos: list[tuple[str, BaseException]] = []
    t0 = time.time()
    for nombre in nombres:
        ti = time.time()
        try:
            importlib.import_module(nombre).main()
            print(f"[OK]    {nombre} ({time.time() - ti:.1f} s)")
        except Exception as exc:  # noqa: BLE001
            fallidos.append((nombre, exc))
            print(f"[FALLO] {nombre}: {exc!r} ({time.time() - ti:.1f} s)")
    print(
        f"\n{len(nombres) - len(fallidos)}/{len(nombres)} tests OK "
        f"en {time.time() - t0:.1f} s"
    )
    if fallidos:
        for nombre, exc in fallidos:
            print(f"  - {nombre}: {exc!r}")
        sys.exit(1)


if __name__ == "__main__":
    main()
