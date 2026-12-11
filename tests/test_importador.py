import pytest

from motor_cirsoc.modelo import Modelo, TipoAccion, TipoMaterial


def test_conteos(modelo_galpon):
    m = modelo_galpon
    assert m.programa_origen == "CYPE 3D 2027.a"
    assert len(m.nudos) == 15
    assert len(m.barras) == 30
    assert len(m.piezas) == 28
    assert len(m.hipotesis) == 35
    # 9 estaciones por barra; las cabezas de columna de 0,5 m tienen 3
    for barra, por_hip in m.esfuerzos.items():
        esperado = 3 if m.barras[barra].longitud < 1 else 9
        assert all(len(eb.estaciones) == esperado for eb in por_hip.values()), barra


def test_pieza_de_varias_barras(modelo_galpon):
    correa = modelo_galpon.piezas["N2/N10"]
    assert correa.barras == ["N2/N6", "N6/N10"]
    assert correa.nudos == ["N2", "N6", "N10"]
    assert correa.seccion == "CF-120x2.5"
    assert modelo_galpon.barras["N6/N10"].pieza == "N2/N10"
    assert all(b.pieza for b in modelo_galpon.barras.values())


def test_secciones_y_materiales(modelo_galpon):
    m = modelo_galpon
    ipn = m.secciones["IPN 220"]
    assert ipn.forma == "I" and ipn.fabricacion == "laminado"
    assert ipn.dimensiones["h"] == pytest.approx(0.22)
    assert ipn.dimensiones["tf"] == pytest.approx(0.0122)
    assert m.secciones["CF-120x2.5"].fabricacion == "conformado"
    col = m.secciones[m.piezas["N1/N2"].seccion]
    assert col.forma == "rectangular" and col.dimensiones == pytest.approx({"b": 0.2, "h": 0.3})
    assert col.A == pytest.approx(0.06)
    assert m.secciones["R 12"].A == pytest.approx(3.14159 * 0.012**2 / 4, rel=1e-4)
    assert m.materiales["F-24"].tipo == TipoMaterial.acero and m.materiales["F-24"].fy == 235
    assert m.materiales["H-20"].tipo == TipoMaterial.hormigon and m.materiales["H-20"].fc == 20
    assert m.piezas["N1/N2"].tipo_ifc == "IfcColumn"


def test_longitud_y_procedencia(modelo_galpon):
    b = modelo_galpon.barras["N2/N4"]
    assert b.longitud == pytest.approx((7**2 + 0.5**2) ** 0.5)
    eb = modelo_galpon.esfuerzos["N2/N4"]["Peso propio"]
    assert eb.procedencia.origen == "CYPE 3D CSV" and eb.procedencia.referencia == "línea 2"
    assert modelo_galpon.piezas["N2/N4"].procedencia.referencia.startswith("#95 ")


def test_tipos_por_nombre(modelo_galpon):
    h = modelo_galpon.hipotesis
    assert h["Peso propio"].tipo == TipoAccion.D
    assert h["Q"].tipo == TipoAccion.L
    assert h["Nieve"].tipo == TipoAccion.S
    assert h["V(90°) H3"].tipo == TipoAccion.W


def test_reacciones(modelo_galpon):
    r = modelo_galpon.reacciones["N1"]["Peso propio"]
    assert r.Rz == pytest.approx(47.190)


def test_avisos(modelo_galpon):
    texto = "\n".join(modelo_galpon.avisos)
    assert "nivel de servicio" in texto
    assert "N10/N8, N2/N8, N6/N12, N6/N4" in texto  # diagonales R 12 solo tracción


def test_json_ida_y_vuelta(modelo_galpon, tmp_path):
    ruta = tmp_path / "m.json"
    modelo_galpon.guardar(ruta)
    otro = Modelo.cargar(ruta)
    assert otro == modelo_galpon
