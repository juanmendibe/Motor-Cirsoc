from motor_cirsoc.acciones.combinaciones import generar
from motor_cirsoc.modelo import TipoAccion
from motor_cirsoc.parametros import aplicar, generar_planilla, leer_planilla
from openpyxl import load_workbook


def test_planilla_ida_y_vuelta(modelo, tmp_path):
    ruta = tmp_path / "parametros.xlsx"
    generar_planilla(modelo, ruta, viento_sugerido="servicio")
    p = leer_planilla(ruta)
    assert p.viento_servicio
    assert p.f1 == 0.5
    assert p.tipos_hipotesis["Q"] == "L"
    assert p.materiales["F-24"]["fy"] == 235


def test_planilla_cambia_tipo_y_material(modelo, tmp_path):
    ruta = tmp_path / "parametros.xlsx"
    generar_planilla(modelo, ruta)
    wb = load_workbook(ruta)
    for fila in wb["Hipotesis"].iter_rows(min_row=2):
        if fila[0].value == "Q":
            fila[1].value = "Lr"  # en un galpón, Q es sobrecarga de cubierta
    for fila in wb["Materiales"].iter_rows(min_row=2):
        if fila[0].value == "H-20":
            fila[5].value = 21000
    wb.save(ruta)

    aplicar(modelo, leer_planilla(ruta), ruta)
    assert modelo.hipotesis["Q"].tipo == TipoAccion.Lr
    assert modelo.hipotesis["Q"].procedencia.origen == "planilla"
    assert modelo.materiales["H-20"].E == 21000
    combos = generar(modelo.hipotesis.values())
    # Lr y S son alternativas: nunca juntas
    assert not any("Q" in c.factores and "Nieve" in c.factores for c in combos)
