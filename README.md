# Motor CIRSOC

Verificador estructural independiente según los reglamentos CIRSOC vigentes,
que trabaja sobre modelos calculados en CYPE (CYPE 3D para acero, CYPECAD para
hormigón).

El programa no analiza la estructura: importa de CYPE la geometría, las
secciones, los materiales y los esfuerzos **por hipótesis**, arma las
combinaciones de **CIRSOC 101-2025** y (en los próximos hitos) verifica cada
elemento con el reglamento de su material, citando artículo y edición.

## Estado (hito 1)

- Modelo de datos neutral (`motor_cirsoc.modelo`, Pydantic → JSON). Unidades
  internas kN, kN·m, m, MPa. Cada dato guarda su procedencia (archivo y línea
  o entidad IFC).
- Importador de CYPE 3D 2027.a (`motor_cirsoc.importadores.cype3d`):
  - IFC4 (BIMserver.center): piezas, perfiles (I, C, rectangular, circular,
    poligonal), material y método de fabricación.
  - CSV: esfuerzos de barras por hipótesis, geometría de nudos y reacciones.
  - Cruce pieza IFC ↔ barras CSV por nombre de nudos y geometría (una pieza
    puede abarcar varias barras).
- Combinaciones ELU de 101-2025 art. 2.3.2 con 1,0W (o 1,6W/0,8W si el viento
  viene del generador de CYPE a nivel de servicio).
- Control `comparar-cype`: superpone hipótesis y compara con las combinaciones
  que calculó CYPE.
- Planilla Excel de parámetros (tipos de acción, f1, nivel del viento, materiales).

## Interfaz web (sin instalar nada)

`web/index.html` es una página que corre **este mismo motor** dentro del
navegador con [Pyodide](https://pyodide.org) (Python compilado a WebAssembly):
se arrastran los archivos de CYPE, se ve la estructura en 3D, se completan los
datos del proyecto (lo que antes iba en la planilla Excel), se generan las
combinaciones y envolventes y se compara con CYPE. Incluye un asistente con
Claude que consulta el modelo con herramientas y responde dudas normativas.

```bash
python web/build.py   # arma web/dist: index.html + motor.json (código de src/) + ejemplo + Pyodide en dist/py
```

`web/dist` se publica como artifact de Claude. Pyodide viaja dentro de `dist/py` (se descarga una vez de las releases de GitHub a `web/.pyodide`), porque la página de Claude no deja bajar archivos de otros sitios. La lógica que la página llama
está en `motor_cirsoc/web.py` y se prueba en `tests/test_web.py`. El IFC se lee
con un lector STEP propio en Python puro (`importadores/ifc_step.py`), sin
ifcopenshell, para que corra igual en el escritorio y en el navegador.

### Etapa 1: proyecto y predimensionado

Antes de cargar el modelo, la página pide los datos del proyecto (tipo,
localidad, luces, alturas, uso) y el paquete `motor_cirsoc.diseno` propone la
estructura con las ediciones vigentes:

- **Galpón metálico** (`diseno/galpon.py`): acciones por 101-2025, viento por
  102-2025 y nieve por 104-2005; correas C y pórticos IPE resueltos con un
  pórtico plano (`diseno/portico.py`) y verificados por 301-2018 (H.1.1,
  E.3, F.2, Tabla L.3.1). Prueba varias separaciones entre pórticos y propone
  la de menor kg/m². Da disposiciones (arriostramientos, tensores, riostras,
  esbeltez, bases) con su artículo.
- **Edificio de HºAº** (`diseno/edificio.py`): losas, vigas, columnas y zapatas
  por 201-2025 (Tablas 7.3.1.1, 8.3.1.1, 9.3.1.1, 22.4.2.1) y límites de
  103-II-2021; compara losa con vigas contra placa plana.

El asistente de la página usa esas mismas funciones como herramientas: prueba
alternativas, compara números y aplica la recomendada al formulario. Pruebas en
`tests/test_diseno.py`.

## Instalación

```bash
pip install -e ".[dev]"
```

## Uso

Exportar desde CYPE 3D:
- Listados → Barras → Esfuerzos → *Hipótesis* (y *Combinaciones* para el control), en CSV.
- Listados → Nudos → Geometría y Reacciones (Hipótesis), en CSV.
- BIMserver.center → Compartir: el IFC queda en
  `%APPDATA%\CYPE Ingenieros\BIMserver.center\bim_projects\...\Estructura.ifc`.

```bash
motor-cirsoc importar-cype3d "Muestras CYPE/CYPE 3D" --ifc Estructura.ifc -o galpon.json
motor-cirsoc planilla galpon.json -o parametros.xlsx     # revisar las celdas amarillas
motor-cirsoc combinar galpon.json -p parametros.xlsx --listar
motor-cirsoc comparar-cype galpon.json "Muestras CYPE/CYPE 3D/Barras - Combinaciones.csv"
motor-cirsoc resumen galpon.json
```

## Tests

```bash
pytest
```

Los tests usan la muestra real *Galpón Diego* (`tests/datos/galpon_diego`, el
CSV de combinaciones recortado a 5 barras): conteos, cruce IFC/CSV, secciones,
que las combinaciones generadas coincidan con las de CYPE y que 1,4PP y
1,2PP + 1,6Q (+ 0,5 Nieve) superpuestas reproduzcan los esfuerzos de CYPE.

## Criterios

- Ediciones vigentes: 101-2025, 102-2025, 201-2025, 301-2018, 103-I-2018, etc.
- Viento: 1,0W de 101-2025 en todos los materiales (decisión del proyecto, 11/12/2026).
- Sin análisis de 2º orden en CYPE: se superponen hipótesis. Si el modelo
  tiene barras solo tracción, la superposición es aproximada y el importador
  lo avisa.
