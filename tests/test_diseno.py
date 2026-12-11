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


def test_galpon_parametros_nuevos():
    from motor_cirsoc.diseno import galpon as g

    base = g.predimensionar(g.DatosGalpon())
    assert base["propuesta"]["fundacion"]["B"] > 0
    assert base["propuesta"]["fundacion"]["tension_servicio"] <= 150
    r = g.predimensionar(g.DatosGalpon(destino="Polideportivo / salón de reunión", cerrado=False, carga_colgada=0.15, separacion_fija=6))
    assert r["acciones"][0]["valor"] == "III"  # categoría por destino (102-2025 Tabla 1.14-1)
    assert abs(r["geometria"]["separacion_porticos"] - 40 / 7) < 1e-9
    assert r["propuesta"]["kg_m2"] > base["propuesta"]["kg_m2"]  # más viento interno y más carga
    assert any(d["titulo"] == "Cerramiento" for d in r["disposiciones"])


def test_edificio_parametros_nuevos():
    from motor_cirsoc.diseno import edificio as e

    assert e._reduccion(2.0, 5, 4, 3, True) == 1.0  # KLL·At < 37
    assert abs(e._reduccion(2.0, 100, 4, 3, True) - (0.25 + 4.57 / 20)) < 1e-9
    assert e._reduccion(2.0, 10000, 4, 3, True) == 0.4
    assert e._reduccion(6.0, 100, 4, 3, False) == 0.8  # art. 4.7.3
    base = e.predimensionar(e.DatosEdificio())
    r = e.predimensionar(e.DatosEdificio(voladizo=1.5, azotea="Terraza jardín", tanque_litros=5000, zona_sismica=2, q_adm=100))
    tipos = {c["tipo"] for c in r["propuesta"]["columnas"]}
    assert "borde con balcón" in tipos
    assert r["propuesta"]["losa"]["espesor"] >= 0.15 * (0.4 + 420 / 700) - 1e-9  # voladizo l/10
    assert r["emplazamiento"]["zona_sismica"] == 2
    assert max(c["zapata_B"] for c in r["propuesta"]["columnas"]) > max(c["zapata_B"] for c in base["propuesta"]["columnas"])


def test_galpon_un_agua_y_aleros_distintos():
    from motor_cirsoc.diseno import galpon as g

    fo = g.forma(g.DatosGalpon(aguas=1, altura_alero=5, altura_alero_der=7))
    assert fo["nudos"][1] == (0.0, 5) and fo["nudos"][3] == (20.0, 7) and abs(fo["pendiente"] - 10) < 1e-9
    fo = g.forma(g.DatosGalpon(aguas=2, altura_alero=6, altura_alero_der=7, pendiente=15))
    xc, hc = fo["nudos"][2]
    assert abs(hc - (6 + 0.15 * xc)) < 1e-9 and abs(hc - (7 + 0.15 * (20 - xc))) < 1e-9  # los dos faldones llegan a la cumbrera
    r = g.predimensionar(g.DatosGalpon(aguas=1, altura_alero=5, altura_alero_der=7))
    casos = {k for k in r["propuesta"]["verificacion_columna"]}
    assert r["geometria"]["aguas"] == 1 and casos
    try:
        g.forma(g.DatosGalpon(aguas=2, altura_alero=4, altura_alero_der=9, pendiente=5))
        raise AssertionError("la cumbrera cae fuera y debería avisar")
    except ValueError:
        pass


def test_alma_llena_o_reticulado():
    from motor_cirsoc.diseno import galpon as g

    chico = g.predimensionar(g.DatosGalpon(luz=12, largo=30, altura_alero=4.5))
    assert chico["propuesta"]["tipo_dintel"]["recomendacion"] == "alma llena"
    grande = g.predimensionar(g.DatosGalpon(luz=50, largo=80, altura_alero=9))
    assert grande["propuesta"]["tipo_dintel"]["recomendacion"] == "reticulado"
    assert grande["propuesta"]["dintel"]["tipo"] == "reticulado"  # la propuesta sigue a la recomendación
    assert grande["propuesta"]["verificacion_dintel"]["cociente"] <= 1.0
