import json
import math

import pytest

from motor_cirsoc import web
from motor_cirsoc.diseno import cargas
from motor_cirsoc.diseno.edificio import DatosEdificio, predimensionar as pred_edificio
from motor_cirsoc.diseno.galpon import DatosGalpon, predimensionar as pred_galpon
from motor_cirsoc.diseno.perfiles import ipe
from motor_cirsoc.diseno.portico import Barra, Portico, analizar


def test_catalogo_ipe_contra_valores_de_tabla():
    # IPE 300: A = 53,8 cm², Ix = 8356 cm⁴, Wpl = 628 cm³, iz = 3,35 cm
    p = ipe(300)
    assert p.A == pytest.approx(53.8, rel=0.01)
    assert p.Ix == pytest.approx(8356, rel=0.01)
    assert p.Zx == pytest.approx(628, rel=0.01)
    assert p.ry == pytest.approx(3.35, rel=0.01)


def test_portico_casos_cerrados():
    p = Portico([(0, 0), (6, 0)], [Barra(0, 1, 2e8, 0.01, 1e-4)], {0: (True, True, False), 1: (False, True, False)})
    r = analizar(p, {0: (0, -10)})
    assert max(x[3] for x in r.esfuerzos[0]) == pytest.approx(10 * 36 / 8)
    p = Portico([(0, 0), (0, 4)], [Barra(0, 1, 2e8, 0.01, 1e-4)], {0: (True, True, True)})
    r = analizar(p, {0: (0, -5)})
    assert r.desplazamientos[1][0] == pytest.approx(5 * 4**4 / (8 * 2e8 * 1e-4))


def test_acciones_normativas():
    # 101-2025 ec. (4.8.b): At ≥ 60 m², p = 10 %: 0,45 · 0,75 · 0,96 = 0,324
    assert cargas.Lr_cubierta_liviana(80, 10) == pytest.approx(0.324)
    assert cargas.Lr_cubierta_liviana(10, 1) == pytest.approx(0.765)  # tope
    # 104-2005: pf = 0,7 pg < I·pg -> mínimo
    assert cargas.nieve_cubierta_plana(0.3) == pytest.approx(0.3)
    # 102-2025: Kz exp. C a 5 m = 0,87
    assert cargas.presion_dinamica(55.1, 5, "C") == pytest.approx(0.613 * 0.87 * 0.85 * 55.1**2 / 1000)


def test_galpon_cumple_y_elige_la_mas_liviana():
    r = pred_galpon(DatosGalpon(luz=20, largo=40, altura_alero=6))
    p = r["propuesta"]
    assert p["verificacion_columna"]["cociente"] <= 1 and p["verificacion_dintel"]["cociente"] <= 1
    s = p["servicio"]
    assert s["desplazamiento_alero"] <= s["limite_alero"]
    validas = [a for a in r["alternativas"] if "kg_m2" in a]
    assert p["kg_m2"] == pytest.approx(min(a["kg_m2"] for a in validas), abs=0.01)
    assert all("cita" in x for x in r["disposiciones"])


def test_edificio_tablas_201():
    r = pred_edificio(DatosEdificio(luces_x=[6.0, 6.0], luces_y=[5.0], pisos=3))
    vx = r["propuesta"]["vigas_x"]
    assert vx[0]["h_min"] == pytest.approx(6 / 18.5)  # un extremo continuo
    assert r["propuesta"]["losa"]["espesor"] >= 0.10
    for c in r["propuesta"]["columnas"]:
        assert c["lado"] >= 0.20


def test_web_predimensionar():
    r = json.loads(web.predimensionar(json.dumps({"tipo": "edificio_hormigon", "uso": "Oficinas", "pisos": 2})))
    assert r["acciones"][0]["valor"] == 2.5
