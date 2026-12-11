"""Catálogo de perfiles para predimensionar, con propiedades calculadas de sus dimensiones.

IPE: dimensiones nominales de la serie europea (h, b, tw, tf, r en mm). Las
propiedades se calculan de la geometría (alas y alma rectangulares más los
cuatro acuerdos), con diferencias menores al 1 % respecto de los catálogos.
C: perfil C de chapa conformada en frío con labios (h x b x c x t, mm), de
uso corriente en correas; propiedades de la sección bruta por línea media.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

IPE_DIM = {
    80: (46, 3.8, 5.2, 5), 100: (55, 4.1, 5.7, 7), 120: (64, 4.4, 6.3, 7), 140: (73, 4.7, 6.9, 7),
    160: (82, 5.0, 7.4, 9), 180: (91, 5.3, 8.0, 9), 200: (100, 5.6, 8.5, 12), 220: (110, 5.9, 9.2, 12),
    240: (120, 6.2, 9.8, 15), 270: (135, 6.6, 10.2, 15), 300: (150, 7.1, 10.7, 15), 330: (160, 7.5, 11.5, 18),
    360: (170, 8.0, 12.7, 18), 400: (180, 8.6, 13.5, 21), 450: (190, 9.4, 14.6, 21), 500: (200, 10.2, 16.0, 21),
    550: (210, 11.1, 17.2, 24), 600: (220, 12.0, 19.0, 24),
}

C_DIM = [  # (h, b, c, t) mm
    (80, 40, 15, 1.6), (80, 40, 15, 2.0), (100, 50, 15, 1.6), (100, 50, 15, 2.0), (100, 50, 15, 2.5),
    (120, 50, 15, 2.0), (120, 50, 15, 2.5), (140, 60, 20, 2.0), (140, 60, 20, 2.5), (160, 60, 20, 2.0),
    (160, 60, 20, 2.5), (160, 60, 20, 3.2), (180, 70, 20, 2.5), (180, 70, 20, 3.2), (200, 70, 20, 2.5),
    (200, 70, 20, 3.2), (220, 80, 25, 3.2), (250, 80, 25, 3.2),
]

ACERO_DENSIDAD = 78.5  # kN/m3 (7850 kg/m3)


@dataclass
class Perfil:
    nombre: str
    tipo: str  # "IPE" o "C"
    h: float  # cm
    b: float  # cm
    A: float  # cm2
    Ix: float  # cm4
    Sx: float  # cm3 (elástico)
    Zx: float  # cm3 (plástico)
    rx: float  # cm
    ry: float  # cm
    peso: float  # kg/m
    dims: dict = field(default_factory=dict)

    def dict(self) -> dict:
        return {k: (round(v, 2) if isinstance(v, float) else v) for k, v in self.__dict__.items()}


def ipe(h_mm: int) -> Perfil:
    b, tw, tf, r = IPE_DIM[h_mm]
    h = float(h_mm)
    hw = h - 2 * tf
    a_acuerdo = (4 - math.pi) * r**2  # área de los 4 acuerdos
    A = 2 * b * tf + hw * tw + a_acuerdo
    # centroide de un acuerdo (enjuta) a distancia del borde de ala/alma: r(10-3π)/(12-3π)
    e = r * (10 - 3 * math.pi) / (12 - 3 * math.pi)
    y_acuerdo = h / 2 - tf - e
    Ix = b * h**3 / 12 - (b - tw) * hw**3 / 12 + a_acuerdo * y_acuerdo**2
    Zx = b * tf * (h - tf) + tw * hw**2 / 4 + a_acuerdo * y_acuerdo
    Iy = 2 * tf * b**3 / 12 + hw * tw**3 / 12 + a_acuerdo * (tw / 2 + e) ** 2
    return Perfil(
        nombre=f"IPE {h_mm}", tipo="IPE", h=h / 10, b=b / 10, A=A / 100, Ix=Ix / 1e4, Sx=Ix / (h / 2) / 1e3,
        Zx=Zx / 1e3, rx=math.sqrt(Ix / A) / 10, ry=math.sqrt(Iy / A) / 10, peso=A / 1e6 * 7850,
        dims={"b": b, "tw": tw, "tf": tf, "r": r},
    )


def perfil_c(h: float, b: float, c: float, t: float) -> Perfil:
    """Sección bruta por línea media (esquinas vivas), simétrica respecto del eje x."""
    hm, bm, cm = h - t, b - t, c - t / 2
    A = t * (hm + 2 * bm + 2 * cm)
    Ix = t * hm**3 / 12 + 2 * bm * t * (hm / 2) ** 2 + 2 * (t * cm**3 / 12 + cm * t * (hm / 2 - cm / 2) ** 2)
    # eje y: centroide desde el alma
    xg = (2 * bm * t * bm / 2 + 2 * cm * t * bm) / A
    Iy = hm * t * xg**2 + 2 * (t * bm**3 / 12 + bm * t * (bm / 2 - xg) ** 2) + 2 * cm * t * (bm - xg) ** 2
    Zx = 2 * (t * (hm / 2) ** 2 / 2 + bm * t * hm / 2 + cm * t * (hm / 2 - cm / 2))
    nombre = f"C {h:g}x{b:g}x{c:g}x{t:g}"
    return Perfil(
        nombre=nombre, tipo="C", h=h / 10, b=b / 10, A=A / 100, Ix=Ix / 1e4, Sx=Ix / (h / 2) / 1e3, Zx=Zx / 1e3,
        rx=math.sqrt(Ix / A) / 10, ry=math.sqrt(Iy / A) / 10, peso=A / 1e6 * 7850, dims={"c": c, "t": t},
    )


def catalogo_ipe() -> list[Perfil]:
    return [ipe(h) for h in IPE_DIM]


def doble(p: Perfil) -> Perfil:
    """Dos perfiles C enfrentados formando un cajón (soldados o unidos por los labios)."""
    from dataclasses import replace

    return replace(p, nombre="2 " + p.nombre, tipo="2C", A=2 * p.A, Ix=2 * p.Ix, Sx=2 * p.Sx, Zx=2 * p.Zx, peso=2 * p.peso,
                   ry=p.ry * 1.6)  # el cajón es mucho más estable lateralmente (aprox.)


def catalogo_c() -> list[Perfil]:
    """C simples y, para luces grandes, dobles C en cajón; ordenados por peso."""
    simples = [perfil_c(*d) for d in C_DIM]
    dobles = [doble(p) for p in simples if p.h >= 15]
    return sorted(simples + dobles, key=lambda p: p.peso)
