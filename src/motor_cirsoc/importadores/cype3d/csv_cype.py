"""Lectura de los CSV que exporta CYPE 3D (2027.a).

Formato observado en las muestras reales:
- codificación latin-1 (Windows-1252), separador ';', punto decimal, CRLF;
- encabezado con unidades entre paréntesis: "N (kN)", "My (kN·m)", "Posición (m)".

Archivos que usa el importador:
- "Barras - Hipótesis.csv":      Barra;Hipótesis;Posición (m);N;Vy;Vz;Mt;My;Mz
- "Barras - Combinaciones.csv":  Barra;Combinación;Descripción;Posición (m);N;...
- "Nudos - Geometría.csv":       Referencia;X (m);Y (m);Z (m)
- "Nudos - Reacciones (Hipótesis).csv": Referencia;Descripción;Rx;Ry;Rz;Mx;My;Mz
"""

from __future__ import annotations

import csv
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

ENCODINGS = ("utf-8-sig", "cp1252", "latin-1")

# Factores a las unidades internas (kN, kN·m, m)
UNIDADES = {
    "kn": 1.0,
    "kn·m": 1.0,
    "kn.m": 1.0,
    "knm": 1.0,
    "kn*m": 1.0,
    "t": 9.80665,
    "tf": 9.80665,
    "t·m": 9.80665,
    "tf·m": 9.80665,
    "t.m": 9.80665,
    "kgf": 0.00980665,
    "kgf·m": 0.00980665,
    "m": 1.0,
    "cm": 0.01,
    "mm": 0.001,
}


def normalizar(texto: str) -> str:
    """Minúsculas, sin tildes ni espacios repetidos (para comparar encabezados)."""
    t = unicodedata.normalize("NFKD", texto)
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", t).strip().lower()


def clave_hipotesis(nombre: str) -> str:
    """CYPE escribe "V(0°) H1" en hipótesis y "V(0°)H1" dentro del nombre de la combinación."""
    return re.sub(r"\s+", "", nombre)


@dataclass
class Columna:
    nombre: str  # nombre sin unidad, normalizado: "n", "posicion", "barra"...
    factor: float = 1.0  # a unidades internas


def _parse_encabezado(campos: list[str]) -> list[Columna]:
    cols = []
    for campo in campos:
        m = re.match(r"^(.*?)\s*\(([^)]*)\)\s*$", campo)
        if m:
            nombre, unidad = m.group(1), normalizar(m.group(2))
            factor = UNIDADES.get(unidad.replace(" ", ""))
            if factor is None:
                raise ValueError(f"Unidad no reconocida en el CSV de CYPE: '{campo}'")
        else:
            nombre, factor = campo, 1.0
        cols.append(Columna(normalizar(nombre), factor))
    return cols


def leer_texto(ruta: Path) -> str:
    datos = Path(ruta).read_bytes()
    for enc in ENCODINGS:
        try:
            return datos.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"No se pudo decodificar {ruta}")


def filas(ruta: str | Path) -> Iterator[tuple[int, dict[str, str | float]]]:
    """Itera las filas del CSV como diccionarios {columna normalizada: valor}.

    Los valores de columnas con unidad se devuelven como float convertidos a
    unidades internas; el resto como texto. Devuelve también el número de línea.
    """
    ruta = Path(ruta)
    lector = csv.reader(leer_texto(ruta).splitlines(), delimiter=";")
    encabezado = _parse_encabezado(next(lector))
    for nro, campos in enumerate(lector, start=2):
        if not campos or all(not c.strip() for c in campos):
            continue
        fila: dict[str, str | float] = {}
        for col, valor in zip(encabezado, campos):
            if col.factor != 1.0 or _es_numerica(col.nombre):
                fila[col.nombre] = float(valor.replace(",", ".")) * col.factor
            else:
                fila[col.nombre] = valor.strip()
        yield nro, fila


_NUMERICAS = {"posicion", "n", "vy", "vz", "mt", "my", "mz", "rx", "ry", "rz", "mx", "x", "y", "z"}


def _es_numerica(nombre: str) -> bool:
    return nombre in _NUMERICAS


def parsear_nombre_combinacion(nombre: str) -> dict[str, float]:
    """'1.2·PP+0.5·Q+1.6·V(0°)H1' -> {'PP': 1.2, 'Q': 0.5, 'V(0°)H1': 1.6}.

    Las claves quedan como clave_hipotesis() (sin espacios). PP = Peso propio.
    """
    texto = nombre.replace(" ", "")
    patron = re.compile(r"([+-]?\d+(?:\.\d+)?)·(.+?)(?=[+-]\d+(?:\.\d+)?·|$)")
    factores: dict[str, float] = {}
    pos = 0
    for m in patron.finditer(texto):
        if m.start() != pos:
            break
        f, hip = float(m.group(1)), m.group(2)
        factores[hip] = factores.get(hip, 0.0) + f
        pos = m.end()
    if pos != len(texto) or not factores:
        raise ValueError(f"No se entiende la combinación de CYPE '{nombre}'")
    return factores
