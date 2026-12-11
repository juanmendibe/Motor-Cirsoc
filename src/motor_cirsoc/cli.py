"""Línea de comandos.

Flujo típico con un modelo de CYPE 3D:

    motor-cirsoc importar-cype3d "Muestras CYPE/CYPE 3D" --ifc Estructura.ifc -o galpon.json
    motor-cirsoc planilla galpon.json -o parametros.xlsx        # revisar y completar en Excel
    motor-cirsoc combinar galpon.json -p parametros.xlsx         # combinaciones 101-2025
    motor-cirsoc comparar-cype galpon.json "Muestras CYPE/CYPE 3D/Barras - Combinaciones.csv"
    motor-cirsoc resumen galpon.json
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .acciones.clasificar import es_viento_generador_cype
from .acciones.combinaciones import generar
from .importadores.cype3d import importar_cype3d
from .importadores.cype3d.comparar import comparar_con_cype
from .modelo import Modelo, TipoAccion
from .parametros import aplicar, generar_planilla, leer_planilla


def _importar(a) -> int:
    modelo = importar_cype3d(a.carpeta, a.ifc, nombre=a.nombre or "")
    modelo.guardar(a.salida)
    print(f"Modelo guardado en {a.salida}")
    _imprimir_resumen(modelo)
    return 0


def _planilla(a) -> int:
    modelo = Modelo.cargar(a.modelo)
    sugerido = "servicio" if any(es_viento_generador_cype(h) for h in modelo.hipotesis) else None
    generar_planilla(modelo, a.salida, viento_sugerido=sugerido)
    print(f"Planilla de parámetros en {a.salida}. Revisar las celdas amarillas.")
    return 0


def _combinar(a) -> int:
    modelo = Modelo.cargar(a.modelo)
    params = leer_planilla(a.parametros)
    aplicar(modelo, params, a.parametros)
    excluyentes = {TipoAccion(t) for t in params.tipos_excluyentes}
    combos = generar(
        modelo.hipotesis.values(), f1=params.f1, excluyentes=excluyentes, viento_servicio=params.viento_servicio
    )
    modelo.combinaciones = {c.nombre: c for c in combos}
    modelo.guardar(a.salida or a.modelo)
    print(f"{len(combos)} combinaciones ELU (CIRSOC 101-2025 art. 2.3.2), viento {params.viento}, f1 = {params.f1:g}")
    if a.listar:
        for c in combos:
            print(f"  {c.nombre}  {c.regla}")
    return 0


def _comparar(a) -> int:
    modelo = Modelo.cargar(a.modelo)
    r = comparar_con_cype(modelo, a.combinaciones_csv, tolerancia=a.tolerancia)
    print(f"Combinaciones de CYPE: {len(r.combinaciones_cype)}; valores comparados: {r.valores}")
    if r.no_interpretadas:
        print("No interpretadas:")
        for n in r.no_interpretadas:
            print("  " + n)
    pct = 100 * r.fuera_de_redondeo / r.valores if r.valores else 0
    print(f"Fuera del redondeo de CYPE (+{a.tolerancia:g}): {r.fuera_de_redondeo} ({pct:.1f} %)")
    if r.maxima:
        m = r.maxima
        print(
            f"Máxima diferencia: {m.abs:.3f} en {m.esfuerzo} de la barra {m.barra}, x = {m.posicion:.3f} m, "
            f"{m.combinacion} (superpuesto {m.superpuesto:.3f}, CYPE {m.cype:.3f})"
        )
        for b, d in sorted(r.por_barra.items(), key=lambda x: -x[1])[:10]:
            print(f"  {b}: {d:.3f}")
    return 0


def _resumen(a) -> int:
    _imprimir_resumen(Modelo.cargar(a.modelo))
    return 0


def _imprimir_resumen(modelo: Modelo) -> None:
    print(f"{modelo.nombre} · {modelo.programa_origen}")
    print(
        f"  {len(modelo.nudos)} nudos, {len(modelo.barras)} barras, {len(modelo.piezas)} piezas, "
        f"{len(modelo.secciones)} secciones, {len(modelo.materiales)} materiales, "
        f"{len(modelo.hipotesis)} hipótesis, {len(modelo.combinaciones)} combinaciones"
    )
    for p in modelo.piezas.values():
        print(f"  Pieza {p.nombre:10s} {p.tipo_ifc or '':10s} {p.seccion or '?':14s} {p.material or '?':6s} barras {', '.join(p.barras)}")
    if modelo.avisos:
        print("Avisos:")
        for av in modelo.avisos:
            print("  - " + av)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="motor-cirsoc", description="Verificador CIRSOC sobre modelos de CYPE")
    sub = ap.add_subparsers(dest="comando", required=True)

    p = sub.add_parser("importar-cype3d", help="Importa CSV (+ IFC) de CYPE 3D al modelo neutral JSON")
    p.add_argument("carpeta", help="Carpeta con los CSV exportados por CYPE 3D")
    p.add_argument("--ifc", help="IFC de la estructura (BIMserver.center)")
    p.add_argument("--nombre", help="Nombre de la obra")
    p.add_argument("-o", "--salida", default="modelo.json")
    p.set_defaults(func=_importar)

    p = sub.add_parser("planilla", help="Genera la planilla Excel de parámetros a partir del modelo")
    p.add_argument("modelo")
    p.add_argument("-o", "--salida", default="parametros.xlsx")
    p.set_defaults(func=_planilla)

    p = sub.add_parser("combinar", help="Aplica la planilla y genera las combinaciones de 101-2025")
    p.add_argument("modelo")
    p.add_argument("-p", "--parametros", required=True)
    p.add_argument("-o", "--salida", help="JSON de salida (por defecto sobrescribe el modelo)")
    p.add_argument("--listar", action="store_true")
    p.set_defaults(func=_combinar)

    p = sub.add_parser("comparar-cype", help="Compara la superposición de hipótesis con las combinaciones de CYPE")
    p.add_argument("modelo")
    p.add_argument("combinaciones_csv")
    p.add_argument("--tolerancia", type=float, default=0.002)
    p.set_defaults(func=_comparar)

    p = sub.add_parser("resumen", help="Muestra el contenido del modelo y los avisos")
    p.add_argument("modelo")
    p.set_defaults(func=_resumen)

    a = ap.parse_args(argv)
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
