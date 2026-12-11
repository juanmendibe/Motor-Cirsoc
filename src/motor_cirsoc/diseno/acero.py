"""Resistencias de diseño simplificadas para predimensionar perfiles IPE (CIRSOC 301-2018).

Compresión: Capítulo E, art. E.3 (pandeo flexional). Flexión: Capítulo F,
art. F.2 (secciones doble T compactas, pandeo lateral-torsional con Cb = 1).
Interacción: Capítulo H, art. H.1.1. φc = 0,85 y φb = 0,90 (301-2018 difiere
de AISC 360-10 en φc).
"""

from __future__ import annotations

import math

from .citas import Cita
from .perfiles import Perfil

E = 200000.0  # MPa
PHI_C, PHI_B = 0.85, 0.90
CITAS = {
    "compresion": Cita("CIRSOC 301-2018", "art. E.3", "φc = 0,85"),
    "flexion": Cita("CIRSOC 301-2018", "art. F.2", "φb = 0,90, Cb = 1"),
    "interaccion": Cita("CIRSOC 301-2018", "art. H.1.1"),
    "esbeltez_c": Cita("CIRSOC 301-2018", "art. E.2", "kL/r ≤ 200"),
    "esbeltez_t": Cita("CIRSOC 301-2018", "art. D.1", "kL/r ≤ 300, salvo barras redondas pretensadas"),
}


def phi_Pn(p: Perfil, KLx: float, KLy: float, Fy: float) -> tuple[float, float]:
    """Resistencia de diseño a compresión (kN) y esbeltez máxima. KL en m."""
    esb = max(KLx * 100 / p.rx, KLy * 100 / p.ry)
    Fe = math.pi**2 * E / esb**2
    Fcr = (0.658 ** (Fy / Fe)) * Fy if esb <= 4.71 * math.sqrt(E / Fy) else 0.877 * Fe
    return PHI_C * Fcr * p.A / 10, esb


def _torsion(p: Perfil):
    d = p.dims
    b, tw, tf, h = d["b"], d["tw"], d["tf"], p.h * 10
    J = (2 * b * tf**3 + (h - 2 * tf) * tw**3) / 3  # mm4
    Iy = (p.ry * 10) ** 2 * p.A * 100
    h0 = h - tf
    Cw = Iy * h0**2 / 4
    return J, Iy, Cw, h0


def phi_Mn(p: Perfil, Lb: float, Fy: float) -> float:
    """Resistencia de diseño a flexión alrededor del eje fuerte (kN·m). Lb en m."""
    J, Iy, Cw, h0 = _torsion(p)
    Sx = p.Sx * 1000  # mm3
    Mp = Fy * p.Zx * 1000  # N·mm
    ry = p.ry * 10
    Lp = 1.76 * ry * math.sqrt(E / Fy)
    rts = math.sqrt(math.sqrt(Iy * Cw) / Sx)
    c = 1.0
    jc = J * c / (Sx * h0)
    Lr = 1.95 * rts * E / (0.7 * Fy) * math.sqrt(jc + math.sqrt(jc**2 + 6.76 * (0.7 * Fy / E) ** 2))
    L = Lb * 1000
    if L <= Lp:
        Mn = Mp
    elif L <= Lr:
        Mn = min(Mp, Mp - (Mp - 0.7 * Fy * Sx) * (L - Lp) / (Lr - Lp))
    else:
        Fcr = math.pi**2 * E / (L / rts) ** 2 * math.sqrt(1 + 0.078 * jc * (L / rts) ** 2)
        Mn = min(Mp, Fcr * Sx)
    return PHI_B * Mn / 1e6


def interaccion(Pu: float, Mu: float, phiPn: float, phiMn: float, phiTn: float) -> float:
    """Pu > 0 compresión (kN). Devuelve el cociente de H.1.1 (≤ 1 verifica)."""
    if Pu >= 0:
        r = Pu / phiPn
    else:
        r = -Pu / phiTn
    m = abs(Mu) / phiMn
    return r + 8 / 9 * m if r >= 0.2 else r / 2 + m
