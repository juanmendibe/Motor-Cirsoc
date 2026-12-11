"""Superponer hipótesis reproduce las combinaciones calculadas por CYPE."""

import pytest

from motor_cirsoc.importadores.cype3d import csv_cype
from motor_cirsoc.importadores.cype3d.comparar import REDONDEO, comparar_con_cype, factores_de_nombre
from motor_cirsoc.modelo import ESFUERZOS


def _filas_cype(carpeta, barra, combinacion):
    return [
        f
        for _, f in csv_cype.filas(carpeta / "Barras - Combinaciones.csv")
        if f["barra"] == barra and f["combinacion"] == combinacion
    ]


@pytest.mark.parametrize("barra", ["N2/N4", "N6/N8", "N2/N6", "N1/N2", "N10/N8"])
@pytest.mark.parametrize("combinacion", ["1.4·PP", "1.2·PP+1.6·Q", "1.2·PP+1.6·Q+0.5·Nieve"])
def test_gravitatorias_dentro_del_redondeo(modelo, carpeta, barra, combinacion):
    """1,2PP + 1,6Q (y variantes) superpuestas = combinación de CYPE, salvo el redondeo a 3/2 decimales.

    Se admite además 0,001 porque CYPE resuelve cada combinación por separado
    (el modelo tiene diagonales solo tracción) y no superpone hipótesis redondeadas.
    """
    factores = factores_de_nombre(modelo, combinacion)
    nuestras = modelo.esfuerzos_combinados(barra, factores)
    cype = _filas_cype(carpeta, barra, combinacion)
    assert len(nuestras) == len(cype) == 9
    suma = sum(abs(f) for f in factores.values())
    for est, fila in zip(nuestras, cype):
        assert est.posicion == pytest.approx(fila["posicion"])
        for e in ESFUERZOS:
            assert getattr(est, e) == pytest.approx(fila[e.lower()], abs=REDONDEO[e] * (suma + 1) + 0.001), (barra, e)


def test_todas_las_combinaciones(modelo, carpeta):
    """Con viento, las diagonales solo tracción hacen que la superposición sea aproximada:
    la diferencia queda por debajo de 0,07 kN (o kN·m) en toda la muestra."""
    r = comparar_con_cype(modelo, carpeta / "Barras - Combinaciones.csv")
    assert not r.no_interpretadas
    assert len(r.combinaciones_cype) == 200
    assert r.valores == 5 * 200 * 9 * 6
    assert r.maxima.abs < 0.07
