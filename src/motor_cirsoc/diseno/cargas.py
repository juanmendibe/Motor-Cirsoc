"""Acciones para predimensionar: sobrecarga de cubierta, nieve y presión de viento."""

from __future__ import annotations

from .citas import Cita

# CIRSOC 102-2025 Tabla 1.13-1, exposición B, C y D (casos 1 y 2)
_KZ_Z = [5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 60]
_KZ = {
    "B": [0.59, 0.71, 0.79, 0.85, 0.90, 0.95, 0.99, 1.02, 1.05, 1.08, 1.14],
    "C": [0.87, 1.00, 1.08, 1.15, 1.20, 1.25, 1.29, 1.33, 1.36, 1.39, 1.44],
    "D": [1.05, 1.19, 1.27, 1.34, 1.39, 1.44, 1.47, 1.51, 1.54, 1.57, 1.62],
}
CITA_KZ = Cita("CIRSOC 102-2025", "Tabla 1.13-1")
CITA_Q = Cita("CIRSOC 102-2025", "ec. (1.13-1)", "qz = 0,613 Kz Kzt Kd Ke V²")
CITA_CP = Cita("CIRSOC 102-2025", "Figura 2.4-1", "coeficientes de presión externa, SPRFV")
CITA_GCPI = Cita("CIRSOC 102-2025", "Tabla 1.11-1")


def Kz(z: float, exposicion: str = "C") -> float:
    tabla = _KZ[exposicion]
    if z <= _KZ_Z[0]:
        return tabla[0]
    for i in range(1, len(_KZ_Z)):
        if z <= _KZ_Z[i]:
            z0, z1 = _KZ_Z[i - 1], _KZ_Z[i]
            return tabla[i - 1] + (tabla[i] - tabla[i - 1]) * (z - z0) / (z1 - z0)
    return tabla[-1]


def presion_dinamica(V: float, z: float, exposicion: str = "C", Kzt: float = 1.0, Kd: float = 0.85, Ke: float = 1.0) -> float:
    """qz en kN/m² (V en m/s). Kd = 0,85 para edificios (SPRFV); Ke = 1 permitido (art. 1.12)."""
    return 0.613 * Kz(z, exposicion) * Kzt * Kd * Ke * V**2 / 1000


def Lr_cubierta_liviana(At: float, pendiente_pct: float) -> float:
    """CIRSOC 101-2025 art. 4.8.1.(b), ec. (4.8.b): cubiertas de peso total ≤ 0,5 kN/m²."""
    R1 = 1.0 if At < 20 else (1.125 - 0.00625 * At if At <= 60 else 0.75)
    p = pendiente_pct
    R2 = 1.70 if p < 3 else (1.04 - 0.008 * p if p <= 55 else 0.60)
    return min(max(0.45 * R1 * R2, 0.203), 0.765)


def Lr_cubierta_pesada(At: float, pendiente_pct: float) -> float:
    """CIRSOC 101-2025 art. 4.8.1.(a), ec. (4.8.a): cubiertas de peso total > 0,5 kN/m²."""
    R1 = 1.0 if At < 20 else (1.2 - 0.01076 * At if At <= 60 else 0.60)
    F = 0.12 * pendiente_pct
    R2 = 1.0 if F <= 4 else (1.2 - 0.05 * F if F < 12 else 0.60)
    return min(max(0.96 * R1 * R2, 0.58), 0.96)


CITA_LR_LIV = Cita("CIRSOC 101-2025", "art. 4.8.1.(b), ec. (4.8.b)")
CITA_LR_PES = Cita("CIRSOC 101-2025", "art. 4.8.1.(a), ec. (4.8.a)")


def nieve_cubierta_plana(pg: float, I: float = 1.0, Ce: float = 1.0, Ct: float = 1.0) -> float:
    """CIRSOC 104-2005 ec. (1) y art. 3.4: pf = 0,7 Ce Ct I pg, con mínimo I·pg (pg ≤ 1)."""
    pf = 0.7 * Ce * Ct * I * pg
    minimo = I * pg if pg <= 1 else I * 1.0
    return max(pf, minimo)


CITA_NIEVE = Cita("CIRSOC 104-2005", "ec. (1) y art. 3.4", "pf ≥ I·pg en cubiertas de baja pendiente")


def cp_sotavento(L_sobre_B: float) -> float:
    if L_sobre_B <= 1:
        return -0.5
    if L_sobre_B <= 2:
        return -0.5 + 0.2 * (L_sobre_B - 1)
    if L_sobre_B <= 4:
        return -0.3 + 0.05 * (L_sobre_B - 2)
    return -0.2


def cp_cubierta_paralela(x: float, h: float) -> float:
    """Cubierta con θ < 10° (o viento paralelo a la cumbrera), h/L ≤ 0,5: valor de succión según la distancia al borde."""
    if x <= h:
        return -0.9
    if x <= 2 * h:
        return -0.5
    return -0.3
