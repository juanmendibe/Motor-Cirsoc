"""Predimensionado de un edificio de pórticos de hormigón armado con losas macizas.

Entradas: emplazamiento, destino (sobrecarga de 101-2025 Tabla 4.1), pisos,
grilla de luces en x e y, materiales y tensión admisible del suelo.
Salidas: espesor de losas, altura y ancho de vigas, columnas por tipo
(esquina, borde, interior), zapatas, disposiciones y una comparación de
alternativas de entrepiso (losa con vigas vs losa sin vigas) por consumo de
hormigón.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field

from .citas import CRITERIO, Cita
from .ubicacion import emplazamiento

GAMMA_HA = 25.0  # kN/m3, 101-2025 Tabla 3.1 (hormigón armado)

USOS = {  # destino: (L kN/m², cita)
    "Vivienda": (2.0, "Tabla 4.1, usos residenciales: salas y habitaciones privadas"),
    "Oficinas": (2.5, "Tabla 4.1, oficinas"),
    "Escuela (aulas)": (3.0, "Tabla 4.1, escuelas: aulas"),
    "Hospital (habitaciones)": (2.0, "Tabla 4.1, hospitales: habitaciones para pacientes"),
    "Comercio (planta baja)": (5.0, "Tabla 4.1, comercios: venta minorista, planta baja"),
    "Comercio (pisos superiores)": (4.0, "Tabla 4.1, comercios: venta minorista, pisos superiores"),
    "Garaje (autos)": (2.0, "Tabla 4.1, garajes: sólo vehículos de pasajeros (ver art. 4.10)"),
    "Depósito liviano": (6.0, "Tabla 4.1, depósitos: liviano"),
}
L_AZOTEA = (1.0, "Tabla 4.1, azoteas inaccesibles")

CIT = {
    "losa_2d": Cita("CIRSOC 201-2025", "Tabla 8.3.1.2", "losas en dos direcciones con vigas, αfm > 2,0: ec. (d), mínimo 90 mm"),
    "losa_1d": Cita("CIRSOC 201-2025", "Tabla 7.3.1.1", "losas en una dirección"),
    "losa_sv": Cita("CIRSOC 201-2025", "Tabla 8.3.1.1 y art. 8.3.1.1", "losas sin vigas interiores, mínimo 120 mm sin ábacos"),
    "viga": Cita("CIRSOC 201-2025", "Tabla 9.3.1.1", "fy = 420 MPa, hormigón de peso normal"),
    "viga_b": Cita("INPRES-CIRSOC 103 Parte II-2021", "art. 2.2.1", "bw ≥ 180 mm; Ln/bw ≤ 25; Ln·hb/bw² ≤ 100"),
    "col_b": Cita("INPRES-CIRSOC 103 Parte II-2021", "art. 2.3.1", "bc ≥ 200 mm; Ln/bc ≤ 25"),
    "col_axil_sis": Cita("INPRES-CIRSOC 103 Parte II-2021", "art. 2.3.4.3.2", "Pu ≤ 0,70 φ Pn"),
    "col_axil": Cita("CIRSOC 201-2025", "Tabla 22.4.2.1 y art. 21.2.2", "Pn,máx = 0,80 Po con estribos; φ = 0,65"),
    "cuantia": Cita("CIRSOC 201-2025", "art. 10.6.1.1", "0,01 Ag ≤ Ast ≤ 0,08 Ag"),
    "zapata_h": Cita("CIRSOC 201-2025", "art. 13.3.1.2", "altura efectiva de la armadura inferior ≥ 150 mm"),
    "recub": Cita("CIRSOC 201-2025", "Tabla 20.5.1.3.1"),
    "fc": Cita("CIRSOC 201-2025", "Tabla 19.2.1.1", "f'c ≥ 20 MPa en general; 25 MPa en pórticos especiales"),
    "tabiques": Cita("CIRSOC 101-2025", "art. 4.3.2", "elementos divisorios ≥ 0,75 kN/m²"),
    "peso_ha": Cita("CIRSOC 101-2025", "Tabla 3.1", "hormigón armado 25 kN/m³"),
    "comb": Cita("CIRSOC 101-2025", "art. 2.3.2"),
}


@dataclass
class DatosEdificio:
    localidad: str = "Córdoba (Capital)"
    uso: str = "Vivienda"
    pisos: int = 4
    altura_piso: float = 3.0  # m
    luces_x: list[float] = field(default_factory=lambda: [5.0, 5.0, 5.0])
    luces_y: list[float] = field(default_factory=lambda: [4.5, 4.5])
    fc: float = 25.0  # MPa
    fy: float = 420.0  # MPa
    terminaciones: float = 1.5  # kN/m² (contrapiso, piso, cielorraso)
    tabiques: float = 1.0  # kN/m²
    q_adm: float = 150.0  # kPa, tensión admisible del suelo (del estudio geotécnico)


def _arriba(x: float, paso: float) -> float:
    return round(math.ceil(round(x / paso, 6)) * paso, 3)


def _factor_fy(fy: float) -> float:
    return 0.4 + fy / 700  # 201-2025 art. 7.3.1.1.1 / 9.3.1.1.1


def _cond(i: int, n: int) -> tuple[str, float]:
    if n == 1:
        return "simplemente apoyada", 16
    if i in (0, n - 1):
        return "un extremo continuo", 18.5
    return "ambos extremos continuos", 21


def vigas(luces: list[float], fy: float, zona: int | None) -> list[dict]:
    out = []
    for i, l in enumerate(luces):
        cond, div = _cond(i, len(luces))
        h = l / div * _factor_fy(fy)
        h_adop = max(_arriba(h, 0.05), 0.30)
        b = max(0.20, _arriba(h_adop / 2.5, 0.05))
        if zona:
            # 103-II-2021 art. 2.2.1: Ln/bw ≤ 25 y Ln·hb/bw² ≤ 100 (Ln ≈ l - 0,30 m)
            Ln = l - 0.30
            while Ln / b > 25 or Ln * h_adop / b**2 > 100:
                b += 0.05
        out.append({"luz": l, "condicion": cond, "h_min": h, "h": h_adop, "b": b, "cita": CIT["viga"].dict()})
    return out


def losas(lx_list: list[float], ly_list: list[float], fy: float, b_vigas: float) -> list[dict]:
    out = []
    for i, lx in enumerate(lx_list):
        for j, ly in enumerate(ly_list):
            corto, largo = sorted((lx, ly))
            ln_largo, ln_corto = largo - b_vigas, corto - b_vigas
            beta = ln_largo / ln_corto
            borde = i in (0, len(lx_list) - 1) or j in (0, len(ly_list) - 1)
            if beta <= 2:
                h = max(ln_largo * 1000 * (0.8 + fy / 1400) / (36 + 9 * beta), 90) / 1000
                tipo, cita = "dos direcciones", CIT["losa_2d"]
            else:
                n_cont = (0 < i < len(lx_list) - 1) if lx < ly else (0 < j < len(ly_list) - 1)
                div = 28 if n_cont else 24
                h = corto / div * _factor_fy(fy)
                tipo, cita = "una dirección", CIT["losa_1d"]
            out.append({"panel": f"{i + 1}-{j + 1}", "lx": lx, "ly": ly, "beta": beta, "tipo": tipo, "borde": borde,
                        "h_min": h, "cita": cita.dict()})
    return out


def predimensionar(d: DatosEdificio) -> dict:
    if d.uso not in USOS:
        raise ValueError(f"Destino desconocido: {d.uso}")
    emp = emplazamiento(d.localidad)
    zona = emp.zona_sismica
    L, citaL = USOS[d.uso]

    vx = vigas(d.luces_x, d.fy, zona)
    vy = vigas(d.luces_y, d.fy, zona)
    b_v = max(v["b"] for v in vx + vy)
    ls = losas(d.luces_x, d.luces_y, d.fy, b_v)
    h_losa = max(0.10, _arriba(max(x["h_min"] for x in ls), 0.01))  # 100 mm mínimo práctico (criterio)

    # cargas por m² de planta
    peso_losa = h_losa * GAMMA_HA
    Lx, Ly = sum(d.luces_x), sum(d.luces_y)
    long_vigas = Lx * (len(d.luces_y) + 1) + Ly * (len(d.luces_x) + 1)
    vol_vigas = sum(v["b"] * (v["h"] - h_losa) * v["luz"] for v in vx) * (len(d.luces_y) + 1) + sum(
        v["b"] * (v["h"] - h_losa) * v["luz"] for v in vy) * (len(d.luces_x) + 1)
    peso_vigas = vol_vigas * GAMMA_HA / (Lx * Ly)
    D_piso = peso_losa + peso_vigas + d.terminaciones + d.tabiques
    D_azotea = peso_losa + peso_vigas + d.terminaciones + 1.0  # azotea: contrapiso de pendiente + aislación (criterio)

    # columnas: área tributaria por tipo
    def trib(luces, k):
        izq = luces[k - 1] / 2 if k > 0 else 0
        der = luces[k] / 2 if k < len(luces) else 0
        return izq + der

    tipos: dict[str, dict] = {}
    for i in range(len(d.luces_x) + 1):
        for j in range(len(d.luces_y) + 1):
            bx = i in (0, len(d.luces_x))
            by = j in (0, len(d.luces_y))
            t = "esquina" if bx and by else ("borde" if bx or by else "interior")
            A = trib(d.luces_x, i) * trib(d.luces_y, j)
            if t not in tipos or A > tipos[t]["area_tributaria"]:
                tipos[t] = {"area_tributaria": A, "cantidad": 0}
            tipos[t]["cantidad"] += 1

    fc, fy, rho, phi = d.fc, d.fy, 0.01, 0.65
    sigma = 0.85 * fc * (1 - rho) + fy * rho  # MPa
    columnas = []
    lado_max = 0.0
    for t, info in tipos.items():
        A = info["area_tributaria"]
        n = d.pisos
        D_tot = A * (D_piso * (n - 1) + D_azotea)
        L_tot = A * (L * (n - 1) + L_AZOTEA[0])
        Pu = max(1.4 * D_tot, 1.2 * D_tot + 1.6 * L_tot)  # kN
        Ag_g = Pu / (0.80 * phi * sigma * 1000)  # m²
        Pu_s = 1.2 * D_tot + 0.5 * L_tot
        Ag_s = Pu_s / (0.70 * phi * sigma * 1000) if zona else 0.0
        Ag = max(Ag_g, Ag_s) * 1.3  # reserva para flexión (criterio)
        lado = max(0.20 if zona else 0.20, _arriba(math.sqrt(Ag), 0.05), b_v)
        Ln = d.altura_piso - max(v["h"] for v in vx + vy)
        while zona and Ln / lado > 25:
            lado += 0.05
        lado_max = max(lado_max, lado)
        Ps = D_tot + L_tot  # servicio, para la zapata
        B = _arriba(math.sqrt(Ps / d.q_adm * 1.10), 0.05)  # +10 % por peso propio de zapata y suelo (criterio)
        h_z = max(0.15 + 0.055 + 0.016, (B - lado) / 4)
        h_z = max(0.30, _arriba(h_z, 0.05))
        columnas.append({
            "tipo": t, "cantidad": info["cantidad"], "area_tributaria": A, "Pu_gravitatorio": Pu, "Pu_sismico": Pu_s if zona else None,
            "Ag_requerida_cm2": Ag * 1e4, "lado": lado, "P_servicio": Ps, "zapata_B": B, "zapata_h": h_z,
            "nivel_axil": Pu / (lado**2 * fc * 1000),
        })

    # alternativa: losa sin vigas interiores (con vigas de borde), Tabla 8.3.1.1 para fy = 420
    luz_max = max(d.luces_x + d.luces_y)
    ln = luz_max - lado_max
    h_sv = max(0.12, _arriba(max(ln / 30, ln / 33), 0.01))  # exteriores sin vigas de borde: ln/30
    vol_cv = h_losa + vol_vigas / (Lx * Ly)
    vol_sv = h_sv
    alternativas = [
        {"nombre": "Losa maciza con vigas en todos los ejes", "espesor": h_losa, "hormigon_m3_m2": vol_cv,
         "nota": "Más liviana y rígida a sismo (pórticos completos); más encofrado.", "cita": CIT["losa_2d"].dict()},
        {"nombre": "Losa sin vigas interiores (placa plana)", "espesor": h_sv, "hormigon_m3_m2": vol_sv,
         "nota": "Encofrado simple y menos altura de piso, pero hay que verificar punzonado y, en zona sísmica, el sistema resistente lateral (tabiques).",
         "cita": CIT["losa_sv"].dict()},
    ]

    disp = [
        {"titulo": "Hormigón", "texto": f"f'c = {fc:g} MPa. Mínimo 20 MPa en general y 25 MPa en pórticos especiales.", "cita": CIT["fc"].dict()},
        {"titulo": "Losas", "texto": f"Espesor uniforme {h_losa * 100:.0f} cm (el mayor de los paneles). Con vigas en todos los bordes se supone αfm > 2; si alguna viga queda chata, revisar la ec. (b).", "cita": CIT["losa_2d"].dict()},
        {"titulo": "Vigas", "texto": "Alturas por luz y continuidad; ancho mínimo y esbeltez lateral según 103-II-2021.", "cita": CIT["viga_b"].dict()},
        {"titulo": "Columnas", "texto": "Cuantía entre 1 % y 8 % (se predimensionó con 1 %). Sección ≥ 20 cm y ≥ ancho de las vigas que llegan.", "cita": CIT["cuantia"].dict()},
        {"titulo": "Recubrimientos", "texto": "Fundaciones sobre hormigón de limpieza 55/60 mm; contra el suelo o a la intemperie 40/45 mm (db ≤ 16); vigas y columnas interiores 35/40 mm en la armadura principal; losas 25/30 mm (con / sin control de ejecución).", "cita": CIT["recub"].dict()},
        {"titulo": "Zapatas", "texto": f"Con q adm = {d.q_adm:g} kPa (del estudio de suelos). Altura útil ≥ 15 cm y altura total ≥ (B − c)/4 para que sea rígida.", "cita": CIT["zapata_h"].dict()},
        {"titulo": "Tabiques", "texto": f"Carga de tabiques {d.tabiques:g} kN/m² (mínimo 0,75 kN/m² si se pueden reubicar).", "cita": CIT["tabiques"].dict()},
    ]
    if zona:
        disp.append({"titulo": "Sismo", "texto": f"Zona sísmica {zona}: pórticos en las dos direcciones, planta y altura lo más regulares posible, columnas con Pu ≤ 0,70 φ Pn, y verificar distorsiones de piso con 103-I-2018.", "cita": CIT["col_axil_sis"].dict()})

    return {
        "tipo": "edificio_hormigon",
        "datos": asdict(d),
        "emplazamiento": emp.dict(),
        "acciones": [
            {"nombre": f"Sobrecarga L ({d.uso})", "valor": L, "unidad": "kN/m²", "cita": Cita("CIRSOC 101-2025", citaL).dict()},
            {"nombre": "Sobrecarga de azotea", "valor": L_AZOTEA[0], "unidad": "kN/m²", "cita": Cita("CIRSOC 101-2025", L_AZOTEA[1]).dict()},
            {"nombre": "Peso propio de losa", "valor": peso_losa, "unidad": "kN/m²", "cita": CIT["peso_ha"].dict()},
            {"nombre": "Peso de vigas (repartido)", "valor": peso_vigas, "unidad": "kN/m²", "cita": CIT["peso_ha"].dict()},
            {"nombre": "Terminaciones", "valor": d.terminaciones, "unidad": "kN/m²", "cita": Cita("CIRSOC 101-2025", "Tabla 3.1", "dato del proyecto").dict()},
            {"nombre": "Tabiques", "valor": d.tabiques, "unidad": "kN/m²", "cita": CIT["tabiques"].dict()},
            {"nombre": "D total por piso", "valor": D_piso, "unidad": "kN/m²", "cita": CRITERIO.dict()},
        ],
        "propuesta": {
            "losa": {"espesor": h_losa, "paneles": ls},
            "vigas_x": vx, "vigas_y": vy,
            "columnas": columnas,
            "hormigon_m3_m2": vol_cv + sum(c["lado"] ** 2 * d.altura_piso * c["cantidad"] for c in columnas) / (Lx * Ly),
        },
        "alternativas": alternativas,
        "disposiciones": disp,
        "supuestos": [
            "Cargas gravitatorias por área tributaria (sin continuidad), 1,2D + 1,6L para resistencia axial y 1,2D + 0,5L para el límite axial sísmico.",
            "Columnas: cuantía 1 % y 30 % de reserva de sección para los momentos (criterio de predimensionado).",
            "Losas macizas con vigas en todos los ejes (αfm > 2). Vigas con alturas de Tabla 9.3.1.1: si soportan mampostería o elementos frágiles, verificar flechas (art. 9.3.2).",
            "Zapatas aisladas centradas, carga de servicio D + L, +10 % por peso propio y suelo.",
        ],
        "avisos": emp.avisos,
    }
