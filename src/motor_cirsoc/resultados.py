"""Envolventes de esfuerzos por barra y por pieza sobre las combinaciones del modelo.

Superpone hipótesis con los factores de cada combinación (análisis lineal de
1er orden, igual que Modelo.esfuerzos_combinados) pero con listas de floats,
para que recorrer cientos de combinaciones sea rápido también en el navegador.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Iterable, Optional

from .modelo import ESFUERZOS, Modelo


@dataclass
class Extremo:
    valor: float
    combinacion: str
    barra: str
    posicion: float  # m desde el nudo inicial de la barra


@dataclass
class Envolvente:
    """max y min de cada esfuerzo, con la combinación y la ubicación donde ocurren."""

    maximos: dict[str, Extremo]
    minimos: dict[str, Extremo]

    def como_dict(self) -> dict:
        return {
            "max": {k: asdict(v) for k, v in self.maximos.items()},
            "min": {k: asdict(v) for k, v in self.minimos.items()},
        }


def _matriz(modelo: Modelo, barra: str) -> tuple[list[float], dict[str, list[tuple[float, ...]]]]:
    por_hip = modelo.esfuerzos.get(barra, {})
    posiciones: list[float] = []
    filas: dict[str, list[tuple[float, ...]]] = {}
    for hip, eb in por_hip.items():
        if not posiciones:
            posiciones = [e.posicion for e in eb.estaciones]
        filas[hip] = [tuple(getattr(e, k) for k in ESFUERZOS) for e in eb.estaciones]
    return posiciones, filas


def envolvente_barras(modelo: Modelo, combinaciones: Optional[Iterable[str]] = None) -> dict[str, Envolvente]:
    nombres = list(combinaciones) if combinaciones is not None else list(modelo.combinaciones)
    out: dict[str, Envolvente] = {}
    for barra in modelo.esfuerzos:
        posiciones, filas = _matriz(modelo, barra)
        if not posiciones:
            continue
        maximos: dict[str, Extremo] = {}
        minimos: dict[str, Extremo] = {}
        for c in nombres:
            factores = modelo.combinaciones[c].factores
            suma = [[0.0] * len(ESFUERZOS) for _ in posiciones]
            for hip, f in factores.items():
                if f == 0:
                    continue
                fila = filas.get(hip)
                if fila is None:
                    raise KeyError(f"La barra {barra} no tiene esfuerzos para la hipótesis '{hip}'")
                for i, valores in enumerate(fila):
                    s = suma[i]
                    for k, v in enumerate(valores):
                        s[k] += f * v
            for i, s in enumerate(suma):
                for k, nombre in enumerate(ESFUERZOS):
                    v = s[k]
                    if nombre not in maximos or v > maximos[nombre].valor:
                        maximos[nombre] = Extremo(v, c, barra, posiciones[i])
                    if nombre not in minimos or v < minimos[nombre].valor:
                        minimos[nombre] = Extremo(v, c, barra, posiciones[i])
        out[barra] = Envolvente(maximos, minimos)
    return out


def envolvente_piezas(modelo: Modelo, por_barra: Optional[dict[str, Envolvente]] = None) -> dict[str, Envolvente]:
    """Agrupa las envolventes de las barras de cada pieza."""
    por_barra = por_barra if por_barra is not None else envolvente_barras(modelo)
    out: dict[str, Envolvente] = {}
    for p in modelo.piezas.values():
        maximos: dict[str, Extremo] = {}
        minimos: dict[str, Extremo] = {}
        for b in p.barras:
            env = por_barra.get(b)
            if env is None:
                continue
            for k, e in env.maximos.items():
                if k not in maximos or e.valor > maximos[k].valor:
                    maximos[k] = e
            for k, e in env.minimos.items():
                if k not in minimos or e.valor < minimos[k].valor:
                    minimos[k] = e
        if maximos:
            out[p.nombre] = Envolvente(maximos, minimos)
    return out
