"""Predimensionado de un galpón metálico de pórticos de alma llena a dos aguas.

Flujo: emplazamiento -> acciones (101, 102, 104) -> correas (C conformado) ->
pórtico (IPE en columnas y dinteles, análisis elástico lineal) -> elección de
la separación entre pórticos de menor peso de acero por m² -> disposiciones
(arriostramientos, tensores, límites de esbeltez y deformación).

Es un predimensionado: simplificaciones declaradas en `supuestos`. La
verificación final se hace en CYPE y con el verificador.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, asdict
from typing import Optional

from . import cargas as C
from .acero import CITAS as CITAS_ACERO, interaccion, phi_Mn, phi_Pn
from .citas import CRITERIO, Cita
from .perfiles import Perfil, catalogo_c, catalogo_ipe
from .portico import Barra, Portico, analizar
from .ubicacion import emplazamiento

E_KN = 2.0e8  # kN/m2
G_RAFAGA = 0.85  # 102-2025 art. 1.9 (estructura rígida)
CITA_G = Cita("CIRSOC 102-2025", "art. 1.9", "G = 0,85 para estructuras rígidas")
CITA_COMB = Cita("CIRSOC 101-2025", "art. 2.3.2")
CITA_SERV = Cita("CIRSOC 102-2025", "Apéndice B, art. B.4.2", "0,6D + 0,6W; D + 0,75(Lr ó S)")
CITA_FLECHAS = Cita("CIRSOC 301-2018", "Tabla L.3.1", "edificios industriales")


@dataclass
class DatosGalpon:
    localidad: str = "Córdoba (Capital)"
    luz: float = 20.0  # m (entre ejes de columnas)
    largo: float = 40.0  # m
    altura_alero: float = 6.0  # m
    pendiente: float = 10.0  # %
    exposicion: str = "C"
    categoria_riesgo: str = "II"
    peso_cubierta: float = 0.10  # kN/m² (chapa + aislación + fijaciones)
    peso_cerramiento: float = 0.10  # kN/m² (no cargado al pórtico: va por largueros a columnas)
    sep_correas_max: float = 1.5  # m (lo fija la chapa)
    bases: str = "articuladas"  # o "empotradas"
    acero_fy: float = 235.0  # MPa (F-24)
    cerrado: bool = True
    separaciones: list[float] = field(default_factory=lambda: [5.0, 6.0, 7.0, 7.5, 8.0, 9.0, 10.0])


def _rnd(x, n=3):
    return round(x, n) if isinstance(x, float) else x


# --------------------------------------------------------------------------- acciones


def acciones(d: DatosGalpon) -> dict:
    emp = emplazamiento(d.localidad, d.categoria_riesgo)
    theta = math.atan(d.pendiente / 100)
    f = d.luz / 2 * d.pendiente / 100
    h_media = d.altura_alero + f / 2
    qh = C.presion_dinamica(emp.V, h_media, d.exposicion)
    S = C.nieve_cubierta_plana(emp.pg)
    return {
        "emplazamiento": emp,
        "theta": theta,
        "flecha_cumbrera": f,
        "h_media": h_media,
        "qh": qh,
        "nieve": S,
    }


def _cp_cubierta_transversal(theta_deg: float, h: float, L: float) -> tuple[float, float, str]:
    """Cp medio en el faldón a barlovento y a sotavento, viento normal a la cumbrera (Figura 2.4-1)."""
    if theta_deg < 10:
        def cp(x):
            return C.cp_cubierta_paralela(x, h)
        n = 40
        bar = sum(cp((k + 0.5) * L / 2 / n) for k in range(n)) / n
        sot = sum(cp(L / 2 + (k + 0.5) * L / 2 / n) for k in range(n)) / n
        return bar, sot, "θ < 10°: valores según la distancia al borde a barlovento"
    # θ ≥ 10°, h/L ≤ 0,25 (succión): interpolación lineal de la tabla
    ang = [10, 15, 20, 25, 30, 35, 45]
    barv = [-0.7, -0.5, -0.3, -0.2, -0.2, 0.0, 0.0]
    t = min(max(theta_deg, 10), 45)
    for i in range(1, len(ang)):
        if t <= ang[i]:
            bar = barv[i - 1] + (barv[i] - barv[i - 1]) * (t - ang[i - 1]) / (ang[i] - ang[i - 1])
            break
    sot = -0.3 if t <= 10 else (-0.3 - 0.2 * (t - 10) / 5 if t <= 15 else (-0.5 - 0.1 * (t - 15) / 5 if t < 20 else -0.6))
    return bar, sot, "θ ≥ 10°, h/L ≤ 0,25: caso de succión"


# --------------------------------------------------------------------------- correas


def correas(d: DatosGalpon, s: float, a: float, acc: dict, peso_propio_extra: float = 0.0) -> dict:
    """Correa simplemente apoyada de luz s, separación a (m sobre el faldón)."""
    theta = acc["theta"]
    Fy = d.acero_fy
    At = s * a
    Lr = C.Lr_cubierta_liviana(At, d.pendiente) if d.peso_cubierta + 0.05 <= 0.5 else C.Lr_cubierta_pesada(At, d.pendiente)
    S = acc["nieve"]
    qh = acc["qh"]
    GCp_cc = -1.0  # componentes y revestimientos, zona interior de cubierta (aprox.)
    GCpi = 0.18 if d.cerrado else 0.55
    w_succion = qh * (GCp_cc - GCpi)  # kN/m² (negativo: hacia afuera)
    elegido = None
    for p in catalogo_c():
        D = d.peso_cubierta * a + p.peso * 9.81 / 1000  # kN/m de correa (sobre el faldón)
        Dn = D * math.cos(theta)  # componente normal al faldón
        Lr_n = Lr * a * math.cos(theta) ** 2  # Lr por proyección horizontal, llevado al faldón
        S_n = S * a * math.cos(theta) ** 2
        W_n = w_succion * a
        wu_grav = max(1.4 * Dn, 1.2 * Dn + 1.6 * max(Lr_n, S_n))
        wu_lev = 0.9 * Dn + 1.0 * W_n  # negativo = levantamiento
        Mu_g = wu_grav * s**2 / 8
        Mu_l = abs(min(wu_lev, 0.0)) * s**2 / 8
        phiMg = 0.9 * 0.85 * Fy * p.Sx / 1000  # sección efectiva ≈ 85 % de la bruta
        phiMl = 0.9 * 0.60 * Fy * p.Sx / 1000  # ala inferior comprimida, con tensores a los tercios
        I = p.Ix * 1e-8
        f_var = 5 * max(Lr_n, S_n) * s**4 / (384 * E_KN * I)
        f_tot = 5 * (Dn + max(Lr_n, S_n)) * s**4 / (384 * E_KN * I)
        ok = Mu_g <= phiMg and Mu_l <= phiMl and f_var <= s / 180 and f_tot <= s / 150
        if ok:
            elegido = {
                "perfil": p.dict(), "luz": s, "separacion": a, "At": At, "Lr": Lr, "S": S, "succion": w_succion,
                "Mu_gravitatorio": Mu_g, "phiMn_gravitatorio": phiMg, "Mu_levantamiento": Mu_l,
                "phiMn_levantamiento": phiMl, "flecha_variable": f_var, "limite_variable": s / 180,
                "flecha_total": f_tot, "limite_total": s / 150,
                "aprovechamiento": max(Mu_g / phiMg, Mu_l / phiMl, f_var / (s / 180), f_tot / (s / 150)),
            }
            break
    return elegido


# --------------------------------------------------------------------------- pórtico


def _geometria(d: DatosGalpon, acc: dict, col: Perfil, din: Perfil) -> Portico:
    L, H, f = d.luz, d.altura_alero, acc["flecha_cumbrera"]
    nudos = [(0.0, 0.0), (0.0, H), (L / 2, H + f), (L, H), (L, 0.0)]
    bc = lambda p: dict(E=E_KN, A=p.A * 1e-4, I=p.Ix * 1e-8)
    barras = [Barra(0, 1, **bc(col), nombre="columna izq."), Barra(1, 2, **bc(din), nombre="dintel izq."),
              Barra(2, 3, **bc(din), nombre="dintel der."), Barra(4, 3, **bc(col), nombre="columna der.")]
    giro = d.bases == "empotradas"
    return Portico(nudos, barras, {0: (True, True, giro), 4: (True, True, giro)})


def _local(p: Portico, ib: int, gx: float, gy: float) -> tuple[float, float]:
    b = p.barras[ib]
    (x1, y1), (x2, y2) = p.nudos[b.i], p.nudos[b.j]
    L = math.hypot(x2 - x1, y2 - y1)
    c, s = (x2 - x1) / L, (y2 - y1) / L
    return gx * c + gy * s, -gx * s + gy * c


def _casos(d: DatosGalpon, acc: dict, s: float, p: Portico, col: Perfil, din: Perfil, peso_correas_m2: float) -> dict:
    """Cargas por caso sobre el pórtico interior (kN/m locales por barra)."""
    theta = acc["theta"]
    c = math.cos(theta)
    At = s * d.luz / 2
    Lr = C.Lr_cubierta_liviana(At, d.pendiente) if d.peso_cubierta + peso_correas_m2 <= 0.5 else C.Lr_cubierta_pesada(At, d.pendiente)
    S = acc["nieve"]
    casos: dict[str, dict[int, tuple[float, float]]] = {}
    # D: cubierta + correas (por m² de faldón) + peso propio del pórtico
    g_din = (d.peso_cubierta + peso_correas_m2) * s + din.peso * 9.81 / 1000  # kN/m de dintel
    g_col = col.peso * 9.81 / 1000
    casos["D"] = {0: _local(p, 0, 0, -g_col), 3: _local(p, 3, 0, -g_col), 1: _local(p, 1, 0, -g_din), 2: _local(p, 2, 0, -g_din)}
    # Lr y S: por m² de proyección horizontal -> por m de dintel: × cos θ
    casos["Lr"] = {1: _local(p, 1, 0, -Lr * s * c), 2: _local(p, 2, 0, -Lr * s * c)}
    casos["S"] = {1: _local(p, 1, 0, -S * s * c), 2: _local(p, 2, 0, -S * s * c)}
    # Viento
    qh, h = acc["qh"], acc["h_media"]
    cp_bar, cp_sot, _ = _cp_cubierta_transversal(math.degrees(theta), h, d.luz)
    cp_pared_sot = C.cp_sotavento(d.luz / d.largo)
    GCpi = 0.18 if d.cerrado else 0.55
    for signo, nombre in ((1, "+"), (-1, "-")):
        gi = signo * GCpi
        p_bar = qh * (G_RAFAGA * 0.8 - gi)  # presión neta hacia adentro de la pared a barlovento
        p_sot = qh * (G_RAFAGA * cp_pared_sot - gi)
        r_bar = qh * (G_RAFAGA * cp_bar - gi)
        r_sot = qh * (G_RAFAGA * cp_sot - gi)
        # pared barlovento (x=0): normal interior +X; sotavento (x=L): normal interior -X
        casos[f"W transversal (GCpi {nombre})"] = {
            0: _local(p, 0, p_bar * s, 0), 3: _local(p, 3, -p_sot * s, 0),
            1: (0.0, -r_bar * s), 2: (0.0, -r_sot * s),  # en dinteles el eje local y apunta hacia afuera (arriba)
        }
        # viento paralelo a la cumbrera: paredes laterales -0,7, cubierta -0,9 (pórticos cerca del frontis)
        pl = qh * (G_RAFAGA * -0.7 - gi)
        rc = qh * (G_RAFAGA * -0.9 - gi)
        casos[f"W longitudinal (GCpi {nombre})"] = {
            0: _local(p, 0, pl * s, 0), 3: _local(p, 3, -pl * s, 0), 1: (0.0, -rc * s), 2: (0.0, -rc * s)}
    return casos, Lr


def _combinaciones(casos: list[str]) -> list[tuple[str, dict[str, float]]]:
    W = [c for c in casos if c.startswith("W")]
    out = [("1,4D", {"D": 1.4}), ("1,2D + 1,6Lr", {"D": 1.2, "Lr": 1.6}), ("1,2D + 1,6S", {"D": 1.2, "S": 1.6})]
    for w in W:
        out += [
            (f"1,2D + 1,6Lr + 0,5W ({w})", {"D": 1.2, "Lr": 1.6, w: 0.5}),
            (f"1,2D + 1,0W + 0,5Lr ({w})", {"D": 1.2, w: 1.0, "Lr": 0.5}),
            (f"0,9D + 1,0W ({w})", {"D": 0.9, w: 1.0}),
        ]
    return out


def analizar_portico(d: DatosGalpon, acc: dict, s: float, col: Perfil, din: Perfil, peso_correas_m2: float, a_correas: float) -> dict:
    p = _geometria(d, acc, col, din)
    casos, Lr = _casos(d, acc, s, p, col, din, peso_correas_m2)
    res = {k: analizar(p, v) for k, v in casos.items()}
    H, L = d.altura_alero, d.luz
    L_din = math.hypot(L / 2, acc["flecha_cumbrera"])
    Fy = d.acero_fy
    Kx_col = 1.2 if d.bases == "empotradas" else 2.0
    peor = {"columna": (0.0, None, None), "dintel": (0.0, None, None)}
    for nombre, fac in _combinaciones(list(casos)):
        for ib in range(4):
            es_col = ib in (0, 3)
            perf = col if es_col else din
            Lx = Kx_col * H if es_col else L_din
            Ly = H / 2 if es_col else 2 * a_correas
            Lb = Ly
            phiPn, _ = phi_Pn(perf, Lx, Ly, Fy)
            phiTn = 0.9 * Fy * perf.A / 10
            phiMn = phi_Mn(perf, Lb, Fy)
            for k in range(len(res["D"].esfuerzos[ib])):
                N = sum(f * res[c].esfuerzos[ib][k][1] for c, f in fac.items())
                M = sum(f * res[c].esfuerzos[ib][k][3] for c, f in fac.items())
                r = interaccion(-N, M, phiPn, phiMn, phiTn)
                clave = "columna" if es_col else "dintel"
                if r > peor[clave][0]:
                    peor[clave] = (r, nombre, {"N": -N, "M": M, "phiPn": phiPn, "phiMn": phiMn, "barra": p.barras[ib].nombre})
    # servicio: desplazamiento lateral del alero con 0,6W; flecha en cumbrera con D + 0,75(Lr ó S) y con Lr
    dx = max(abs(0.6 * res[c].desplazamientos[1][0]) for c in casos if c.startswith("W"))
    dy_var = abs(res["Lr"].desplazamientos[2][1])
    dy_tot = max(abs(res["D"].desplazamientos[2][1] + 0.75 * res[x].desplazamientos[2][1]) for x in ("Lr", "S"))
    serv = {
        "desplazamiento_alero": dx, "limite_alero": H / 150,
        "flecha_cumbrera_Lr": dy_var, "limite_Lr": L / 180,
        "flecha_cumbrera_total": dy_tot, "limite_total": L / 150,
    }
    reacciones: dict[str, tuple[float, str]] = {}
    for nombre, fac in _combinaciones(list(casos)):
        for n in (0, 4):
            Rx, Ry = (sum(f * res[c].reacciones[n][i] for c, f in fac.items()) for i in range(2))
            if "H" not in reacciones or abs(Rx) > abs(reacciones["H"][0]):
                reacciones["H"] = (abs(Rx), nombre)
            if "compresion" not in reacciones or Ry > reacciones["compresion"][0]:
                reacciones["compresion"] = (Ry, nombre)
            if "levantamiento" not in reacciones or Ry < reacciones["levantamiento"][0]:
                reacciones["levantamiento"] = (Ry, nombre)
    if reacciones["levantamiento"][0] > 0:
        del reacciones["levantamiento"]
    else:
        reacciones["levantamiento"] = (-reacciones["levantamiento"][0], reacciones["levantamiento"][1])
    return {"peor": peor, "servicio": serv, "Lr_portico": Lr, "reacciones": reacciones}


def _cumple(an: dict) -> bool:
    s = an["servicio"]
    return (an["peor"]["columna"][0] <= 1.0 and an["peor"]["dintel"][0] <= 1.0
            and s["desplazamiento_alero"] <= s["limite_alero"] and s["flecha_cumbrera_Lr"] <= s["limite_Lr"]
            and s["flecha_cumbrera_total"] <= s["limite_total"])


def disenar_portico(d: DatosGalpon, acc: dict, s: float, peso_correas_m2: float, a_correas: float) -> Optional[dict]:
    """Busca el par columna/dintel IPE de menor peso que cumple resistencia y servicio."""
    cat = catalogo_ipe()
    L_din = math.hypot(d.luz / 2, acc["flecha_cumbrera"])
    mejor = None
    for din in cat:
        for col in cat:
            peso = 2 * col.peso * d.altura_alero + 2 * din.peso * L_din
            if mejor and peso >= mejor["peso_kg"]:
                continue
            an = analizar_portico(d, acc, s, col, din, peso_correas_m2, a_correas)
            if _cumple(an):
                mejor = {"columna": col, "dintel": din, "peso_kg": peso, "analisis": an}
                break  # para este dintel, la primera columna que cumple es la más liviana
    return mejor


# --------------------------------------------------------------------------- conjunto


def predimensionar(d: DatosGalpon) -> dict:
    acc = acciones(d)
    theta = acc["theta"]
    L_faldon = d.luz / 2 / math.cos(theta)
    n_vanos = math.ceil(L_faldon / d.sep_correas_max)
    a = L_faldon / n_vanos
    n_correas = 2 * (n_vanos + 1) - 1  # una sola en cumbrera
    alternativas = []
    tramos = sorted({max(1, round(d.largo / s_obj)) for s_obj in d.separaciones}, reverse=True)
    for n_tramos in tramos:
        s = d.largo / n_tramos
        cor = correas(d, s, a, acc)
        if cor is None:
            alternativas.append({"separacion": s, "porticos": n_tramos + 1, "error": "ninguna correa C del catálogo alcanza"})
            continue
        peso_cor_m2 = cor["perfil"]["peso"] * 9.81 / 1000 / a  # kN/m² de faldón
        por = disenar_portico(d, acc, s, peso_cor_m2, a)
        if por is None:
            alternativas.append({"separacion": s, "porticos": n_tramos + 1, "error": "ningún IPE del catálogo alcanza"})
            continue
        n_port = n_tramos + 1
        kg_correas = cor["perfil"]["peso"] * d.largo * n_correas
        kg_porticos = por["peso_kg"] * n_port
        area = d.luz * d.largo
        alternativas.append({
            "separacion": s, "porticos": n_port, "correa": cor["perfil"]["nombre"], "columna": por["columna"].nombre,
            "dintel": por["dintel"].nombre, "kg_correas": kg_correas, "kg_porticos": kg_porticos,
            "kg_m2": (kg_correas + kg_porticos) / area, "_cor": cor, "_por": por,
        })
    validas = [x for x in alternativas if "kg_m2" in x]
    if not validas:
        raise ValueError("No se encontró una solución con los catálogos de perfiles: revisá luz, altura o cargas")
    opt = min(validas, key=lambda x: x["kg_m2"])
    cor, por = opt["_cor"], opt["_por"]
    an = por["analisis"]
    emp = acc["emplazamiento"]
    cp_bar, cp_sot, nota_cp = _cp_cubierta_transversal(math.degrees(theta), acc["h_media"], d.luz)
    resultado = {
        "tipo": "galpon_metalico",
        "datos": asdict(d),
        "emplazamiento": emp.dict(),
        "acciones": [
            {"nombre": "Cubierta (D)", "valor": d.peso_cubierta, "unidad": "kN/m²", "cita": Cita("CIRSOC 101-2025", "Tabla 3.1", "chapa, aislación y fijaciones: dato del proyecto").dict()},
            {"nombre": "Sobrecarga de mantenimiento Lr (pórtico)", "valor": an["Lr_portico"], "unidad": "kN/m²", "cita": C.CITA_LR_LIV.dict()},
            {"nombre": "Sobrecarga de mantenimiento Lr (correa)", "valor": cor["Lr"], "unidad": "kN/m²", "cita": C.CITA_LR_LIV.dict()},
            {"nombre": "Nieve pf", "valor": acc["nieve"], "unidad": "kN/m²", "cita": C.CITA_NIEVE.dict()},
            {"nombre": "Velocidad básica V", "valor": emp.V, "unidad": "m/s", "cita": emp.citas["V"].dict()},
            {"nombre": f"Presión dinámica qh (h = {acc['h_media']:.2f} m, exposición {d.exposicion})", "valor": acc["qh"], "unidad": "kN/m²", "cita": C.CITA_Q.dict()},
            {"nombre": "Cp cubierta barlovento / sotavento (medio)", "valor": f"{cp_bar:.2f} / {cp_sot:.2f}", "unidad": "", "cita": C.CITA_CP.dict(), "nota": nota_cp},
            {"nombre": "Cp pared sotavento", "valor": C.cp_sotavento(d.luz / d.largo), "unidad": "", "cita": C.CITA_CP.dict()},
            {"nombre": "(GCpi)", "valor": 0.18 if d.cerrado else 0.55, "unidad": "±", "cita": C.CITA_GCPI.dict()},
        ],
        "geometria": {"luz": d.luz, "largo": d.largo, "altura_alero": d.altura_alero, "altura_cumbrera": d.altura_alero + acc["flecha_cumbrera"],
                      "pendiente": d.pendiente, "angulo": math.degrees(theta), "separacion_porticos": opt["separacion"],
                      "porticos": opt["porticos"], "correas_por_faldon": n_vanos + 1, "separacion_correas": a},
        "propuesta": {
            "correa": {k: _rnd(v) for k, v in cor.items()},
            "columna": por["columna"].dict(), "dintel": por["dintel"].dict(),
            "verificacion_columna": {"cociente": an["peor"]["columna"][0], "combinacion": an["peor"]["columna"][1], **{k: _rnd(v) for k, v in an["peor"]["columna"][2].items()}},
            "verificacion_dintel": {"cociente": an["peor"]["dintel"][0], "combinacion": an["peor"]["dintel"][1], **{k: _rnd(v) for k, v in an["peor"]["dintel"][2].items()}},
            "servicio": {k: _rnd(v, 4) for k, v in an["servicio"].items()},
            "reacciones_base": {k: {"valor": _rnd(v[0], 2), "combinacion": v[1]} for k, v in an["reacciones"].items()},
            "kg_m2": opt["kg_m2"], "kg_total": opt["kg_correas"] + opt["kg_porticos"],
        },
        "alternativas": [{k: (_rnd(v, 2) if isinstance(v, float) else v) for k, v in x.items() if not k.startswith("_")} for x in alternativas],
        "disposiciones": disposiciones(d, acc, opt),
        "supuestos": [
            "Pórtico interior a dos aguas, dinteles y columnas IPE de sección constante (sin cartelas); análisis elástico de 1er orden.",
            "Columnas: longitud de pandeo en el plano 2,0·H con bases articuladas (1,2·H empotradas); fuera del plano y para pandeo lateral, H/2 (puntal o riostra a media altura).",
            "Dinteles: fuera del plano y pandeo lateral, 2 veces la separación de correas (riostras de ala inferior cada dos correas).",
            "Correas simplemente apoyadas; sección efectiva ≈ 85 % de la bruta con cargas gravitatorias y 60 % con levantamiento (tensores a los tercios). Succión de componentes y revestimientos (GCp) = -1,0, zona interior.",
            "Viento: procedimiento direccional del SPRFV (102-2025 Cap. 2), viento normal y paralelo a la cumbrera, (GCpi) ±0,18. Ke = 1, Kzt = 1, Kd = 0,85.",
            "Combinaciones de 101-2025 art. 2.3.2 con W de nivel último (1,0W).",
        ],
        "citas_acero": {k: v.dict() for k, v in CITAS_ACERO.items()},
        "avisos": emp.avisos + ([] if math.degrees(theta) < 10 else ["Pendiente ≥ 10°: revisar también el caso de presión positiva en el faldón a barlovento (Figura 2.4-1)."]),
    }
    return resultado


def disposiciones(d: DatosGalpon, acc: dict, opt: dict) -> list[dict]:
    qh = acc["qh"]
    f = acc["flecha_cumbrera"]
    A_frontis = d.luz * d.altura_alero + d.luz * f / 2
    F_long = qh * G_RAFAGA * (0.8 + 0.5) * A_frontis  # kN, viento sobre el frontis (barlovento + sotavento)
    # se reparte entre 2 paños arriostrados (cubierta) -> cada cruz toma la mitad; diagonal a tracción
    n_cruces = 2
    diag_L = math.hypot(opt["separacion"], d.luz / 2 / max(1, 2))
    ang = math.atan2(d.luz / 4, opt["separacion"])
    T_diag = 1.0 * F_long / 2 / n_cruces / math.cos(ang)
    # barra redonda roscada: φ Rn = 0,75·Fu·0,75·Ag (rosca) con Fu = 370 MPa (F-24)
    Ag_req = T_diag * 10 / (0.75 * 370 * 0.75)  # cm²
    diam = next((dd for dd in (10, 12, 16, 20, 25, 32) if math.pi * (dd / 10) ** 2 / 4 >= Ag_req), 32)
    s = opt["separacion"]
    out = [
        {"titulo": "Separación entre pórticos", "texto": f"{s:.2f} m ({opt['porticos']} pórticos): es la de menor peso de acero por m² entre las alternativas analizadas.", "cita": CRITERIO.dict()},
        {"titulo": "Arriostramiento de cubierta", "texto": f"Cruces de San Andrés en los paños extremos (o en el segundo paño, para no interferir con el frontis), formando una viga de viento con las correas como montantes. Fuerza de viento sobre cada frontis ≈ {F_long:.1f} kN; diagonal ≈ {T_diag:.1f} kN a tracción → barra redonda de {diam} mm como mínimo (roscada en los extremos).", "cita": Cita("CIRSOC 301-2018", "art. D.1 y D.2", "barras redondas solo a tracción, con pretensión").dict()},
        {"titulo": "Arriostramiento lateral", "texto": "Cruces verticales entre columnas en los mismos paños que la cubierta, para llevar la reacción de la viga de viento a fundación.", "cita": CRITERIO.dict()},
        {"titulo": "Puntales", "texto": "Puntal de alero y de cumbrera continuos en todo el largo (pueden ser correas reforzadas) para transmitir la fuerza longitudinal a los paños arriostrados.", "cita": CRITERIO.dict()},
        {"titulo": "Tensores en correas", "texto": f"Tensores a los tercios de la luz de las correas ({s / 3:.2f} m) para controlar el pandeo lateral y tomar la componente paralela al faldón.", "cita": Cita("CIRSOC 303-2009", "correas de chapa conformada").dict()},
        {"titulo": "Riostras de ala inferior", "texto": f"Riostras (\"rodillas\") desde las correas al ala inferior del dintel cada dos correas ({2 * opt['_cor']['separacion']:.2f} m) y en la columna a media altura: son las longitudes de pandeo supuestas en el predimensionado.", "cita": CITAS_ACERO["flexion"].dict()},
        {"titulo": "Esbeltez de barras", "texto": "Barras comprimidas kL/r ≤ 200; traccionadas kL/r ≤ 300 (salvo barras redondas pretensadas).", "cita": CITAS_ACERO["esbeltez_c"].dict()},
        {"titulo": "Deformaciones", "texto": "Desplazamiento del alero con viento ≤ H/150; flecha de cubierta flexible ≤ L/150 total y ≤ L/180 por sobrecarga.", "cita": CITA_FLECHAS.dict()},
        {"titulo": "Bases", "texto": ("Bases articuladas: fundaciones más chicas, a cambio de pórticos algo más pesados. Probá «empotradas» si el suelo es bueno y querés bajar el peso del acero." if d.bases == "articuladas" else "Bases empotradas: pórtico más liviano y rígido, pero la fundación toma momento."), "cita": CRITERIO.dict()},
    ]
    zona = acc["emplazamiento"].zona_sismica
    if zona:
        out.append({"titulo": "Sismo", "texto": f"Zona sísmica {zona}: en naves livianas de acero suele gobernar el viento, pero hay que verificar el sismo (103-I-2018) y los requisitos de ductilidad de 103-IV para el sistema elegido.", "cita": Cita("INPRES-CIRSOC 103 Parte I-2018", "y Parte IV-2005").dict()})
    return out
