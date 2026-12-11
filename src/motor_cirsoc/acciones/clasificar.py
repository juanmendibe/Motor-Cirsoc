"""Tipo de acción por defecto según el nombre de la hipótesis en CYPE.

Es solo una propuesta: la planilla de parámetros manda. Cada propuesta deja un
aviso para que el usuario la confirme.
"""

from __future__ import annotations

import re

from ..modelo import TipoAccion

REGLAS: list[tuple[str, TipoAccion]] = [
    (r"^(peso\s*propio|pp)$", TipoAccion.D),
    (r"^(cargas?\s*muertas?|cm|permanentes?|g\d*)$", TipoAccion.D),
    (r"^(sobrecarga\s*(de)?\s*cubierta|lr\d*|qc\d*)$", TipoAccion.Lr),
    (r"^(q|sobrecarga.*|sc|l)\s*\d*\s*[a-z]?$", TipoAccion.L),
    (r"^(nieve|n|s)\s*\d*$", TipoAccion.S),
    (r"^(lluvia|r)\s*\d*$", TipoAccion.R),
    (r"^v\s*(\(|\d|$)", TipoAccion.W),
    (r"^viento", TipoAccion.W),
    (r"^(sismo|e|s[xy])\b", TipoAccion.E),
]


def tipo_por_nombre(nombre: str) -> TipoAccion:
    n = nombre.strip().lower()
    for patron, tipo in REGLAS:
        if re.search(patron, n):
            return tipo
    return TipoAccion.DESCONOCIDA


def es_viento_generador_cype(nombre: str) -> bool:
    """Hipótesis del generador de viento de CYPE: 'V(0°) H1', 'V(90°) H3'..."""
    return re.match(r"^\s*V\s*\(\s*\d+\s*°\s*\)\s*H\d+\s*$", nombre) is not None
