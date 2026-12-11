from __future__ import annotations

import json
from enum import Enum
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field


class TipoAccion(str, Enum):
    """Tipos de acción de CIRSOC 101-2025, art. 2.3."""

    D = "D"  # cargas permanentes (peso propio + cargas muertas)
    L = "L"  # sobrecargas de uso
    Lr = "Lr"  # sobrecargas de cubierta
    S = "S"  # nieve
    R = "R"  # lluvia
    W = "W"  # viento (nivel último, 102-2025)
    E = "E"  # sismo
    DESCONOCIDA = "?"


class TipoMaterial(str, Enum):
    acero = "acero"
    hormigon = "hormigon"
    mamposteria = "mamposteria"
    otro = "otro"


class Procedencia(BaseModel):
    """De dónde salió un dato: archivo, programa y referencia dentro del archivo."""

    origen: str  # p.ej. "CYPE 3D CSV", "IFC", "planilla", "usuario", "calculado"
    archivo: Optional[str] = None
    referencia: Optional[str] = None  # línea, entidad IFC (#123), celda...

    def __str__(self) -> str:
        partes = [self.origen]
        if self.archivo:
            partes.append(Path(self.archivo).name)
        if self.referencia:
            partes.append(self.referencia)
        return " · ".join(partes)


class Material(BaseModel):
    nombre: str  # nombre tal cual viene de CYPE, p.ej. "F-24"
    tipo: TipoMaterial = TipoMaterial.otro
    fy: Optional[float] = None  # MPa
    fu: Optional[float] = None  # MPa
    fc: Optional[float] = None  # MPa (f'c del hormigón)
    E: Optional[float] = None  # MPa
    procedencia: Optional[Procedencia] = None


class Seccion(BaseModel):
    nombre: str  # p.ej. "IPN 220", "SQ 100x3.2", "CF-120x2.5"
    forma: Optional[str] = None  # I, C, rectangular, circular, poligonal...
    fabricacion: Optional[str] = None  # laminado, conformado, hormigon...
    dimensiones: dict[str, float] = Field(default_factory=dict)  # m
    A: Optional[float] = None  # m²
    Iy: Optional[float] = None  # m⁴ (eje fuerte)
    Iz: Optional[float] = None  # m⁴ (eje débil)
    J: Optional[float] = None  # m⁴
    procedencia: Optional[Procedencia] = None


class Nudo(BaseModel):
    nombre: str  # "N2"
    x: Optional[float] = None  # m
    y: Optional[float] = None
    z: Optional[float] = None
    procedencia: Optional[Procedencia] = None


class Barra(BaseModel):
    """Barra de cálculo: tramo entre dos nudos, como la lista el CSV de CYPE."""

    nombre: str  # "N2/N4"
    nudo_i: str
    nudo_f: str
    pieza: Optional[str] = None  # nombre de la pieza a la que pertenece
    longitud: Optional[float] = None  # m
    procedencia: Optional[Procedencia] = None


class Pieza(BaseModel):
    """Pieza constructiva (elemento IFC): una o más barras con igual sección y material."""

    nombre: str  # "N2/N4" o "N2/N8" si abarca varias barras
    nudos: list[str]  # nudos extremos (y los intermedios, si se conocen)
    seccion: Optional[str] = None
    material: Optional[str] = None
    barras: list[str] = Field(default_factory=list)
    guid_ifc: Optional[str] = None
    tipo_ifc: Optional[str] = None  # IfcColumn, IfcBeam, IfcMember
    procedencia: Optional[Procedencia] = None


class Hipotesis(BaseModel):
    """Hipótesis (caso de carga) simple, sin mayorar."""

    nombre: str  # nombre tal cual en CYPE: "Peso propio", "Q 1", "V(0°) H1"...
    tipo: TipoAccion = TipoAccion.DESCONOCIDA
    procedencia: Optional[Procedencia] = None


class Estacion(BaseModel):
    posicion: float  # m desde el nudo inicial de la barra
    N: float = 0.0  # kN (CYPE: + tracción)
    Vy: float = 0.0  # kN
    Vz: float = 0.0  # kN
    Mt: float = 0.0  # kN·m
    My: float = 0.0  # kN·m
    Mz: float = 0.0  # kN·m

    def escalar(self, f: float) -> "Estacion":
        return Estacion(
            posicion=self.posicion,
            N=self.N * f,
            Vy=self.Vy * f,
            Vz=self.Vz * f,
            Mt=self.Mt * f,
            My=self.My * f,
            Mz=self.Mz * f,
        )

    def sumar(self, otra: "Estacion") -> "Estacion":
        return Estacion(
            posicion=self.posicion,
            N=self.N + otra.N,
            Vy=self.Vy + otra.Vy,
            Vz=self.Vz + otra.Vz,
            Mt=self.Mt + otra.Mt,
            My=self.My + otra.My,
            Mz=self.Mz + otra.Mz,
        )


ESFUERZOS = ("N", "Vy", "Vz", "Mt", "My", "Mz")


class EsfuerzosBarra(BaseModel):
    """Esfuerzos de una barra para una hipótesis (o combinación), por estación."""

    barra: str
    caso: str  # nombre de la hipótesis o combinación
    estaciones: list[Estacion]
    procedencia: Optional[Procedencia] = None


class Reaccion(BaseModel):
    """Reacción de un nudo vinculado para una hipótesis o combinación (kN, kN·m)."""

    nudo: str
    caso: str
    Rx: float = 0.0
    Ry: float = 0.0
    Rz: float = 0.0
    Mx: float = 0.0
    My: float = 0.0
    Mz: float = 0.0
    procedencia: Optional[Procedencia] = None


class Combinacion(BaseModel):
    nombre: str
    factores: dict[str, float]  # hipótesis -> factor
    regla: Optional[str] = None  # p.ej. "101-2025 art. 2.3.2 (2)"
    procedencia: Optional[Procedencia] = None


class Modelo(BaseModel):
    nombre: str = ""
    programa_origen: Optional[str] = None  # "CYPE 3D 2027.a"
    materiales: dict[str, Material] = Field(default_factory=dict)
    secciones: dict[str, Seccion] = Field(default_factory=dict)
    nudos: dict[str, Nudo] = Field(default_factory=dict)
    barras: dict[str, Barra] = Field(default_factory=dict)
    piezas: dict[str, Pieza] = Field(default_factory=dict)
    hipotesis: dict[str, Hipotesis] = Field(default_factory=dict)
    # esfuerzos[barra][hipotesis]
    esfuerzos: dict[str, dict[str, EsfuerzosBarra]] = Field(default_factory=dict)
    # reacciones[nudo][hipotesis]
    reacciones: dict[str, dict[str, Reaccion]] = Field(default_factory=dict)
    combinaciones: dict[str, Combinacion] = Field(default_factory=dict)
    avisos: list[str] = Field(default_factory=list)

    # --- persistencia -------------------------------------------------
    def guardar(self, ruta: str | Path) -> None:
        Path(ruta).write_text(self.model_dump_json(indent=1), encoding="utf-8")

    @classmethod
    def cargar(cls, ruta: str | Path) -> "Modelo":
        return cls.model_validate(json.loads(Path(ruta).read_text(encoding="utf-8")))

    # --- consultas ----------------------------------------------------
    def esfuerzos_combinados(self, barra: str, factores: dict[str, float]) -> list[Estacion]:
        """Superpone hipótesis con sus factores (análisis lineal de 1er orden)."""
        por_hip = self.esfuerzos.get(barra, {})
        resultado: Optional[list[Estacion]] = None
        for hip, f in factores.items():
            if f == 0:
                continue
            eb = por_hip.get(hip)
            if eb is None:
                raise KeyError(f"La barra {barra} no tiene esfuerzos para la hipótesis '{hip}'")
            escaladas = [e.escalar(f) for e in eb.estaciones]
            if resultado is None:
                resultado = escaladas
            else:
                if len(resultado) != len(escaladas):
                    raise ValueError(f"Barra {barra}: distinta cantidad de estaciones entre hipótesis")
                resultado = [a.sumar(b) for a, b in zip(resultado, escaladas)]
        if resultado is None:
            ref = next(iter(por_hip.values()), None)
            return [Estacion(posicion=e.posicion) for e in (ref.estaciones if ref else [])]
        return resultado
