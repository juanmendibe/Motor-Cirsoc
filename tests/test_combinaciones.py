import pytest

from motor_cirsoc.acciones.combinaciones import generar
from motor_cirsoc.importadores.cype3d import csv_cype
from motor_cirsoc.importadores.cype3d.comparar import factores_de_nombre
from motor_cirsoc.modelo import Hipotesis, TipoAccion as T


def _clave(factores):
    return tuple(sorted((k, round(v, 6)) for k, v in factores.items()))


def _combinaciones_cype(modelo, carpeta):
    nombres = {str(f["combinacion"]) for _, f in csv_cype.filas(carpeta / "Barras - Combinaciones.csv")}
    return {_clave(factores_de_nombre(modelo, n)) for n in nombres}


def test_reproduce_las_combinaciones_de_cype(modelo, carpeta):
    """Con viento de servicio y f1 = 0,5 salen las combinaciones que armó CYPE.

    Única diferencia: CYPE agrega 1,2PP + 0,5Q, que nunca es determinante:
    como los esfuerzos son lineales en los factores, queda dentro de la
    envolvente de 0,9PP, 1,4PP y 1,2PP + 1,6Q.
    """
    nuestras = {_clave(c.factores) for c in generar(modelo.hipotesis.values(), f1=0.5, viento_servicio=True)}
    cype = _combinaciones_cype(modelo, carpeta)
    assert len(cype) == 200
    assert nuestras - cype == set()
    assert cype - nuestras == {_clave({"Peso propio": 1.2, "Q": 0.5})}


def test_viento_ultimo_usa_1_0W(modelo):
    combos = generar(modelo.hipotesis.values(), viento_servicio=False)
    factores_w = {round(f, 3) for c in combos for h, f in c.factores.items() if h.startswith("V(")}
    assert factores_w == {1.0, 0.5}


def test_formulas_basicas():
    hips = [Hipotesis(nombre="D", tipo=T.D), Hipotesis(nombre="L", tipo=T.L), Hipotesis(nombre="Lr", tipo=T.Lr)]
    claves = {_clave(c.factores) for c in generar(hips)}
    assert _clave({"D": 1.4}) in claves
    assert _clave({"D": 1.2, "L": 1.6, "Lr": 0.5}) in claves
    assert _clave({"D": 1.2, "Lr": 1.6, "L": 0.5}) in claves
    assert _clave({"D": 1.2, "Lr": 1.6, "L": 1.0}) not in claves


def test_f1_1():
    hips = [Hipotesis(nombre="D", tipo=T.D), Hipotesis(nombre="L", tipo=T.L), Hipotesis(nombre="S", tipo=T.S)]
    claves = {_clave(c.factores) for c in generar(hips, f1=1.0)}
    assert _clave({"D": 1.2, "S": 1.6, "L": 1.0}) in claves


def test_sismo_con_signo_y_sin_viento():
    hips = [
        Hipotesis(nombre="D", tipo=T.D),
        Hipotesis(nombre="Ex", tipo=T.E),
        Hipotesis(nombre="Ey", tipo=T.E),
        Hipotesis(nombre="W1", tipo=T.W),
    ]
    combos = generar(hips)
    claves = {_clave(c.factores) for c in combos}
    assert _clave({"D": 0.9, "Ex": -1.0}) in claves
    assert _clave({"D": 1.2, "Ey": 1.0}) in claves
    assert not any("W1" in c.factores and ("Ex" in c.factores or "Ey" in c.factores) for c in combos)
    assert not any("Ex" in c.factores and "Ey" in c.factores for c in combos)


def test_tipo_desconocido():
    with pytest.raises(ValueError, match="sin tipo"):
        generar([Hipotesis(nombre="D", tipo=T.D), Hipotesis(nombre="raro")])
