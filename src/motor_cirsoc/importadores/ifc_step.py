"""Lector mínimo de archivos IFC (STEP, ISO 10303-21) en Python puro.

Reemplaza a ifcopenshell para lo poco que el importador necesita: piezas,
perfiles, materiales, conjuntos de propiedades y unidad de longitud. Al no
tener dependencias compiladas corre igual en el escritorio y en el navegador
(Pyodide), así la interfaz web usa exactamente el mismo código del motor.

Solo conoce los atributos de las entidades IFC4 que se leen (ATRIBUTOS); el
resto de las entidades se parsean pero sus atributos se acceden por posición.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Iterator, Optional

_ROOT = ["GlobalId", "OwnerHistory", "Name", "Description"]
_ELEMENTO = _ROOT + ["ObjectType", "ObjectPlacement", "Representation", "Tag", "PredefinedType"]
_PERFIL = ["ProfileType", "ProfileName", "Position"]

ATRIBUTOS: dict[str, list[str]] = {
    "IFCBEAM": _ELEMENTO,
    "IFCCOLUMN": _ELEMENTO,
    "IFCMEMBER": _ELEMENTO,
    "IFCPLATE": _ELEMENTO,
    "IFCSLAB": _ELEMENTO,
    "IFCWALL": _ELEMENTO,
    "IFCFOOTING": _ELEMENTO,
    "IFCAPPLICATION": ["ApplicationDeveloper", "Version", "ApplicationFullName", "ApplicationIdentifier"],
    "IFCPRODUCTDEFINITIONSHAPE": ["Name", "Description", "Representations"],
    "IFCSHAPEREPRESENTATION": ["ContextOfItems", "RepresentationIdentifier", "RepresentationType", "Items"],
    "IFCMAPPEDITEM": ["MappingSource", "MappingTarget"],
    "IFCREPRESENTATIONMAP": ["MappingOrigin", "MappedRepresentation"],
    "IFCEXTRUDEDAREASOLID": ["SweptArea", "Position", "ExtrudedDirection", "Depth"],
    "IFCISHAPEPROFILEDEF": _PERFIL
    + ["OverallWidth", "OverallDepth", "WebThickness", "FlangeThickness", "FilletRadius", "FlangeEdgeRadius", "FlangeSlope"],
    "IFCCSHAPEPROFILEDEF": _PERFIL + ["Depth", "Width", "WallThickness", "Girth", "InternalFilletRadius"],
    "IFCRECTANGLEPROFILEDEF": _PERFIL + ["XDim", "YDim"],
    "IFCRECTANGLEHOLLOWPROFILEDEF": _PERFIL + ["XDim", "YDim", "WallThickness", "InnerFilletRadius", "OuterFilletRadius"],
    "IFCCIRCLEPROFILEDEF": _PERFIL + ["Radius"],
    "IFCCIRCLEHOLLOWPROFILEDEF": _PERFIL + ["Radius", "WallThickness"],
    "IFCLSHAPEPROFILEDEF": _PERFIL + ["Depth", "Width", "Thickness", "FilletRadius", "EdgeRadius", "LegSlope"],
    "IFCARBITRARYCLOSEDPROFILEDEF": ["ProfileType", "ProfileName", "OuterCurve"],
    "IFCPOLYLINE": ["Points"],
    "IFCCARTESIANPOINT": ["Coordinates"],
    "IFCINDEXEDPOLYCURVE": ["Points", "Segments", "SelfIntersect"],
    "IFCCARTESIANPOINTLIST2D": ["CoordList", "TagList"],
    "IFCMATERIAL": ["Name", "Description", "Category"],
    "IFCRELASSOCIATESMATERIAL": _ROOT + ["RelatedObjects", "RelatingMaterial"],
    "IFCRELDEFINESBYPROPERTIES": _ROOT + ["RelatedObjects", "RelatingPropertyDefinition"],
    "IFCRELDEFINESBYTYPE": _ROOT + ["RelatedObjects", "RelatingType"],
    "IFCPROPERTYSET": _ROOT + ["HasProperties"],
    "IFCELEMENTQUANTITY": _ROOT + ["MethodOfMeasurement", "Quantities"],
    "IFCPROPERTYSINGLEVALUE": ["Name", "Description", "NominalValue", "Unit"],
    "IFCPROPERTYENUMERATEDVALUE": ["Name", "Description", "EnumerationValues", "EnumerationReference"],
    "IFCQUANTITYLENGTH": ["Name", "Description", "Unit", "LengthValue", "Formula"],
    "IFCQUANTITYAREA": ["Name", "Description", "Unit", "AreaValue", "Formula"],
    "IFCQUANTITYVOLUME": ["Name", "Description", "Unit", "VolumeValue", "Formula"],
    "IFCQUANTITYWEIGHT": ["Name", "Description", "Unit", "WeightValue", "Formula"],
    "IFCUNITASSIGNMENT": ["Units"],
    "IFCSIUNIT": ["Dimensions", "UnitType", "Prefix", "Name"],
    "IFCCONVERSIONBASEDUNIT": ["Dimensions", "UnitType", "Name", "ConversionFactor"],
    "IFCMEASUREWITHUNIT": ["ValueComponent", "UnitComponent"],
    "IFCPROJECT": _ROOT + ["ObjectType", "LongName", "Phase", "RepresentationContexts", "UnitsInContext"],
}

# Nombre "bonito" de cada tipo (lo que devuelve is_a()), como ifcopenshell.
_NOMBRES = {
    k: "Ifc" + n
    for k, n in {
        "IFCBEAM": "Beam", "IFCCOLUMN": "Column", "IFCMEMBER": "Member", "IFCPLATE": "Plate", "IFCSLAB": "Slab",
        "IFCWALL": "Wall", "IFCFOOTING": "Footing", "IFCAPPLICATION": "Application",
        "IFCPRODUCTDEFINITIONSHAPE": "ProductDefinitionShape", "IFCSHAPEREPRESENTATION": "ShapeRepresentation",
        "IFCMAPPEDITEM": "MappedItem", "IFCREPRESENTATIONMAP": "RepresentationMap",
        "IFCEXTRUDEDAREASOLID": "ExtrudedAreaSolid", "IFCISHAPEPROFILEDEF": "IShapeProfileDef",
        "IFCCSHAPEPROFILEDEF": "CShapeProfileDef", "IFCRECTANGLEPROFILEDEF": "RectangleProfileDef",
        "IFCRECTANGLEHOLLOWPROFILEDEF": "RectangleHollowProfileDef", "IFCCIRCLEPROFILEDEF": "CircleProfileDef",
        "IFCCIRCLEHOLLOWPROFILEDEF": "CircleHollowProfileDef", "IFCLSHAPEPROFILEDEF": "LShapeProfileDef",
        "IFCARBITRARYCLOSEDPROFILEDEF": "ArbitraryClosedProfileDef", "IFCPOLYLINE": "Polyline",
        "IFCCARTESIANPOINT": "CartesianPoint", "IFCINDEXEDPOLYCURVE": "IndexedPolyCurve",
        "IFCCARTESIANPOINTLIST2D": "CartesianPointList2D", "IFCMATERIAL": "Material",
        "IFCRELASSOCIATESMATERIAL": "RelAssociatesMaterial", "IFCRELDEFINESBYPROPERTIES": "RelDefinesByProperties",
        "IFCRELDEFINESBYTYPE": "RelDefinesByType", "IFCPROPERTYSET": "PropertySet",
        "IFCELEMENTQUANTITY": "ElementQuantity", "IFCPROPERTYSINGLEVALUE": "PropertySingleValue",
        "IFCPROPERTYENUMERATEDVALUE": "PropertyEnumeratedValue", "IFCQUANTITYLENGTH": "QuantityLength",
        "IFCQUANTITYAREA": "QuantityArea", "IFCQUANTITYVOLUME": "QuantityVolume", "IFCQUANTITYWEIGHT": "QuantityWeight",
        "IFCUNITASSIGNMENT": "UnitAssignment", "IFCSIUNIT": "SIUnit", "IFCCONVERSIONBASEDUNIT": "ConversionBasedUnit",
        "IFCMEASUREWITHUNIT": "MeasureWithUnit", "IFCPROJECT": "Project",
    }.items()
}

_PREFIJOS = {"EXA": 1e18, "PETA": 1e15, "TERA": 1e12, "GIGA": 1e9, "MEGA": 1e6, "KILO": 1e3, "HECTO": 1e2,
             "DECA": 1e1, "DECI": 1e-1, "CENTI": 1e-2, "MILLI": 1e-3, "MICRO": 1e-6, "NANO": 1e-9}


class Enum(str):
    """Valor enumerado STEP (.METRE.)."""


class Valor:
    """Valor tipado STEP, p.ej. IFCLABEL('x')."""

    __slots__ = ("tipo", "valor")

    def __init__(self, tipo: str, valor: Any):
        self.tipo, self.valor = tipo, valor


class Ref:
    __slots__ = ("id",)

    def __init__(self, i: int):
        self.id = i


class Entidad:
    __slots__ = ("_archivo", "_id", "_tipo", "_args")

    def __init__(self, archivo: "ArchivoIfc", i: int, tipo: str, args: list):
        self._archivo, self._id, self._tipo, self._args = archivo, i, tipo, args

    def id(self) -> int:
        return self._id

    def is_a(self, tipo: Optional[str] = None):
        if tipo is None:
            return _NOMBRES.get(self._tipo, self._tipo.title())
        return self._tipo == tipo.upper()

    def __getitem__(self, i: int):
        return self._archivo._resolver(self._args[i])

    def __getattr__(self, nombre: str):
        nombres = ATRIBUTOS.get(self._tipo)
        if nombres and nombre in nombres:
            i = nombres.index(nombre)
            return self._archivo._resolver(self._args[i]) if i < len(self._args) else None
        raise AttributeError(f"{self._tipo} no tiene el atributo '{nombre}' (o el lector no lo conoce)")

    def __repr__(self) -> str:
        return f"#{self._id}={self._tipo}"


# --- análisis léxico de STEP -----------------------------------------------

_RE_ENTIDAD = re.compile(r"#(\d+)\s*=\s*([A-Za-z0-9_]+)\s*\(", re.S)


def _decodificar(s: str) -> str:
    """Decodifica las secuencias de escape de cadenas STEP (\\X2\\...\\X0\\, \\X\\hh, \\S\\c)."""
    if "\\" not in s:
        return s

    def x2(m):
        h = m.group(1)
        return "".join(chr(int(h[i : i + 4], 16)) for i in range(0, len(h), 4))

    def x4(m):
        h = m.group(1)
        return "".join(chr(int(h[i : i + 8], 16)) for i in range(0, len(h), 8))

    s = re.sub(r"\\X2\\([0-9A-Fa-f]*)\\X0\\", x2, s)
    s = re.sub(r"\\X4\\([0-9A-Fa-f]*)\\X0\\", x4, s)
    s = re.sub(r"\\X\\([0-9A-Fa-f]{2})", lambda m: bytes([int(m.group(1), 16)]).decode("latin-1"), s)
    s = re.sub(r"\\S\\(.)", lambda m: chr(ord(m.group(1)) + 128), s)
    return s.replace("\\\\", "\\")


def _parsear_args(texto: str, i: int) -> tuple[list, int]:
    """Parsea una lista entre paréntesis que empieza en texto[i] == '('."""
    assert texto[i] == "("
    i += 1
    out: list = []
    n = len(texto)
    while i < n:
        c = texto[i]
        if c in " \t\r\n,":
            i += 1
        elif c == ")":
            return out, i + 1
        elif c == "(":
            sub, i = _parsear_args(texto, i)
            out.append(sub)
        elif c == "'":
            j = i + 1
            partes = []
            while True:
                k = texto.index("'", j)
                partes.append(texto[j:k])
                if k + 1 < n and texto[k + 1] == "'":
                    partes.append("'")
                    j = k + 2
                else:
                    i = k + 1
                    break
            out.append(_decodificar("".join(partes)))
        elif c == "#":
            j = i + 1
            while j < n and texto[j].isdigit():
                j += 1
            out.append(Ref(int(texto[i + 1 : j])))
            i = j
        elif c == "$" or c == "*":
            out.append(None)
            i += 1
        elif c == ".":
            # enumerado (.METRE.) o número que empieza con punto
            j = texto.index(".", i + 1)
            cuerpo = texto[i + 1 : j]
            if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", cuerpo):
                out.append({"T": True, "F": False, "U": None}.get(cuerpo, Enum(cuerpo)))
                i = j + 1
            else:
                m = re.compile(r"[-+0-9.Ee]+").match(texto, i)
                out.append(float(m.group(0)))
                i = m.end()
        elif c.isalpha():
            m = re.compile(r"[A-Za-z0-9_]+").match(texto, i)
            tipo = m.group(0).upper()
            i = m.end()
            while texto[i] in " \t\r\n":
                i += 1
            sub, i = _parsear_args(texto, i)
            out.append(Valor(tipo, sub[0] if len(sub) == 1 else sub))
        else:
            m = re.compile(r"[-+0-9.Ee]+").match(texto, i)
            if not m:
                raise ValueError(f"IFC: carácter inesperado '{c}' en la posición {i}")
            t = m.group(0)
            out.append(float(t) if any(ch in t for ch in ".Ee") else int(t))
            i = m.end()
    raise ValueError("IFC: paréntesis sin cerrar")


class ArchivoIfc:
    def __init__(self, texto: str):
        self._crudo: dict[int, tuple[str, int]] = {}
        self._cache: dict[int, Entidad] = {}
        self._por_tipo: dict[str, list[int]] = {}
        self._texto = texto
        inicio = texto.find("DATA;")
        for m in _RE_ENTIDAD.finditer(texto, inicio if inicio >= 0 else 0):
            i, tipo = int(m.group(1)), m.group(2).upper()
            self._crudo[i] = (tipo, m.end() - 1)
            self._por_tipo.setdefault(tipo, []).append(i)
        self._rels: dict[str, dict[int, list[Entidad]]] = {}

    @classmethod
    def abrir(cls, ruta: str | Path) -> "ArchivoIfc":
        datos = Path(ruta).read_bytes()
        try:
            texto = datos.decode("utf-8")
        except UnicodeDecodeError:
            texto = datos.decode("latin-1")
        return cls(texto)

    def por_id(self, i: int) -> Entidad:
        if i not in self._cache:
            tipo, pos = self._crudo[i]
            args, _ = _parsear_args(self._texto, pos)
            self._cache[i] = Entidad(self, i, tipo, args)
        return self._cache[i]

    def by_type(self, tipo: str) -> list[Entidad]:
        return [self.por_id(i) for i in self._por_tipo.get(tipo.upper(), [])]

    def _resolver(self, v):
        if isinstance(v, Ref):
            return self.por_id(v.id) if v.id in self._crudo else None
        if isinstance(v, list):
            return tuple(self._resolver(x) for x in v)
        if isinstance(v, Valor):
            return self._resolver(v.valor)
        return v

    # --- relaciones -----------------------------------------------------
    def _relaciones(self, tipo_rel: str, atributo_objetos: str = "RelatedObjects") -> dict[int, list[Entidad]]:
        if tipo_rel in self._rels:
            return self._rels[tipo_rel]
        out: dict[int, list[Entidad]] = {}
        self._rels[tipo_rel] = out
        for r in self.by_type(tipo_rel):
            for o in getattr(r, atributo_objetos) or ():
                if o is not None:
                    out.setdefault(o.id(), []).append(r)
        return out

    def material(self, elemento: Entidad) -> Optional[Entidad]:
        """Material asociado al elemento, o a su tipo si el elemento no tiene."""
        rels = self._relaciones("IFCRELASSOCIATESMATERIAL")
        for r in rels.get(elemento.id(), []):
            return r.RelatingMaterial
        for t in self._relaciones("IFCRELDEFINESBYTYPE").get(elemento.id(), []):
            tipo = t.RelatingType
            if tipo is not None:
                for r in rels.get(tipo.id(), []):
                    return r.RelatingMaterial
        return None

    def psets(self, elemento: Entidad) -> dict[str, dict[str, Any]]:
        """Conjuntos de propiedades y de cantidades del elemento: {nombre: {propiedad: valor}}."""
        out: dict[str, dict[str, Any]] = {}
        for r in self._relaciones("IFCRELDEFINESBYPROPERTIES").get(elemento.id(), []):
            d = r.RelatingPropertyDefinition
            if d is None:
                continue
            props: dict[str, Any] = {}
            if d.is_a("IFCPROPERTYSET"):
                for p in d.HasProperties or ():
                    if p.is_a("IFCPROPERTYSINGLEVALUE"):
                        props[p.Name] = p.NominalValue
                    elif p.is_a("IFCPROPERTYENUMERATEDVALUE"):
                        props[p.Name] = p.EnumerationValues
            elif d.is_a("IFCELEMENTQUANTITY"):
                for q in d.Quantities or ():
                    if q is not None and len(q._args) > 3:
                        props[q.Name] = q[3]
            out[d.Name] = props
        return out

    def escala_longitud(self) -> float:
        """Factor para pasar las longitudes del archivo a metros."""
        for u in self.by_type("IFCSIUNIT"):
            if u.UnitType == "LENGTHUNIT":
                return _PREFIJOS.get(u.Prefix or "", 1.0)
        for u in self.by_type("IFCCONVERSIONBASEDUNIT"):
            if u.UnitType == "LENGTHUNIT":
                m = u.ConversionFactor
                base = m.UnitComponent
                f = _PREFIJOS.get(base.Prefix or "", 1.0) if base is not None and base.is_a("IFCSIUNIT") else 1.0
                return float(m.ValueComponent) * f
        return 1.0

    def entidades(self) -> Iterator[Entidad]:
        for i in self._crudo:
            yield self.por_id(i)
