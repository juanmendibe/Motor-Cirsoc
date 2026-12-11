"""Importador de CYPE 3D: IFC (piezas, perfiles, materiales) + CSV de esfuerzos por hipótesis.

Uso:
    modelo = importar_cype3d(carpeta_csv, ruta_ifc)

Cruce IFC ↔ CSV: las piezas IFC se llaman "Pieza (Ni/Nj) (perfil)" y las
barras CSV "Ni/Nj". Una pieza puede abarcar varias barras (p.ej. la correa
"Pieza (N2/N10)" son las barras N2/N6 y N6/N10): se asignan a la pieza todas
las barras cuyos dos nudos caen sobre el segmento Ni–Nj (con la geometría de
"Nudos - Geometría.csv").
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Optional

from ...acciones.clasificar import es_viento_generador_cype, tipo_por_nombre
from ...modelo import (
    Barra,
    EsfuerzosBarra,
    Estacion,
    Hipotesis,
    Modelo,
    Nudo,
    Pieza,
    Procedencia,
    Reaccion,
    TipoAccion,
)
from . import csv_cype
from .ifc_cype import leer_ifc

ORIGEN_CSV = "CYPE 3D CSV"

ARCHIVOS = {
    "hipotesis": "Barras - Hipótesis.csv",
    "combinaciones": "Barras - Combinaciones.csv",
    "nudos": "Nudos - Geometría.csv",
    "reacciones": "Nudos - Reacciones (Hipótesis).csv",
}


def _buscar(carpeta: Path, nombre: str) -> Optional[Path]:
    """Busca el archivo ignorando tildes y mayúsculas (Windows/OneDrive a veces los altera)."""
    objetivo = csv_cype.normalizar(nombre)
    for p in carpeta.iterdir():
        if csv_cype.normalizar(p.name) == objetivo:
            return p
    return None


def importar_cype3d(carpeta_csv: str | Path, ruta_ifc: str | Path | None = None, nombre: str = "") -> Modelo:
    carpeta = Path(carpeta_csv)
    modelo = Modelo(nombre=nombre or carpeta.name, programa_origen="CYPE 3D")

    ruta_hip = _buscar(carpeta, ARCHIVOS["hipotesis"])
    if ruta_hip is None:
        raise FileNotFoundError(f"Falta '{ARCHIVOS['hipotesis']}' en {carpeta}")

    ruta_nudos = _buscar(carpeta, ARCHIVOS["nudos"])
    if ruta_nudos:
        _leer_nudos(modelo, ruta_nudos)
    else:
        modelo.avisos.append(f"Falta '{ARCHIVOS['nudos']}': no se calculan longitudes ni se cruzan piezas de varias barras")

    _leer_esfuerzos_hipotesis(modelo, ruta_hip)

    ruta_reac = _buscar(carpeta, ARCHIVOS["reacciones"])
    if ruta_reac:
        _leer_reacciones(modelo, ruta_reac)

    if ruta_ifc:
        _incorporar_ifc(modelo, Path(ruta_ifc))
    else:
        modelo.avisos.append("Sin IFC: las barras quedan sin sección ni material")

    _avisos_generales(modelo)
    return modelo


# --- lectura -----------------------------------------------------------------


def _leer_nudos(modelo: Modelo, ruta: Path) -> None:
    for nro, f in csv_cype.filas(ruta):
        nombre = str(f["referencia"])
        modelo.nudos[nombre] = Nudo(
            nombre=nombre,
            x=f["x"],
            y=f["y"],
            z=f["z"],
            procedencia=Procedencia(origen=ORIGEN_CSV, archivo=str(ruta), referencia=f"línea {nro}"),
        )


def _leer_esfuerzos_hipotesis(modelo: Modelo, ruta: Path) -> None:
    primera_linea: dict[tuple[str, str], int] = {}
    tablas: dict[tuple[str, str], list[Estacion]] = {}
    for nro, f in csv_cype.filas(ruta):
        barra = str(f["barra"])
        hip = str(f["hipotesis"])
        clave = (barra, hip)
        primera_linea.setdefault(clave, nro)
        tablas.setdefault(clave, []).append(
            Estacion(posicion=f["posicion"], N=f["n"], Vy=f["vy"], Vz=f["vz"], Mt=f["mt"], My=f["my"], Mz=f["mz"])
        )
        if hip not in modelo.hipotesis:
            modelo.hipotesis[hip] = Hipotesis(
                nombre=hip,
                tipo=tipo_por_nombre(hip),
                procedencia=Procedencia(origen=ORIGEN_CSV, archivo=str(ruta), referencia=f"línea {nro}"),
            )
        if barra not in modelo.barras:
            ni, _, nf = barra.partition("/")
            modelo.barras[barra] = Barra(
                nombre=barra,
                nudo_i=ni,
                nudo_f=nf,
                longitud=_distancia(modelo, ni, nf),
                procedencia=Procedencia(origen=ORIGEN_CSV, archivo=str(ruta), referencia=f"línea {nro}"),
            )

    for (barra, hip), estaciones in tablas.items():
        modelo.esfuerzos.setdefault(barra, {})[hip] = EsfuerzosBarra(
            barra=barra,
            caso=hip,
            estaciones=estaciones,
            procedencia=Procedencia(
                origen=ORIGEN_CSV, archivo=str(ruta), referencia=f"línea {primera_linea[(barra, hip)]}"
            ),
        )

    for b in modelo.barras.values():
        if b.longitud is None:
            ult = next(iter(modelo.esfuerzos[b.nombre].values())).estaciones[-1]
            b.longitud = ult.posicion

    desconocidas = [h.nombre for h in modelo.hipotesis.values() if h.tipo == TipoAccion.DESCONOCIDA]
    if desconocidas:
        modelo.avisos.append(
            "Hipótesis sin tipo de acción reconocible (asignarlo en la planilla): " + ", ".join(desconocidas)
        )
    resumen: dict[str, list[str]] = {}
    for h in modelo.hipotesis.values():
        if h.tipo != TipoAccion.DESCONOCIDA:
            resumen.setdefault(h.tipo.value, []).append(h.nombre)
    if resumen:
        partes = [
            f"{t}: {', '.join(n) if len(n) <= 3 else f'{len(n)} hipótesis ({n[0]} … {n[-1]})'}"
            for t, n in resumen.items()
        ]
        modelo.avisos.append(
            "Tipos de acción asignados por el nombre de la hipótesis, confirmar en la planilla: " + "; ".join(partes)
        )


def _leer_reacciones(modelo: Modelo, ruta: Path) -> None:
    for nro, f in csv_cype.filas(ruta):
        nudo = str(f["referencia"])
        caso = str(f["descripcion"])
        modelo.reacciones.setdefault(nudo, {})[caso] = Reaccion(
            nudo=nudo,
            caso=caso,
            Rx=f["rx"],
            Ry=f["ry"],
            Rz=f["rz"],
            Mx=f["mx"],
            My=f["my"],
            Mz=f["mz"],
            procedencia=Procedencia(origen=ORIGEN_CSV, archivo=str(ruta), referencia=f"línea {nro}"),
        )


# --- IFC y cruce ---------------------------------------------------------------


def _incorporar_ifc(modelo: Modelo, ruta: Path) -> None:
    res = leer_ifc(ruta)
    modelo.avisos.extend(res.avisos)
    if res.programa:
        modelo.programa_origen = res.programa

    asignadas: dict[str, str] = {}
    for p in res.piezas:
        if p.material:
            modelo.materiales.setdefault(p.material.nombre, p.material)
        if p.seccion:
            modelo.secciones.setdefault(p.seccion.nombre, p.seccion)
        barras = _barras_de_pieza(modelo, p.nudo_i, p.nudo_f)
        if not barras:
            modelo.avisos.append(f"Pieza IFC {p.nombre}: no se encontró ninguna barra en los CSV")
        for b in barras:
            if b in asignadas:
                modelo.avisos.append(f"Barra {b} pertenece a dos piezas IFC ({asignadas[b]} y {p.nombre})")
            asignadas[b] = p.nombre
            modelo.barras[b].pieza = p.nombre
        modelo.piezas[p.nombre] = Pieza(
            nombre=p.nombre,
            nudos=_nudos_ordenados(modelo, p.nudo_i, p.nudo_f, barras),
            seccion=p.seccion.nombre if p.seccion else None,
            material=p.material.nombre if p.material else None,
            barras=barras,
            guid_ifc=p.guid,
            tipo_ifc=p.tipo_ifc,
            procedencia=p.procedencia,
        )

    sin_pieza = [b for b in modelo.barras if b not in asignadas]
    if sin_pieza:
        modelo.avisos.append("Barras sin pieza IFC (sin sección ni material): " + ", ".join(sin_pieza))


def _coords(modelo: Modelo, nudo: str) -> Optional[tuple[float, float, float]]:
    n = modelo.nudos.get(nudo)
    if n is None or n.x is None:
        return None
    return (n.x, n.y, n.z)


def _distancia(modelo: Modelo, a: str, b: str) -> Optional[float]:
    pa, pb = _coords(modelo, a), _coords(modelo, b)
    if pa is None or pb is None:
        return None
    return math.dist(pa, pb)


def _sobre_segmento(p, a, b, tol: float = 1e-3) -> Optional[float]:
    """Parámetro t∈[0,1] de p sobre el segmento a–b, o None si no está sobre él."""
    ab = [b[i] - a[i] for i in range(3)]
    ap = [p[i] - a[i] for i in range(3)]
    L2 = sum(c * c for c in ab)
    if L2 == 0:
        return None
    t = sum(ap[i] * ab[i] for i in range(3)) / L2
    if t < -tol or t > 1 + tol:
        return None
    dist = math.dist(p, [a[i] + t * ab[i] for i in range(3)])
    return t if dist <= tol else None


def _barras_de_pieza(modelo: Modelo, ni: str, nf: str) -> list[str]:
    directa = f"{ni}/{nf}"
    pa, pb = _coords(modelo, ni), _coords(modelo, nf)
    if pa is None or pb is None:
        if directa in modelo.barras:
            return [directa]
        inversa = f"{nf}/{ni}"
        return [inversa] if inversa in modelo.barras else []
    candidatas = []
    for b in modelo.barras.values():
        p1, p2 = _coords(modelo, b.nudo_i), _coords(modelo, b.nudo_f)
        if p1 is None or p2 is None:
            continue
        t1, t2 = _sobre_segmento(p1, pa, pb), _sobre_segmento(p2, pa, pb)
        if t1 is not None and t2 is not None:
            candidatas.append((min(t1, t2), b.nombre))
    return [n for _, n in sorted(candidatas)]


def _nudos_ordenados(modelo: Modelo, ni: str, nf: str, barras: list[str]) -> list[str]:
    nudos = [ni]
    for b in barras:
        for n in (modelo.barras[b].nudo_i, modelo.barras[b].nudo_f):
            if n not in nudos and n != nf:
                nudos.append(n)
    nudos.append(nf)
    pa, pb = _coords(modelo, ni), _coords(modelo, nf)
    if pa and pb:
        nudos.sort(key=lambda n: _sobre_segmento(_coords(modelo, n), pa, pb) or 0.0)
    return nudos


# --- controles -----------------------------------------------------------------


def _avisos_generales(modelo: Modelo) -> None:
    viento_cype = [h for h in modelo.hipotesis if es_viento_generador_cype(h)]
    if viento_cype:
        modelo.avisos.append(
            f"{len(viento_cype)} hipótesis de viento del generador de CYPE (102-2005, nivel de servicio). "
            "Con 1,0W de 101-2025 quedarían subestimadas: indicar 'servicio' en la planilla "
            "(usa 1,6W / 0,8W) o reemplazarlas por cargas de 102-2025"
        )
    solo_traccion = []
    for barra, por_hip in modelo.esfuerzos.items():
        valores = [e.N for eb in por_hip.values() for e in eb.estaciones]
        if valores and min(valores) >= 0 and max(valores) > 0:
            solo_traccion.append(barra)
    if solo_traccion:
        modelo.avisos.append(
            "Barras que nunca se comprimen en ninguna hipótesis (probablemente 'solo tracción' en CYPE): "
            + ", ".join(sorted(solo_traccion))
            + ". El cálculo es no lineal y la superposición de hipótesis es aproximada; "
            "comparar con las combinaciones de CYPE (comando comparar-cype)"
        )
