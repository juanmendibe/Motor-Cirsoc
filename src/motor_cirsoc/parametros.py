"""Planilla Excel de parámetros del proyecto.

El programa la genera prellenada a partir del modelo importado; el usuario la
revisa y completa, y el programa la vuelve a leer. Hojas:

- Proyecto: parámetros generales (f1, nivel del viento, tipos excluyentes...).
- Hipotesis: tipo de acción de cada hipótesis de CYPE (D, L, Lr, S, R, W, E).
- Materiales: propiedades de cada material (Fy, Fu, f'c, E).
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field

from .modelo import Modelo, Procedencia, TipoAccion

TIPOS_VALIDOS = [t.value for t in TipoAccion if t != TipoAccion.DESCONOCIDA]
# openpyxl se importa dentro de las funciones de la planilla: la interfaz web
# (Pyodide) usa ParametrosProyecto y aplicar() sin necesitar openpyxl.


class ParametrosProyecto(BaseModel):
    obra: str = ""
    f1: float = 0.5
    viento: str = "ultimo"  # "ultimo" (102-2025) o "servicio" (generador CYPE / 102-2005)
    tipos_excluyentes: list[str] = Field(default_factory=lambda: ["W", "E"])
    tipos_hipotesis: dict[str, str] = Field(default_factory=dict)
    materiales: dict[str, dict[str, Optional[float]]] = Field(default_factory=dict)

    @property
    def viento_servicio(self) -> bool:
        return self.viento.strip().lower().startswith("serv")


_FILAS_PROYECTO = [
    ("obra", "Nombre de la obra", ""),
    (
        "f1",
        "Factor de L en las combinaciones (3), (4) y (5) de 101-2025 art. 2.3.2: 0,5 en general; "
        "1,0 en estacionamientos, lugares de reunión pública o L > 5 kN/m²",
        0.5,
    ),
    (
        "viento",
        "Nivel de las hipótesis de viento: 'ultimo' si son de 102-2025 (1,0W); "
        "'servicio' si vienen del generador de CYPE con 102-2005 (1,6W y 0,8W)",
        "ultimo",
    ),
    (
        "tipos_excluyentes",
        "Tipos cuyas hipótesis actúan de a una (direcciones de viento o sismo), separados por coma",
        "W, E",
    ),
]


def generar_planilla(modelo: Modelo, ruta: str | Path, viento_sugerido: Optional[str] = None) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation

    EDITABLE = PatternFill("solid", fgColor="FFF2CC")
    wb = Workbook()
    ws = wb.active
    ws.title = "Proyecto"
    _encabezado(ws, ["Parámetro", "Valor", "Descripción"])
    for clave, desc, valor in _FILAS_PROYECTO:
        if clave == "obra":
            valor = modelo.nombre
        if clave == "viento" and viento_sugerido:
            valor = viento_sugerido
        ws.append([clave, valor, desc])
        ws.cell(ws.max_row, 2).fill = EDITABLE
    ws.column_dimensions["A"].width = 20
    ws.column_dimensions["B"].width = 14
    ws.column_dimensions["C"].width = 110

    wh = wb.create_sheet("Hipotesis")
    _encabezado(wh, ["Hipótesis", "Tipo", "Propuesto por el programa"])
    dv = DataValidation(type="list", formula1='"' + ",".join(TIPOS_VALIDOS) + '"', allow_blank=False)
    wh.add_data_validation(dv)
    for h in modelo.hipotesis.values():
        tipo = h.tipo.value if h.tipo != TipoAccion.DESCONOCIDA else ""
        wh.append([h.nombre, tipo, "sí" if tipo else "sin propuesta: completar"])
        celda = wh.cell(wh.max_row, 2)
        celda.fill = EDITABLE
        dv.add(celda)
    wh.column_dimensions["A"].width = 24
    wh.column_dimensions["C"].width = 28

    wm = wb.create_sheet("Materiales")
    _encabezado(wm, ["Material", "Tipo", "Fy (MPa)", "Fu (MPa)", "f'c (MPa)", "E (MPa)"])
    for m in modelo.materiales.values():
        wm.append([m.nombre, m.tipo.value, m.fy, m.fu, m.fc, m.E])
        for col in range(3, 7):
            wm.cell(wm.max_row, col).fill = EDITABLE
    for col in "ABCDEF":
        wm.column_dimensions[col].width = 14
    wb.save(ruta)


def _encabezado(ws, titulos: list[str]) -> None:
    from openpyxl.styles import Font, PatternFill

    ws.append(titulos)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F4E78")


def leer_planilla(ruta: str | Path) -> ParametrosProyecto:
    from openpyxl import load_workbook

    wb = load_workbook(ruta, data_only=True)
    p = ParametrosProyecto()
    if "Proyecto" in wb.sheetnames:
        for fila in wb["Proyecto"].iter_rows(min_row=2, values_only=True):
            clave, valor = fila[0], fila[1]
            if clave is None or valor is None:
                continue
            clave = str(clave).strip()
            if clave == "f1":
                p.f1 = float(str(valor).replace(",", "."))
            elif clave == "viento":
                p.viento = str(valor).strip().lower()
            elif clave == "obra":
                p.obra = str(valor)
            elif clave == "tipos_excluyentes":
                p.tipos_excluyentes = [t.strip() for t in str(valor).split(",") if t.strip()]
    if "Hipotesis" in wb.sheetnames:
        for fila in wb["Hipotesis"].iter_rows(min_row=2, values_only=True):
            if fila[0] is None:
                continue
            tipo = (str(fila[1]).strip() if fila[1] is not None else "")
            if tipo and tipo not in TIPOS_VALIDOS:
                raise ValueError(f"Planilla, hoja Hipotesis: tipo '{tipo}' inválido para '{fila[0]}' (usar {TIPOS_VALIDOS})")
            p.tipos_hipotesis[str(fila[0])] = tipo
    if "Materiales" in wb.sheetnames:
        for fila in wb["Materiales"].iter_rows(min_row=2, values_only=True):
            if fila[0] is None:
                continue
            p.materiales[str(fila[0])] = {
                "fy": _num(fila[2]),
                "fu": _num(fila[3]),
                "fc": _num(fila[4]),
                "E": _num(fila[5]),
            }
    return p


def _num(v) -> Optional[float]:
    if v is None or v == "":
        return None
    return float(str(v).replace(",", "."))


def aplicar(modelo: Modelo, params: ParametrosProyecto, ruta_planilla: str | Path | None = None) -> None:
    """Vuelca los datos de la planilla en el modelo (tipos de hipótesis y materiales)."""
    ref = Procedencia(origen="planilla", archivo=str(ruta_planilla) if ruta_planilla else None)
    for nombre, tipo in params.tipos_hipotesis.items():
        h = modelo.hipotesis.get(nombre)
        if h is None:
            modelo.avisos.append(f"Planilla: la hipótesis '{nombre}' no existe en el modelo")
            continue
        nuevo = TipoAccion(tipo) if tipo else TipoAccion.DESCONOCIDA
        if nuevo != h.tipo:
            h.tipo = nuevo
            h.procedencia = ref.model_copy(update={"referencia": "hoja Hipotesis"})
    for nombre, props in params.materiales.items():
        m = modelo.materiales.get(nombre)
        if m is None:
            modelo.avisos.append(f"Planilla: el material '{nombre}' no existe en el modelo")
            continue
        cambiado = False
        for k, v in props.items():
            if v is not None and getattr(m, k) != v:
                setattr(m, k, v)
                cambiado = True
        if cambiado:
            m.procedencia = ref.model_copy(update={"referencia": "hoja Materiales"})
