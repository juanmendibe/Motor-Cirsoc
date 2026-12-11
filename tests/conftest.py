from pathlib import Path

import pytest

from motor_cirsoc.importadores.cype3d import importar_cype3d

DATOS = Path(__file__).parent / "datos" / "galpon_diego"


@pytest.fixture(scope="session")
def carpeta():
    return DATOS


@pytest.fixture(scope="session")
def modelo_galpon():
    return importar_cype3d(DATOS, DATOS / "Estructura.ifc", nombre="Galpón Diego")


@pytest.fixture
def modelo(modelo_galpon):
    return modelo_galpon.model_copy(deep=True)
