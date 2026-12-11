"""Lectura del IFC4 que exporta CYPE 3D (BIMserver.center > Compartir).

Usa el lector propio `ifc_step` (Python puro), para que el mismo código corra
en el escritorio y en la interfaz web (Pyodide).

Lo que se toma del IFC (muestra Galpón Diego, CYPE 3D 2027.a):
- piezas IfcBeam / IfcColumn / IfcMember, con nombre "Pieza (N2/N4) (IPN 220)":
  los nudos extremos salen del nombre y permiten cruzar con las barras del CSV;
- perfil: IfcIShapeProfileDef, IfcCShapeProfileDef, IfcRectangleProfileDef,
  IfcCircleProfileDef o IfcArbitraryClosedProfileDef (columnas de hormigón);
- material: IfcMaterial ("F-24", "H-20") con su categoría ("Acero laminado", "Hormigón");
- método de fabricación (set_SteelSectionCharacteristics.FabricationMethod).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from ...modelo import Material, Procedencia, Seccion, TipoMaterial
from ..ifc_step import ArchivoIfc

PATRON_PIEZA = re.compile(r"^\s*Pieza\s*\(\s*([^)/]+?)\s*/\s*([^)]+?)\s*\)\s*(?:\((.*)\))?\s*$")

ORIGEN = "CYPE 3D IFC"


@dataclass
class PiezaIfc:
    nombre: str
    nudo_i: str
    nudo_f: str
    tipo_ifc: str
    guid: str
    seccion: Optional[Seccion]
    material: Optional[Material]
    procedencia: Procedencia
    longitud: Optional[float] = None


@dataclass
class ResultadoIfc:
    piezas: list[PiezaIfc] = field(default_factory=list)
    programa: Optional[str] = None
    avisos: list[str] = field(default_factory=list)


# Catálogo mínimo de aceros por designación (Fy, Fu en MPa). Solo lo
# confirmado; cualquier otro acero queda sin Fy y se completa en la planilla.
# TODO: contrastar con CIRSOC 301-2018 y ampliar (F-26, F-36, ADN 420...).
ACEROS = {
    "F-24": (235.0, 370.0),
}


def material_desde_ifc(nombre: str, categoria: Optional[str], ref: Procedencia) -> Material:
    cat = (categoria or "").lower()
    nombre_n = nombre.strip().upper().replace(" ", "")
    if "horm" in cat or nombre_n.startswith("H-"):
        fc = None
        m = re.match(r"^H-?(\d+)", nombre_n)
        if m:
            fc = float(m.group(1))
        return Material(nombre=nombre, tipo=TipoMaterial.hormigon, fc=fc, procedencia=ref)
    if "acero" in cat or nombre_n in ACEROS:
        fy, fu = ACEROS.get(nombre_n, (None, None))
        if fy is not None:
            ref = ref.model_copy(update={"referencia": f"{ref.referencia}; Fy/Fu de catálogo interno"})
        return Material(nombre=nombre, tipo=TipoMaterial.acero, fy=fy, fu=fu, E=200000.0, procedencia=ref)
    if "mamp" in cat or "ladrillo" in cat or "bloque" in cat:
        return Material(nombre=nombre, tipo=TipoMaterial.mamposteria, procedencia=ref)
    return Material(nombre=nombre, procedencia=ref)


def _seccion_desde_perfil(perfil, nombre: str, fabricacion: Optional[str], escala: float, ref: Procedencia) -> Seccion:
    s = Seccion(nombre=nombre, fabricacion=fabricacion, procedencia=ref)
    tipo = perfil.is_a()
    if tipo == "IfcIShapeProfileDef":
        s.forma = "I"
        s.dimensiones = {
            "b": perfil.OverallWidth * escala,
            "h": perfil.OverallDepth * escala,
            "tw": perfil.WebThickness * escala,
            "tf": perfil.FlangeThickness * escala,
        }
        if perfil.FilletRadius:
            s.dimensiones["r"] = perfil.FilletRadius * escala
    elif tipo == "IfcCShapeProfileDef":
        s.forma = "C"
        s.dimensiones = {
            "h": perfil.Depth * escala,
            "b": perfil.Width * escala,
            "t": perfil.WallThickness * escala,
            "c": perfil.Girth * escala,  # labio rigidizador
        }
    elif tipo == "IfcRectangleProfileDef":
        s.forma = "rectangular"
        b, h = perfil.XDim * escala, perfil.YDim * escala
        s.dimensiones = {"b": b, "h": h}
        _props_rectangulo(s, b, h)
    elif tipo == "IfcCircleProfileDef":
        s.forma = "circular"
        d = 2 * perfil.Radius * escala
        s.dimensiones = {"d": d}
        s.A = math.pi * d**2 / 4
        s.Iy = s.Iz = math.pi * d**4 / 64
        s.J = math.pi * d**4 / 32
    elif tipo == "IfcArbitraryClosedProfileDef":
        pts = _puntos_poligono(perfil.OuterCurve, escala)
        b, h = _rectangulo(pts)
        if b is not None:
            s.forma = "rectangular"
            s.dimensiones = {"b": b, "h": h}
            _props_rectangulo(s, b, h)
        else:
            s.forma = "poligonal"
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            s.dimensiones = {"b": max(xs) - min(xs), "h": max(ys) - min(ys)}  # caja envolvente
    else:
        s.forma = tipo
    return s


def _props_rectangulo(s: Seccion, b: float, h: float) -> None:
    """b = dimensión según el eje local y del perfil, h = según z."""
    s.A = b * h
    s.Iy = b * h**3 / 12
    s.Iz = h * b**3 / 12
    a, c = max(b, h), min(b, h)
    s.J = a * c**3 * (1 / 3 - 0.21 * c / a * (1 - c**4 / (12 * a**4)))


def _puntos_poligono(curva, escala: float) -> list[tuple[float, float]]:
    if curva.is_a("IfcPolyline"):
        pts = [tuple(c * escala for c in p.Coordinates) for p in curva.Points]
    elif curva.is_a("IfcIndexedPolyCurve"):
        pts = [tuple(c * escala for c in p) for p in curva.Points.CoordList]
    else:
        return []
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts = pts[:-1]
    return pts


def _rectangulo(pts: list[tuple[float, float]]) -> tuple[Optional[float], Optional[float]]:
    """Si el polígono es un rectángulo alineado con los ejes, devuelve (b, h)."""
    if len(pts) != 4:
        return None, None
    xs = sorted({round(p[0], 6) for p in pts})
    ys = sorted({round(p[1], 6) for p in pts})
    if len(xs) == 2 and len(ys) == 2:
        return xs[1] - xs[0], ys[1] - ys[0]
    return None, None


def _fabricacion(f: ArchivoIfc, elemento, categoria: Optional[str]) -> Optional[str]:
    psets = f.psets(elemento)
    metodo = psets.get("set_SteelSectionCharacteristics", {}).get("FabricationMethod")
    if isinstance(metodo, (list, tuple)):
        metodo = metodo[0] if metodo else None
    if metodo:
        return {"LAMINATEDHOTROLLED": "laminado", "COLDFORMED": "conformado"}.get(str(metodo), str(metodo).lower())
    if categoria and "horm" in categoria.lower():
        return "hormigon"
    return None


def leer_ifc(ruta: str | Path) -> ResultadoIfc:
    ruta = Path(ruta)
    f = ArchivoIfc.abrir(ruta)
    escala = f.escala_longitud()  # unidades de longitud del archivo -> m
    res = ResultadoIfc()
    apps = f.by_type("IfcApplication")
    if apps:
        res.programa = f"{apps[0].ApplicationFullName} {apps[0].Version}"

    elementos = sorted(
        (e for t in ("IfcBeam", "IfcColumn", "IfcMember") for e in f.by_type(t)), key=lambda e: e.id()
    )
    for e in elementos:
        ref = Procedencia(origen=ORIGEN, archivo=str(ruta), referencia=f"#{e.id()} {e.is_a()}")
        m = PATRON_PIEZA.match(e.Name or "")
        if not m:
            res.avisos.append(f"IFC #{e.id()}: nombre '{e.Name}' sin el formato 'Pieza (Ni/Nj)'; se ignora")
            continue
        nudo_i, nudo_f, nombre_perfil = m.group(1), m.group(2), m.group(3)

        mat_ifc = f.material(e)
        material = None
        categoria = None
        if mat_ifc is not None and mat_ifc.is_a("IfcMaterial"):
            categoria = mat_ifc.Category
            material = material_desde_ifc(mat_ifc.Name, categoria, ref)
        else:
            res.avisos.append(f"IFC {e.Name}: sin material asignado")

        seccion = None
        perfil = _perfil(e)
        if perfil is not None:
            nombre_sec = nombre_perfil or perfil.ProfileName or ""
            fabric = _fabricacion(f, e, categoria)
            seccion = _seccion_desde_perfil(perfil, nombre_sec, fabric, escala, ref)
            if not seccion.nombre and seccion.forma == "rectangular":
                b, h = seccion.dimensiones["b"], seccion.dimensiones["h"]
                seccion.nombre = f"{b * 100:g}x{h * 100:g}"  # cm, como lo nombra CYPE en hormigón
        else:
            res.avisos.append(f"IFC {e.Name}: no se encontró el perfil extruido")

        longitud = None
        q = f.psets(e)
        for pset in q.values():
            if "Length" in pset and isinstance(pset["Length"], (int, float)):
                longitud = pset["Length"] * escala

        res.piezas.append(
            PiezaIfc(
                nombre=f"{nudo_i}/{nudo_f}",
                nudo_i=nudo_i,
                nudo_f=nudo_f,
                tipo_ifc=e.is_a(),
                guid=e.GlobalId,
                seccion=seccion,
                material=material,
                procedencia=ref,
                longitud=longitud,
            )
        )
    return res


def _perfil(elemento):
    if not elemento.Representation:
        return None
    for rep in elemento.Representation.Representations:
        for item in rep.Items:
            while item.is_a("IfcMappedItem"):
                item = item.MappingSource.MappedRepresentation.Items[0]
            if item.is_a("IfcExtrudedAreaSolid"):
                return item.SweptArea
    return None
