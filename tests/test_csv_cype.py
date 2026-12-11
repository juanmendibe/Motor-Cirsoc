import pytest

from motor_cirsoc.importadores.cype3d import csv_cype


def test_parsear_nombre_combinacion():
    assert csv_cype.parsear_nombre_combinacion("1.2·PP+0.5·Q+1.6·V(0°)H1") == {"PP": 1.2, "Q": 0.5, "V(0°)H1": 1.6}
    assert csv_cype.parsear_nombre_combinacion("1.4·PP") == {"PP": 1.4}
    assert csv_cype.parsear_nombre_combinacion("0.9·PP-1·Sx") == {"PP": 0.9, "Sx": -1.0}
    with pytest.raises(ValueError):
        csv_cype.parsear_nombre_combinacion("Envolvente")


def test_clave_hipotesis():
    assert csv_cype.clave_hipotesis("V(0°) H1") == "V(0°)H1"


def test_filas_latin1_y_unidades(carpeta):
    nro, fila = next(csv_cype.filas(carpeta / "Barras - Hipótesis.csv"))
    assert nro == 2
    assert fila["barra"] == "N2/N4"
    assert fila["hipotesis"] == "Peso propio"  # tilde del encabezado bien decodificada
    assert fila["posicion"] == 0.0
    assert fila["vz"] == pytest.approx(-2.389)


def test_unidades_toneladas(tmp_path):
    p = tmp_path / "t.csv"
    p.write_text("Barra;Hipótesis;Posición (m);N (t);My (t·m)\nN1/N2;PP;0.0;1.000;2.000\n", encoding="cp1252")
    _, fila = next(csv_cype.filas(p))
    assert fila["n"] == pytest.approx(9.80665)
    assert fila["my"] == pytest.approx(2 * 9.80665)
