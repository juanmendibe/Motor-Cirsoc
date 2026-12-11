"""Arma web/dist/ para publicar la interfaz web como artifact.

    python web/build.py

Copia index.html, empaqueta el código del motor (src/motor_cirsoc/**/*.py) en
motor.json —la página lo carga en Pyodide, así el cálculo es exactamente el
del repositorio—, agrega la muestra Galpón Diego como ejemplo y copia Pyodide
(con pydantic) en dist/py/: la página de Claude no deja descargar archivos de
otros sitios con fetch, así que Python tiene que viajar con la página.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import shutil
import subprocess
import tarfile
import urllib.request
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
PYODIDE = "314.0.8"
PYODIDE_URL = "https://github.com/pyodide/pyodide/releases/download/{v}/{f}"
CACHE = RAIZ / "web" / ".pyodide"
NUCLEO = ["pyodide.js", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json"]
PAQUETES = ["pydantic", "pydantic-core", "typing-extensions", "annotated-types", "typing-inspection"]


def _bajar(nombre: str, miembros) -> None:
    url = PYODIDE_URL.format(v=PYODIDE, f=nombre)
    print(f"Descargando {url} …")
    with urllib.request.urlopen(url) as r, tarfile.open(fileobj=r, mode="r|bz2") as tar:
        for m in tar:
            base = m.name.rsplit("/", 1)[-1]
            if m.isfile() and base in miembros:
                (CACHE / base).write_bytes(tar.extractfile(m).read())


def pyodide() -> list[str]:
    """Deja en CACHE el núcleo de Pyodide y las ruedas de pydantic; devuelve los archivos."""
    CACHE.mkdir(exist_ok=True)
    if not all((CACHE / f).exists() for f in NUCLEO):
        _bajar(f"pyodide-core-{PYODIDE}.tar.bz2", set(NUCLEO))
    lock = json.loads((CACHE / "pyodide-lock.json").read_text())
    ruedas = {lock["packages"][p]["file_name"]: lock["packages"][p]["sha256"] for p in PAQUETES}
    if not all((CACHE / f).exists() for f in ruedas):
        _bajar(f"pyodide-{PYODIDE}.tar.bz2", set(ruedas))
    for f, sha in ruedas.items():
        if hashlib.sha256((CACHE / f).read_bytes()).hexdigest() != sha:
            raise SystemExit(f"{f}: el sha256 no coincide con pyodide-lock.json")
    return NUCLEO + sorted(ruedas)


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
    (DIST / "py").mkdir()
    binarios = {}
    for f in pyodide():
        if f.endswith((".zip", ".whl")):  # el artifact no sirve .zip ni .whl: van en base64 dentro de un JSON
            binarios[f] = base64.b64encode((CACHE / f).read_bytes()).decode()
        elif f == "pyodide.js":  # el cargador importa el módulo .mjs: se sirve como .js
            txt = (CACHE / f).read_text(encoding="utf-8").replace("pyodide.asm.mjs", "pyodide.asm.js")
            (DIST / "py" / f).write_text(txt, encoding="utf-8")
        else:
            shutil.copy(CACHE / f, DIST / "py" / f.replace("pyodide.asm.mjs", "pyodide.asm.js"))
    (DIST / "py" / "paquetes.json").write_text(json.dumps(binarios), encoding="utf-8")
    for origen, destino in EJEMPLO.items():
        shutil.copy(MUESTRA / origen, DIST / "ejemplo" / destino)
    print(f"web/dist listo: {len(archivos)} módulos del motor, versión {version()}")


if __name__ == "__main__":
    main()
