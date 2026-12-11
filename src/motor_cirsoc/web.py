"""Funciones que usa la interfaz web (Pyodide). Entradas y salidas en JSON.

La página escribe los archivos exportados de CYPE en una carpeta del sistema
de archivos virtual y llama a estas funciones; toda la normativa vive en el
motor (acciones, importadores, resultados), acá solo se arma lo que la
página muestra. Se prueba igual que el resto en tests/test_web.py.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Optional

from .acciones.clasificar import es_viento_generador_cype
from .acciones.combinaciones import REGLAMENTO, generar
from .importadores.cype3d import importar_cype3d
from .importadores.cype3d.comparar import comparar_con_cype
from .importadores.cype3d.csv_cype import normalizar
from .modelo import ESFUERZOS, Modelo, TipoAccion
from .parametros import TIPOS_VALIDOS, ParametrosProyecto, aplicar
from .resultados import envolvente_barras, envolvente_piezas

_estado: dict = {"modelo": None, "env_barras": None, "env_piezas": None, "control": None}


def _modelo() -> Modelo:
    if _estado["modelo"] is None:
        raise RuntimeError("Todavía no se importó ningún modelo")
    return _estado["modelo"]


def _aviso_web(texto: str) -> str:
    """Los avisos del motor nombran la planilla y los comandos de la versión de consola."""
    texto = texto.replace("confirmar en la planilla", "confirmar en «Datos del proyecto»")
    texto = texto.replace("indicar 'servicio' en la planilla", "elegir viento «de servicio» en «Datos del proyecto»")
    texto = texto.replace("(comando comparar-cype)", "(paso «Control con CYPE»)")
    return texto


def _r(v: Optional[float], n: int = 6) -> Optional[float]:
    return None if v is None else round(v, n)


def importar(carpeta: str, nombre: str = "") -> str:
    """Importa todos los archivos de CYPE 3D de la carpeta (CSV + IFC opcional)."""
    carpeta_p = Path(carpeta)
    ifcs = sorted(p for p in carpeta_p.iterdir() if p.suffix.lower() == ".ifc")
    modelo = importar_cype3d(carpeta_p, ifcs[0] if ifcs else None, nombre=nombre)
    _estado.update(modelo=modelo, env_barras=None, env_piezas=None, control=None)
    return json.dumps(resumen(), ensure_ascii=False)


def hay_combinaciones_cype(carpeta: str) -> Optional[str]:
    for p in Path(carpeta).iterdir():
        if normalizar(p.name) == normalizar("Barras - Combinaciones.csv"):
            return str(p)
    return None


def resumen() -> dict:
    m = _modelo()
    viento_cype = [h for h in m.hipotesis if es_viento_generador_cype(h)]
    return {
        "obra": m.nombre,
        "programa": m.programa_origen,
        "conteos": {
            "nudos": len(m.nudos),
            "barras": len(m.barras),
            "piezas": len(m.piezas),
            "secciones": len(m.secciones),
            "materiales": len(m.materiales),
            "hipotesis": len(m.hipotesis),
        },
        "nudos": {n.nombre: [n.x, n.y, n.z] for n in m.nudos.values()},
        "barras": {b.nombre: {"i": b.nudo_i, "f": b.nudo_f, "pieza": b.pieza, "L": _r(b.longitud, 4)} for b in m.barras.values()},
        "piezas": [
            {
                "nombre": p.nombre,
                "tipo": {"IfcColumn": "Columna", "IfcBeam": "Viga", "IfcMember": "Barra"}.get(p.tipo_ifc or "", p.tipo_ifc or "—"),
                "seccion": p.seccion,
                "material": p.material,
                "barras": p.barras,
                "nudos": p.nudos,
                "L": _r(sum((m.barras[b].longitud or 0) for b in p.barras if b in m.barras), 4),
            }
            for p in m.piezas.values()
        ],
        "secciones": {
            s.nombre: {
                "forma": s.forma,
                "fabricacion": s.fabricacion,
                "dim_mm": {k: round(v * 1000, 2) for k, v in s.dimensiones.items()},
                "A_cm2": _r(s.A * 1e4 if s.A else None, 3),
            }
            for s in m.secciones.values()
        },
        "materiales": [
            {"nombre": x.nombre, "tipo": x.tipo.value, "fy": x.fy, "fu": x.fu, "fc": x.fc, "E": x.E,
             "origen": str(x.procedencia) if x.procedencia else None}
            for x in m.materiales.values()
        ],
        "hipotesis": [
            {"nombre": h.nombre, "tipo": h.tipo.value, "viento_cype": es_viento_generador_cype(h.nombre)}
            for h in m.hipotesis.values()
        ],
        "tipos_validos": TIPOS_VALIDOS,
        "viento_sugerido": "servicio" if viento_cype else "ultimo",
        "avisos": [_aviso_web(a) for a in m.avisos],
        "barras_sin_pieza": [b for b, x in m.barras.items() if not x.pieza],
    }


def combinar(params_json: str) -> str:
    """Aplica los datos del proyecto (tipos de hipótesis, materiales, f1, viento) y genera las combinaciones."""
    m = _modelo()
    d = json.loads(params_json)
    params = ParametrosProyecto(
        obra=d.get("obra", m.nombre),
        f1=float(d.get("f1", 0.5)),
        viento=d.get("viento", "ultimo"),
        tipos_excluyentes=d.get("tipos_excluyentes", ["W", "E"]),
        tipos_hipotesis=d.get("tipos_hipotesis", {}),
        materiales=d.get("materiales", {}),
    )
    avisos_antes = len(m.avisos)
    aplicar(m, params, "datos del proyecto (web)")
    nuevos = m.avisos[avisos_antes:]
    del m.avisos[avisos_antes:]
    if params.obra:
        m.nombre = params.obra
    excluyentes = {TipoAccion(t) for t in params.tipos_excluyentes}
    combos = generar(m.hipotesis.values(), f1=params.f1, excluyentes=excluyentes, viento_servicio=params.viento_servicio)
    m.combinaciones = {c.nombre: c for c in combos}
    env_b = envolvente_barras(m)
    _estado.update(env_barras=env_b, env_piezas=envolvente_piezas(m, env_b), control=None)
    return json.dumps(
        {
            "reglamento": REGLAMENTO,
            "f1": params.f1,
            "viento": "servicio (1,6W / 0,8W)" if params.viento_servicio else "último (1,0W / 0,5W)",
            "combinaciones": [
                {"nombre": c.nombre, "regla": c.regla, "formula": _formula(c.regla), "factores": c.factores} for c in combos
            ],
            "por_formula": _contar_formulas(combos),
            "envolventes": envolventes(),
            "avisos": nuevos,
        },
        ensure_ascii=False,
    )


def _formula(regla: Optional[str]) -> Optional[int]:
    mt = re.search(r"\((\d)\)", regla or "")
    return int(mt.group(1)) if mt else None


def _contar_formulas(combos) -> dict[str, int]:
    out: dict[str, int] = {}
    for c in combos:
        k = str(_formula(c.regla))
        out[k] = out.get(k, 0) + 1
    return out


def envolventes() -> dict:
    env = _estado["env_piezas"] or {}
    return {p: e.como_dict() for p, e in env.items()}


def esfuerzos(barra: str, caso: str) -> str:
    """Esfuerzos por estación de una barra para una hipótesis o una combinación."""
    m = _modelo()
    if caso in m.combinaciones:
        factores = m.combinaciones[caso].factores
    elif caso in m.hipotesis:
        factores = {caso: 1.0}
    else:
        raise KeyError(f"No existe la hipótesis ni la combinación '{caso}'")
    est = m.esfuerzos_combinados(barra, factores)
    return json.dumps(
        {"barra": barra, "caso": caso, "estaciones": [{"x": e.posicion, **{k: round(getattr(e, k), 4) for k in ESFUERZOS}} for e in est]},
        ensure_ascii=False,
    )


def comparar(ruta_csv: str, tolerancia: float = 0.002) -> str:
    m = _modelo()
    r = comparar_con_cype(m, ruta_csv, tolerancia=tolerancia)
    propias = {tuple(sorted((k, round(v, 4)) for k, v in c.factores.items() if v)) for c in m.combinaciones.values()}
    from .importadores.cype3d.comparar import factores_de_nombre

    solo_cype = []
    for n in sorted(r.combinaciones_cype):
        try:
            f = factores_de_nombre(m, n)
        except (KeyError, ValueError):
            continue
        if tuple(sorted((k, round(v, 4)) for k, v in f.items() if v)) not in propias:
            solo_cype.append(n)
    out = {
        "combinaciones_cype": len(r.combinaciones_cype),
        "combinaciones_propias": len(m.combinaciones),
        "solo_en_cype": solo_cype[:50],
        "cantidad_solo_en_cype": len(solo_cype),
        "valores": r.valores,
        "fuera_de_redondeo": r.fuera_de_redondeo,
        "porcentaje": round(100 * r.fuera_de_redondeo / r.valores, 2) if r.valores else 0,
        "maxima": None,
        "por_barra": [{"barra": b, "dif": round(d, 4)} for b, d in sorted(r.por_barra.items(), key=lambda x: -x[1])],
        "no_interpretadas": r.no_interpretadas,
        "tolerancia": tolerancia,
    }
    if r.maxima:
        x = r.maxima
        out["maxima"] = {"barra": x.barra, "combinacion": x.combinacion, "posicion": round(x.posicion, 3), "esfuerzo": x.esfuerzo,
                         "superpuesto": round(x.superpuesto, 4), "cype": round(x.cype, 4), "dif": round(x.abs, 4)}
    _estado["control"] = out
    return json.dumps(out, ensure_ascii=False)


def modelo_json() -> str:
    return _modelo().model_dump_json(indent=1)


# --------------------------------------------------------------------------- diseño (antes del modelo)


def opciones_diseno() -> str:
    from .diseno.edificio import AZOTEAS, CERRAMIENTOS, USOS
    from .diseno.galpon import DESTINOS
    from .diseno.ubicacion import LOCALIDADES

    return json.dumps({"localidades": list(LOCALIDADES), "usos": {k: v[0] for k, v in USOS.items()},
                       "azoteas": {k: v[0] for k, v in AZOTEAS.items()}, "cerramientos": list(CERRAMIENTOS),
                       "destinos_galpon": {k: v[0] for k, v in DESTINOS.items()}}, ensure_ascii=False)


def predimensionar(datos_json: str) -> str:
    """{"tipo": "galpon_metalico" | "edificio_hormigon", ...datos}: predimensionado y disposiciones."""
    from dataclasses import fields

    from .diseno import edificio, galpon

    d = json.loads(datos_json)
    tipo = d.pop("tipo")
    mod, cls = (galpon, galpon.DatosGalpon) if tipo == "galpon_metalico" else (edificio, edificio.DatosEdificio)
    nombres = {f.name for f in fields(cls)}
    datos = cls(**{k: v for k, v in d.items() if k in nombres})
    r = mod.predimensionar(datos)
    _estado["diseno"] = r
    return json.dumps(r, ensure_ascii=False, default=str)
