"""Datos de emplazamiento para la provincia de Córdoba.

- pg: CIRSOC 104-2005, Tabla 1.3 (Provincia de Córdoba).
- V: CIRSOC 102-2025, Figura 1.5-1D (velocidades básicas en ciudades): solo
  figura "Córdoba"; para el resto de las localidades se usa ese valor como
  aproximación y se avisa que hay que leerlo en el mapa (Figuras 1.5-1A a C).
- Zona sísmica: INPRES-CIRSOC 103 Parte I-2018, por departamento (base de
  conocimiento del proyecto, verificar en el mapa de zonificación).
"""

from __future__ import annotations

from dataclasses import dataclass

from .citas import Cita

V_CORDOBA = {"I": 51.4, "II": 55.1, "III": 59.1, "IV": 59.1}  # m/s, Figura 1.5-1D

ZONA_POR_DEPTO = {
    "Capital": 1, "Punilla": 1, "Colón": 1, "Santa María": 1, "Río Cuarto": 1, "Calamuchita": 1, "Totoral": 1,
    "Tercero Arriba": 0, "General San Martín": 0, "Cruz del Eje": 2, "Minas": 2, "Pocho": 2, "San Alberto": 2,
    "San Javier": 2, "Río Seco": 0, "San Justo": 0, "Unión": 0, "Marcos Juárez": 0,
}

# Localidad: (departamento, altitud m, pg kN/m2) — CIRSOC 104-2005 Tabla 1.3
LOCALIDADES = {
    "Córdoba (Capital)": ("Capital", 387, 0.3),
    "Alta Gracia": ("Santa María", 553, 0.3),
    "Cosquín": ("Punilla", 708, 0.3),
    "Jesús María": ("Colón", 531, 0.3),
    "Oliva": ("Tercero Arriba", 262, 0.3),
    "Río Cuarto": ("Río Cuarto", 434, 0.3),
    "San Agustín": ("Calamuchita", 560, 0.3),
    "Villa Cura Brochero": ("San Alberto", 845, 0.3),
    "Villa del Totoral": ("Totoral", 575, 0.3),
    "Villa Dolores": ("San Javier", 529, 0.3),
    "Villa María": ("General San Martín", 204, 0.3),
}


@dataclass
class Emplazamiento:
    localidad: str
    departamento: str
    altitud: float
    pg: float
    V: float
    zona_sismica: int | None
    citas: dict
    avisos: list

    def dict(self) -> dict:
        return {**{k: v for k, v in self.__dict__.items() if k != "citas"}, "citas": {k: c.dict() for k, c in self.citas.items()}}


def emplazamiento(localidad: str, categoria_riesgo: str = "II") -> Emplazamiento:
    if localidad not in LOCALIDADES:
        raise ValueError(f"Localidad no cargada: {localidad}. Opciones: {', '.join(LOCALIDADES)}")
    depto, alt, pg = LOCALIDADES[localidad]
    avisos = []
    if localidad != "Córdoba (Capital)":
        avisos.append(
            f"Velocidad del viento: se usa la de Córdoba ciudad (102-2025 Figura 1.5-1D); "
            f"confirmá la de {localidad} en los mapas de las Figuras 1.5-1A a C."
        )
    zona = ZONA_POR_DEPTO.get(depto)
    avisos.append("Zona sísmica tomada por departamento: confirmala en el mapa de zonificación de 103-I-2018.")
    return Emplazamiento(
        localidad=localidad, departamento=depto, altitud=alt, pg=pg, V=V_CORDOBA[categoria_riesgo], zona_sismica=zona,
        citas={
            "pg": Cita("CIRSOC 104-2005", "Tabla 1.3"),
            "V": Cita("CIRSOC 102-2025", "Figura 1.5-1D", f"categoría de riesgo {categoria_riesgo}"),
            "zona": Cita("INPRES-CIRSOC 103 Parte I-2018", "zonificación sísmica"),
        },
        avisos=avisos,
    )
