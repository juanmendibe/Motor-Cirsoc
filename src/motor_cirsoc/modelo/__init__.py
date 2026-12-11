"""Modelo de datos neutral del verificador.

Unidades internas (siempre): fuerzas kN, momentos kN·m, longitudes m,
tensiones MPa. Las propiedades de sección se guardan en m (A en m², I en m⁴,
W en m³); las verificaciones convierten a cm cuando el reglamento lo pide.

Cada dato importado lleva su procedencia (archivo y referencia), para que la
memoria de cálculo pueda decir de dónde salió.
"""

from .modelo import (
    ESFUERZOS,
    TipoAccion,
    TipoMaterial,
    Procedencia,
    Material,
    Seccion,
    Nudo,
    Barra,
    Pieza,
    Hipotesis,
    Estacion,
    EsfuerzosBarra,
    Reaccion,
    Combinacion,
    Modelo,
)

__all__ = [
    "ESFUERZOS",
    "TipoAccion",
    "TipoMaterial",
    "Procedencia",
    "Material",
    "Seccion",
    "Nudo",
    "Barra",
    "Pieza",
    "Hipotesis",
    "Estacion",
    "EsfuerzosBarra",
    "Reaccion",
    "Combinacion",
    "Modelo",
]
