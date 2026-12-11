"""Control: superponer hipótesis y comparar con las combinaciones que calculó CYPE.

Sirve para confirmar que el análisis de CYPE es lineal (1er orden, sin barras
"solo tracción" activas) y que el importador leyó bien signos y unidades. Si
las diferencias son grandes, hay que importar las combinaciones de CYPE en vez
de superponer.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from ...modelo import ESFUERZOS, Modelo
from . import csv_cype

# CYPE redondea los esfuerzos a 3 decimales (kN) y los momentos a 2 (kN·m)
REDONDEO = {"N": 0.0005, "Vy": 0.0005, "Vz": 0.0005, "Mt": 0.005, "My": 0.005, "Mz": 0.005}


@dataclass
class Diferencia:
    barra: str
    combinacion: str
    posicion: float
    esfuerzo: str
    superpuesto: float
    cype: float

    @property
    def abs(self) -> float:
        return abs(self.superpuesto - self.cype)


@dataclass
class ResultadoComparacion:
    valores: int = 0
    fuera_de_redondeo: int = 0
    maxima: Diferencia | None = None
    por_barra: dict[str, float] = field(default_factory=dict)  # máxima diferencia (más allá del redondeo)
    combinaciones_cype: set[str] = field(default_factory=set)
    no_interpretadas: list[str] = field(default_factory=list)


def _mapa_hipotesis(modelo: Modelo) -> dict[str, str]:
    mapa = {csv_cype.clave_hipotesis(h): h for h in modelo.hipotesis}
    if "Pesopropio" in mapa:
        mapa.setdefault("PP", mapa["Pesopropio"])
    return mapa


def factores_de_nombre(modelo: Modelo, nombre: str) -> dict[str, float]:
    """Traduce el nombre de una combinación de CYPE a {hipótesis del modelo: factor}."""
    mapa = _mapa_hipotesis(modelo)
    factores = {}
    for clave, f in csv_cype.parsear_nombre_combinacion(nombre).items():
        if clave not in mapa:
            raise KeyError(f"La combinación '{nombre}' usa '{clave}', que no está entre las hipótesis")
        factores[mapa[clave]] = factores.get(mapa[clave], 0.0) + f
    return factores


def comparar_con_cype(modelo: Modelo, ruta_combinaciones: str | Path, tolerancia: float = 0.002) -> ResultadoComparacion:
    """Compara cada valor del CSV de combinaciones de CYPE con la superposición de hipótesis.

    Una diferencia cuenta como "fuera de redondeo" si supera el redondeo de CYPE
    (en cada hipótesis por su |factor| y en la combinación) más `tolerancia`.
    """
    res = ResultadoComparacion()
    cache: dict[tuple[str, str], list] = {}
    contador: dict[tuple[str, str], int] = {}
    for _, f in csv_cype.filas(ruta_combinaciones):
        barra, nombre = str(f["barra"]), str(f["combinacion"])
        res.combinaciones_cype.add(nombre)
        clave = (barra, nombre)
        if clave not in cache:
            try:
                factores = factores_de_nombre(modelo, nombre)
            except (KeyError, ValueError) as e:
                if nombre not in res.no_interpretadas:
                    res.no_interpretadas.append(f"{nombre}: {e}")
                cache[clave] = []
                continue
            suma = sum(abs(v) for v in factores.values())
            cache[clave] = [modelo.esfuerzos_combinados(barra, factores), suma]
            contador[clave] = 0
        if not cache[clave]:
            continue
        estaciones, suma = cache[clave]
        i = contador[clave]
        contador[clave] += 1
        est = estaciones[i]
        if abs(est.posicion - f["posicion"]) > 1e-3:
            raise ValueError(f"{barra} / {nombre}: posiciones distintas entre hipótesis y combinaciones")
        for e in ESFUERZOS:
            d = Diferencia(barra, nombre, est.posicion, e, getattr(est, e), f[e.lower()])
            res.valores += 1
            exceso = d.abs - REDONDEO[e] * (suma + 1)
            if exceso > tolerancia:
                res.fuera_de_redondeo += 1
                res.por_barra[barra] = max(res.por_barra.get(barra, 0.0), exceso)
                if res.maxima is None or d.abs > res.maxima.abs:
                    res.maxima = d
    return res
