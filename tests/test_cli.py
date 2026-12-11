from motor_cirsoc.cli import main
from motor_cirsoc.modelo import Modelo


def test_flujo_completo(carpeta, tmp_path, capsys):
    j = tmp_path / "m.json"
    x = tmp_path / "p.xlsx"
    assert main(["importar-cype3d", str(carpeta), "--ifc", str(carpeta / "Estructura.ifc"), "-o", str(j)]) == 0
    assert main(["planilla", str(j), "-o", str(x)]) == 0
    assert main(["combinar", str(j), "-p", str(x)]) == 0
    assert len(Modelo.cargar(j).combinaciones) == 199
    assert main(["comparar-cype", str(j), str(carpeta / "Barras - Combinaciones.csv")]) == 0
    out = capsys.readouterr().out
    assert "199 combinaciones ELU" in out
