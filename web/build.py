"""Arma web/dist/ para publicar la interfaz web como artifact.

    python web/build.py

Copia index.html, empaqueta el código del motor (src/motor_cirsoc/**/*.py) en
motor.json —la página lo carga en Pyodide, así el cálculo es exactamente el
del repositorio— y agrega la muestra Galpón Diego como ejemplo.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DIST = RAIZ / "web" / "dist"
MUESTRA = RAIZ / "tests" / "datos" / "galpon_diego"
EJEMPLO = {
    "Barras - Hipótesis.csv": "barras-hipotesis.csv",
    "Nudos - Geometría.csv": "nudos-geometria.csv",
    "Nudos - Reacciones (Hipótesis).csv": "nudos-reacciones.csv",
    "Estructura.ifc": "estructura-ifc.txt",
    "Barras - Combinaciones.csv": "barras-combinaciones.csv",
}


def version() -> str:
    try:
        sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=RAIZ, capture_output=True, text=True).stdout.strip()
    except OSError:
        sha = ""
    from tomllib import loads

    v = loads((RAIZ / "pyproject.toml").read_text())["project"]["version"]
    return f"v{v}" + (f" ({sha})" if sha else "")


def main() -> None:
    if DIST.exists():
        shutil.rmtree(DIST)
    (DIST / "ejemplo").mkdir(parents=True)
    shutil.copy(RAIZ / "web" / "index.html", DIST / "index.html")
    src = RAIZ / "src"
    archivos = {
        str(p.relative_to(src)).replace("\\", "/"): p.read_text(encoding="utf-8")
        for p in sorted((src / "motor_cirsoc").rglob("*.py"))
    }
    (DIST / "motor.json").write_text(json.dumps({"version": version(), "archivos": archivos}, ensure_ascii=False), encoding="utf-8")
    for origen, destino in EJEMPLO.items():
        shutil.copy(MUESTRA / origen, DIST / "ejemplo" / destino)
    print(f"web/dist listo: {len(archivos)} módulos del motor, versión {version()}")


if __name__ == "__main__":
    main()
