import json

from motor_cirsoc import web
from motor_cirsoc.acciones.combinaciones import generar
from motor_cirsoc.importadores.ifc_step import ArchivoIfc
from motor_cirsoc.modelo import ESFUERZOS
from motor_cirsoc.resultados import envolvente_barras


def test_flujo_web(carpeta):
    r = json.loads(web.importar(str(carpeta), "Galpón Diego"))
    assert r["conteos"]["piezas"] == 28 and r["conteos"]["hipotesis"] == 35
    assert r["viento_sugerido"] == "servicio"
    assert not any("planilla" in a or "comparar-cype" in a for a in r["avisos"])
    c = json.loads(web.combinar(json.dumps({"viento": "servicio", "f1": 0.5})))
    assert len(c["combinaciones"]) == 199
    assert set(c["envolventes"]) == {p["nombre"] for p in r["piezas"]}
    k = json.loads(web.comparar(str(carpeta / "Barras - Combinaciones.csv")))
    # CYPE agrega 1,2D + 0,5L, que por linealidad nunca gobierna (queda entre 0,9D, 1,4D y 1,2D + 1,6L)
    assert k["solo_en_cype"] == ["1.2·PP+0.5·Q"]
    assert k["maxima"]["dif"] < 0.07
    e = json.loads(web.esfuerzos("N6/N8", "ELU001"))
    assert len(e["estaciones"]) == 9


def test_envolvente_igual_a_superposicion(modelo):
    from motor_cirsoc.modelo import TipoAccion

    combos = generar(modelo.hipotesis.values(), viento_servicio=True)
    modelo.combinaciones = {c.nombre: c for c in combos}
    env = envolvente_barras(modelo)
    barra = "N6/N8"
    valores = {k: [] for k in ESFUERZOS}
    for c in combos:
        for est in modelo.esfuerzos_combinados(barra, c.factores):
            for k in ESFUERZOS:
                valores[k].append(getattr(est, k))
    for k in ESFUERZOS:
        assert abs(env[barra].maximos[k].valor - max(valores[k])) < 1e-9
        assert abs(env[barra].minimos[k].valor - min(valores[k])) < 1e-9


def test_lector_ifc_escapes_y_unidades():
    texto = """ISO-10303-21;
DATA;
#1= IFCSIUNIT(*,.LENGTHUNIT.,.MILLI.,.METRE.);
#2= IFCMATERIAL('Hormig\\X2\\00F3\\X0\\n H-25',$,'Hormig\\X2\\00F3\\X0\\n');
#3= IFCRECTANGLEPROFILEDEF(.AREA.,'it''s',$,200.,300.);
ENDSEC;
END-ISO-10303-21;"""
    f = ArchivoIfc(texto)
    assert f.escala_longitud() == 0.001
    assert f.by_type("IfcMaterial")[0].Name == "Hormigón H-25"
    p = f.by_type("IfcRectangleProfileDef")[0]
    assert p.ProfileName == "it's" and p.XDim == 200.0 and p.is_a() == "IfcRectangleProfileDef"
