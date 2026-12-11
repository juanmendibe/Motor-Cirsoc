"""Combinaciones de estados límite últimos, CIRSOC 101-2025 art. 2.3.2.

Fórmulas (W de 102-2025, ya a nivel último):

  (1) 1,4D
  (2) 1,2D + 1,6L + 0,5(Lr ó S ó R)
  (3) 1,2D + 1,6(Lr ó S ó R) + (f1·L ó 0,5W)
  (4) 1,2D + 1,0W + f1·L + 0,5(Lr ó S ó R)
  (5) 1,2D + 1,0E + f1·L + 0,2S
  (6) 0,9D + 1,0W
  (7) 0,9D + 1,0E

f1 = 0,5 salvo estacionamientos, lugares de reunión pública y L > 5 kN/m²,
donde vale 1,0. Decisión del proyecto (11/12/2026): 1,0W en todos los
materiales.

Reglas de generación:
- Todas las hipótesis D actúan siempre juntas.
- Las acciones variables acompañantes pueden faltar: se generan las variantes
  con y sin cada término, porque la ausencia de una carga variable puede ser
  la condición más desfavorable. La acción principal de cada fórmula (Lr/S/R
  en la 3, W en la 4, E en la 5 y la 7) es obligatoria; sin ella la fórmula
  repetiría otra.
- Si las hipótesis W están a nivel de servicio (generador de viento de CYPE,
  102-2005) se usan 1,6W y 0,8W en lugar de 1,0W y 0,5W.
- Dentro de un mismo tipo, las hipótesis "concomitantes" actúan juntas y las
  "excluyentes" de a una (por defecto W y E son excluyentes, porque son
  direcciones distintas; las demás, concomitantes).
- Sismo con ±: E entra con +1,0 y −1,0.
- Viento y sismo nunca juntos.
- Se omite 1,2D sola: al ser lineal, queda entre 0,9D y 1,4D.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import product
from typing import Iterable, Optional

from ..modelo import Combinacion, Hipotesis, Procedencia, TipoAccion

REGLAMENTO = "CIRSOC 101-2025 art. 2.3.2"

EXCLUYENTES_POR_DEFECTO = {TipoAccion.W, TipoAccion.E}


@dataclass(frozen=True)
class Termino:
    tipos: tuple[TipoAccion, ...]  # alternativas "ó"
    factor: float
    opcional: bool = True


@dataclass(frozen=True)
class Formula:
    numero: int
    factor_D: float
    terminos: tuple[Termino, ...]


def formulas(f1: float = 0.5, viento_servicio: bool = False) -> list[Formula]:
    """viento_servicio=True: las hipótesis W están a nivel de servicio (p.ej.
    generador de CYPE con 102-2005) y se usan 1,6W y 0,8W en lugar de 1,0W y 0,5W."""
    T = TipoAccion
    LrSR = (T.Lr, T.S, T.R)
    w1, w05 = (1.6, 0.8) if viento_servicio else (1.0, 0.5)
    return [
        Formula(1, 1.4, ()),
        Formula(2, 1.2, (Termino((T.L,), 1.6), Termino(LrSR, 0.5))),
        # (3): "f1·L ó 0,5W" se resuelve como dos términos excluyentes
        Formula(3, 1.2, (Termino(LrSR, 1.6, opcional=False), Termino((T.L,), f1))),
        Formula(3, 1.2, (Termino(LrSR, 1.6, opcional=False), Termino((T.W,), w05))),
        Formula(4, 1.2, (Termino((T.W,), w1, opcional=False), Termino((T.L,), f1), Termino(LrSR, 0.5))),
        Formula(5, 1.2, (Termino((T.E,), 1.0, opcional=False), Termino((T.L,), f1), Termino((T.S,), 0.2))),
        Formula(6, 0.9, (Termino((T.W,), w1),)),
        Formula(7, 0.9, (Termino((T.E,), 1.0, opcional=False),)),
    ]


def _alternativas_por_tipo(
    hipotesis: Iterable[Hipotesis], excluyentes: set[TipoAccion]
) -> dict[TipoAccion, list[tuple[str, ...]]]:
    """Para cada tipo, la lista de 'estados' posibles: cada estado es un grupo de hipótesis que actúan juntas."""
    por_tipo: dict[TipoAccion, list[str]] = {}
    for h in hipotesis:
        por_tipo.setdefault(h.tipo, []).append(h.nombre)
    alt: dict[TipoAccion, list[tuple[str, ...]]] = {}
    for tipo, nombres in por_tipo.items():
        if tipo in excluyentes:
            alt[tipo] = [(n,) for n in nombres]
        else:
            alt[tipo] = [tuple(nombres)]
    return alt


def generar(
    hipotesis: Iterable[Hipotesis],
    f1: float = 0.5,
    excluyentes: Optional[set[TipoAccion]] = None,
    viento_servicio: bool = False,
) -> list[Combinacion]:
    hipotesis = list(hipotesis)
    desconocidas = [h.nombre for h in hipotesis if h.tipo == TipoAccion.DESCONOCIDA]
    if desconocidas:
        raise ValueError(
            "Hipótesis sin tipo de acción asignado (completar en la planilla de parámetros): "
            + ", ".join(desconocidas)
        )
    alt = _alternativas_por_tipo(hipotesis, excluyentes or EXCLUYENTES_POR_DEFECTO)
    nombres_D = [n for grupo in alt.get(TipoAccion.D, []) for n in grupo]
    if not nombres_D:
        raise ValueError("No hay hipótesis de cargas permanentes (D)")

    vistas: dict[tuple, Combinacion] = {}
    for fo in formulas(f1, viento_servicio):
        # opciones por término: None (ausente) o (tipo, grupo de hipótesis)
        opciones_por_termino = []
        for t in fo.terminos:
            ops: list = [None] if t.opcional else []
            for tipo in t.tipos:
                for grupo in alt.get(tipo, []):
                    ops.append((tipo, grupo))
            opciones_por_termino.append(ops)
        if any(not ops for ops in opciones_por_termino):
            continue  # falta la acción principal de esta fórmula

        for eleccion in product(*opciones_por_termino):
            # signos: E entra con + y −
            signos_E = [1.0]
            if any(e is not None and e[0] == TipoAccion.E for e in eleccion):
                signos_E = [1.0, -1.0]
            for sE in signos_E:
                factores: dict[str, float] = {n: fo.factor_D for n in nombres_D}
                partes = [f"{fo.factor_D:g}D"]
                for t, e in zip(fo.terminos, eleccion):
                    if e is None:
                        continue
                    tipo, grupo = e
                    f = t.factor * (sE if tipo == TipoAccion.E else 1.0)
                    for n in grupo:
                        factores[n] = factores.get(n, 0.0) + f
                    etiqueta = tipo.value if len(alt[tipo]) == 1 else grupo[0]
                    partes.append(f"{f:+g}·{etiqueta}")
                clave = tuple(sorted((k, round(v, 6)) for k, v in factores.items()))
                if clave in vistas:
                    continue
                if len(factores) == len(nombres_D) and fo.factor_D not in (1.4, 0.9):
                    continue  # 1,2D solo: queda entre 0,9D y 1,4D, nunca es determinante
                nombre = f"ELU{len(vistas) + 1:03d}"
                vistas[clave] = Combinacion(
                    nombre=nombre,
                    factores=factores,
                    regla=f"{REGLAMENTO} ({fo.numero}): " + " ".join(partes),
                    procedencia=Procedencia(origen="calculado", referencia=REGLAMENTO),
                )
    return list(vistas.values())
