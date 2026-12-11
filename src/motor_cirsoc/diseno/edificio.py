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

# destino: (Lo kN/m², texto de 101-2025 Tabla 4.1, reducible por art. 4.7)
USOS = {
    "Vivienda": (2.0, "Tabla 4.1, usos residenciales: salas y habitaciones privadas", True),
    "Vivienda (áreas comunes y pasillos)": (5.0, "Tabla 4.1, usos residenciales: salas y áreas comunes", False),
    "Hotel (habitaciones)": (2.0, "Tabla 4.1, usos residenciales (hoteles): habitaciones privadas", True),
    "Oficinas": (2.5, "Tabla 4.1, oficinas", True),
    "Oficinas con piso técnico de computación": (5.0, "Tabla 4.1, sistemas de piso técnico: computación", True),
    "Escuela (aulas)": (3.0, "Tabla 4.1, escuelas: aulas", True),
    "Hospital (habitaciones y consultorios)": (2.0, "Tabla 4.1, hospitales: habitaciones, consultorios", True),
    "Hospital (quirófanos y laboratorios)": (3.0, "Tabla 4.1, hospitales: quirófanos, laboratorios", True),
    "Biblioteca (salas de lectura)": (3.0, "Tabla 4.1, bibliotecas: salas de lectura", True),
    "Comercio minorista (pisos superiores)": (4.0, "Tabla 4.1, comercios: venta minorista, pisos superiores", True),
    "Comercio mayorista": (6.0, "Tabla 4.1, comercios: venta mayorista (nota a)", False),
    "Restaurante / salón comedor": (5.0, "Tabla 4.1, restaurantes y salones comedor (nota a)", False),
    "Salón de reunión (asientos fijos)": (3.0, "Tabla 4.1, áreas de reunión: asientos fijos (nota a)", False),
    "Salón de reunión / fiestas (sin asientos fijos)": (5.0, "Tabla 4.1, áreas de reunión y salones de fiesta (nota a)", False),
    "Gimnasio": (5.0, "Tabla 4.1, gimnasios (nota a)", False),
    "Templo": (5.0, "Tabla 4.1, templos", False),
    "Garaje (autos)": (2.0, "Tabla 4.1, garajes: sólo vehículos de pasajeros (nota a; ver art. 4.10)", False),
    "Depósito liviano": (6.0, "Tabla 4.1, depósitos: liviano (nota a)", False),
    "Depósito pesado": (12.0, "Tabla 4.1, depósitos: pesado (nota a; art. 4.13)", False),
    "Archivo": (7.0, "Tabla 4.1, archivos (usar cargas reales si son mayores)", False),
    "Fábrica (manufactura liviana)": (6.0, "Tabla 4.1, fábricas: manufactura liviana (nota a)", False),
}
AZOTEAS = {  # tipo: (L kN/m², texto, D adicional kN/m² de criterio)
    "Inaccesible": (1.0, "Tabla 4.1, azoteas inaccesibles", 1.0),
    "Accesible privadamente": (3.0, "Tabla 4.1, azoteas accesibles privadamente", 1.5),
    "Terraza donde se reúnen personas": (5.0, "Tabla 4.1, azoteas donde pueden congregarse personas", 1.5),
    "Terraza jardín": (5.0, "Tabla 4.1, cubiertas utilizadas para jardines", 4.0),
}
L_BALCON = (5.0, "Tabla 4.1, balcones: viviendas en general")
CERRAMIENTOS = {  # material: (peso unitario kN/m³, texto de 101-2025 Tabla 3.1)
    "Sin cerramiento pesado": (0.0, ""),
    "Ladrillo hueco no portante, con revoque": (10.5, "mampostería con revoque: ladrillo hueco no portante 10,5 kN/m³"),
    "Ladrillo hueco portante, con revoque": (12.0, "mampostería con revoque: ladrillo hueco portante 12 kN/m³"),
    "Ladrillo macizo común, con revoque": (17.0, "mampostería con revoque: ladrillo macizo 17 kN/m³"),
    "Bloque hueco de hormigón, con revoque": (17.0, "mampostería con revoque: bloque hueco de hormigón 17 kN/m³"),
}
GAMMA_FUND = 20.0  # kN/m3, peso medio de zapata y relleno sobre ella (criterio)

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
    "reduccion": Cita("CIRSOC 101-2025", "art. 4.7.2 a 4.7.4 y Tabla 4.2", "L = Lo (0,25 + 4,57/√(KLL·At)) ≥ 0,4 Lo"),
    "voladizo": Cita("CIRSOC 201-2025", "Tabla 7.3.1.1", "losas en voladizo: h ≥ l/10"),
    "muros": Cita("CIRSOC 101-2025", "Tabla 3.1"),
    "agua": Cita("CIRSOC 101-2025", "Tabla 3.2", "agua 10 kN/m³"),
}


@dataclass
class DatosEdificio:
    localidad: str = "Córdoba (Capital)"
    uso: str = "Vivienda"
    azotea: str = "Inaccesible"
    pisos: int = 4  # niveles de losa sobre la fundación, incluida la azotea
    altura_piso: float = 3.0  # m
    altura_pb: float = 0.0  # m; 0 = igual a los pisos tipo
    luces_x: list[float] = field(default_factory=lambda: [5.0, 5.0, 5.0])
    luces_y: list[float] = field(default_factory=lambda: [4.5, 4.5])
    voladizo: float = 0.0  # m, balcón corrido sobre el frente (lado y = 0)
    fc: float = 25.0  # MPa
    fy: float = 420.0  # MPa
    terminaciones: float = 1.5  # kN/m² (contrapiso, piso, cielorraso)
    tabiques: float = 1.0  # kN/m²
    cerramiento: str = "Ladrillo hueco no portante, con revoque"
    espesor_muro: float = 0.20  # m, con revoques
    tanque_litros: float = 0.0  # tanque de reserva sobre la azotea
    reducir_sobrecarga: bool = True
    zona_sismica: int = -1  # -1 = la del departamento
    q_adm: float = 150.0  # kPa, tensión admisible del suelo (del estudio geotécnico)
    prof_fundacion: float = 1.5  # m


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


def _reduccion(Lo: float, At: float, KLL: float, n_pisos: int, reducible: bool) -> float:
    """Factor L/Lo de 101-2025 art. 4.7.2 a 4.7.4 para un elemento con área tributaria total At."""
    if n_pisos >= 2 and (Lo > 5 or not reducible):
        return 0.8  # art. 4.7.3 / 4.7.4: 20 % en elementos que soportan dos o más pisos
    if not reducible or Lo > 5 or KLL * At < 37:
        return 1.0
    f = 0.25 + 4.57 / math.sqrt(KLL * At)
    return max(f, 0.5 if n_pisos <= 1 else 0.4)


def predimensionar(d: DatosEdificio) -> dict:
    if d.uso not in USOS:
        raise ValueError(f"Destino desconocido: {d.uso}")
    if d.azotea not in AZOTEAS:
        raise ValueError(f"Azotea desconocida: {d.azotea}")
    if d.cerramiento not in CERRAMIENTOS:
        raise ValueError(f"Cerramiento desconocido: {d.cerramiento}")
    emp = emplazamiento(d.localidad)
    avisos = list(emp.avisos)
    zona = emp.zona_sismica if d.zona_sismica < 0 else d.zona_sismica
    if d.zona_sismica >= 0:
        avisos = [a for a in avisos if not a.startswith("Zona sísmica")]
    L, citaL, reducible = USOS[d.uso]
    L_az, cita_az, D_az_extra = AZOTEAS[d.azotea]
    h_pb = d.altura_pb or d.altura_piso
    nx, ny = len(d.luces_x), len(d.luces_y)

    vx = vigas(d.luces_x, d.fy, zona)
    vy = vigas(d.luces_y, d.fy, zona)
    b_v = max(v["b"] for v in vx + vy)
    h_v = max(v["h"] for v in vx + vy)
    ls = losas(d.luces_x, d.luces_y, d.fy, b_v)
    h_losa = max(0.10, _arriba(max(x["h_min"] for x in ls), 0.01))  # 100 mm mínimo práctico (criterio)
    h_vol = 0.0
    if d.voladizo > 0:
        h_vol = max(0.10, _arriba(d.voladizo / 10 * _factor_fy(d.fy), 0.01))
        h_losa = max(h_losa, h_vol)  # mismo espesor para continuidad del momento de empotramiento (criterio)

    # cargas por m² de planta
    peso_losa = h_losa * GAMMA_HA
    Lx, Ly = sum(d.luces_x), sum(d.luces_y)
    vol_vigas = sum(v["b"] * (v["h"] - h_losa) * v["luz"] for v in vx) * (ny + 1) + sum(
        v["b"] * (v["h"] - h_losa) * v["luz"] for v in vy) * (nx + 1)
    peso_vigas = vol_vigas * GAMMA_HA / (Lx * Ly)
    D_piso = peso_losa + peso_vigas + d.terminaciones + d.tabiques
    D_azotea = peso_losa + peso_vigas + d.terminaciones + D_az_extra  # contrapiso de pendiente, aislación, tierra (criterio)
    gamma_m, cita_m = CERRAMIENTOS[d.cerramiento]
    w_muro_pb = gamma_m * d.espesor_muro * max(h_pb - h_v, 0)  # kN/m
    w_muro = gamma_m * d.espesor_muro * max(d.altura_piso - h_v, 0)  # kN/m por piso
    W_tanque = d.tanque_litros * 0.01 * 1.25  # kN: agua + 25 % por tanque y base (criterio)

    # columnas: área tributaria y largo de muro tributario por tipo
    def trib(luces, k):
        izq = luces[k - 1] / 2 if k > 0 else 0
        der = luces[k] / 2 if k < len(luces) else 0
        return izq + der

    tipos: dict[str, dict] = {}
    centro = {(nx // 2, ny // 2), ((nx + 1) // 2, ny // 2), (nx // 2, (ny + 1) // 2), ((nx + 1) // 2, (ny + 1) // 2)}
    for i in range(nx + 1):
        for j in range(ny + 1):
            bx, by = i in (0, nx), j in (0, ny)
            t = "esquina" if bx and by else ("borde" if bx or by else "interior")
            ty = trib(d.luces_y, j) + (d.voladizo if j == 0 else 0.0)
            A = trib(d.luces_x, i) * ty
            muro = (trib(d.luces_y, j) if bx else 0.0) + (trib(d.luces_x, i) if by else 0.0)
            con_vol = d.voladizo > 0 and j == 0
            KLL = 4 if t != "esquina" or not con_vol else 2
            if t == "borde" and con_vol:
                KLL = 3
            P_tanque = W_tanque / len(centro) if (i, j) in centro else 0.0
            clave = t + (" con balcón" if con_vol else "")
            peso = A + 3 * muro + 10 * P_tanque  # para quedarse con la más cargada de cada tipo
            if clave not in tipos or peso > tipos[clave]["_peso"]:
                tipos[clave] = {"_peso": peso, "area_tributaria": A, "muro": muro, "KLL": KLL, "tanque": P_tanque, "cantidad": tipos.get(clave, {}).get("cantidad", 0),
                                "A_balcon": trib(d.luces_x, i) * d.voladizo if con_vol else 0.0}
            tipos[clave]["cantidad"] += 1

    fc, fy, rho, phi = d.fc, d.fy, 0.01, 0.65
    sigma = 0.85 * fc * (1 - rho) + fy * rho  # MPa
    q_neta = d.q_adm - GAMMA_FUND * d.prof_fundacion
    if q_neta <= 0:
        raise ValueError("La tensión admisible no alcanza ni para el peso de la zapata y el relleno: revisá q adm y la profundidad")
    columnas = []
    lado_max = 0.0
    n = d.pisos
    for t, info in tipos.items():
        A, Ab = info["area_tributaria"], info["A_balcon"]
        Ai = A - Ab
        D_tot = A * (D_piso * (n - 1) + D_azotea) + info["muro"] * w_muro * (n - 1) + info["tanque"]  # muros de los pisos altos sobre vigas de borde
        f_red = _reduccion(L, Ai * (n - 1), info["KLL"], n - 1, reducible) if d.reducir_sobrecarga else 1.0
        L_tot = (Ai * L * f_red + Ab * L_BALCON[0]) * (n - 1) + A * L_az
        Pu = max(1.4 * D_tot, 1.2 * D_tot + 1.6 * L_tot)  # kN
        Ag_g = Pu / (0.80 * phi * sigma * 1000)  # m²
        Pu_s = 1.2 * D_tot + 0.5 * L_tot
        Ag_s = Pu_s / (0.70 * phi * sigma * 1000) if zona else 0.0
        Ag = max(Ag_g, Ag_s) * 1.3  # reserva para flexión (criterio)
        lado = max(0.20, _arriba(math.sqrt(Ag), 0.05), b_v)
        Ln = max(h_pb, d.altura_piso) - h_v
        while zona and Ln / lado > 25:
            lado += 0.05
        lado_max = max(lado_max, lado)
        Ps = D_tot + L_tot + info["muro"] * w_muro_pb  # servicio, para la zapata (el muro de PB baja por la viga de fundación)
        B = _arriba(math.sqrt(Ps / q_neta), 0.05)
        h_z = max(0.15 + 0.055 + 0.016, (B - lado) / 4)
        h_z = max(0.30, _arriba(h_z, 0.05))
        columnas.append({
            "tipo": t, "cantidad": info["cantidad"], "area_tributaria": A, "muro_tributario": info["muro"],
            "reduccion_L": f_red, "Pu_gravitatorio": Pu, "Pu_sismico": Pu_s if zona else None,
            "Ag_requerida_cm2": Ag * 1e4, "lado": lado, "P_servicio": Ps, "zapata_B": B, "zapata_h": h_z,
            "nivel_axil": Pu / (lado**2 * fc * 1000),
        })
    orden = {"esquina": 0, "borde": 1, "interior": 2}
    columnas.sort(key=lambda c: (orden[c["tipo"].split()[0]], c["tipo"]))
    area_zap = sum(c["zapata_B"] ** 2 * c["cantidad"] for c in columnas)
    area_planta = (Lx + 0.6) * (Ly + 0.6)
    fundacion = {"tipo": "zapatas aisladas", "q_neta": q_neta, "area_zapatas": area_zap, "area_planta": area_planta,
                 "ocupacion": area_zap / area_planta}
    if fundacion["ocupacion"] > 0.5:
        fundacion["tipo"] = "platea"
        avisos.append(f"Las zapatas ocupan el {fundacion['ocupacion'] * 100:.0f} % de la planta: conviene una platea o pilotes (consultá al geotécnico).")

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
        {"titulo": "Fundaciones", "texto": f"Con q adm = {d.q_adm:g} kPa a {d.prof_fundacion:g} m queda una tensión neta de {q_neta:.0f} kPa para las columnas (se descuentan zapata y relleno). Las zapatas ocupan el {fundacion['ocupacion'] * 100:.0f} % de la planta" + (": conviene platea." if fundacion["tipo"] == "platea" else ". Altura útil ≥ 15 cm y altura total ≥ (B − c)/4 para que sea rígida; vigas de fundación que unan las zapatas en las dos direcciones."), "cita": CIT["zapata_h"].dict()},
        {"titulo": "Tabiques", "texto": f"Carga de tabiques {d.tabiques:g} kN/m² (mínimo 0,75 kN/m² si se pueden reubicar).", "cita": CIT["tabiques"].dict()},
    ]
    if d.voladizo > 0:
        disp.append({"titulo": "Balcones", "texto": f"Voladizo de {d.voladizo:g} m: losa de al menos {h_vol * 100:.0f} cm (l/10), con la armadura superior anclada en el paño vecino y vigas de borde que tomen la torsión. Sobrecarga de balcón 5 kN/m².", "cita": CIT["voladizo"].dict()})
    if d.reducir_sobrecarga:
        disp.append({"titulo": "Reducción de sobrecarga", "texto": ("Se redujo la sobrecarga de las columnas por área tributaria (101-2025 art. 4.7.2)." if reducible and L <= 5 else "Este destino no admite la reducción general; en columnas de dos o más pisos se tomó el 20 % permitido.") + " En losas y vigas se usa la sobrecarga completa.", "cita": CIT["reduccion"].dict()})
    if gamma_m:
        disp.append({"titulo": "Cerramiento perimetral", "texto": f"Muros de {d.espesor_muro * 100:.0f} cm sobre las vigas de borde: {w_muro:.1f} kN/m por piso. Si van sobre la losa sin viga, sumá esa carga lineal al paño.", "cita": Cita("CIRSOC 101-2025", "Tabla 3.1", cita_m).dict()})
    if zona:
        disp.append({"titulo": "Sismo", "texto": f"Zona sísmica {zona}: pórticos en las dos direcciones, planta y altura lo más regulares posible, columnas con Pu ≤ 0,70 φ Pn, y verificar distorsiones de piso con 103-I-2018.", "cita": CIT["col_axil_sis"].dict()})

    return {
        "tipo": "edificio_hormigon",
        "datos": asdict(d),
        "emplazamiento": {**emp.dict(), "zona_sismica": zona},
        "acciones": [
            {"nombre": f"Sobrecarga L ({d.uso})", "valor": L, "unidad": "kN/m²", "cita": Cita("CIRSOC 101-2025", citaL).dict()},
            {"nombre": f"Sobrecarga de azotea ({d.azotea.lower()})", "valor": L_az, "unidad": "kN/m²", "cita": Cita("CIRSOC 101-2025", cita_az).dict()},
            *([{"nombre": "Sobrecarga de balcones", "valor": L_BALCON[0], "unidad": "kN/m²", "cita": Cita("CIRSOC 101-2025", L_BALCON[1]).dict()}] if d.voladizo > 0 else []),
            *([{"nombre": f"Cerramiento perimetral ({d.espesor_muro * 100:.0f} cm)", "valor": w_muro, "unidad": "kN/m por piso", "cita": Cita("CIRSOC 101-2025", "Tabla 3.1", cita_m).dict()}] if gamma_m else []),
            *([{"nombre": f"Tanque de reserva ({d.tanque_litros:g} l)", "valor": W_tanque, "unidad": "kN", "cita": CIT["agua"].dict(), "nota": "+25 % por tanque y base; repartido en las columnas centrales"}] if W_tanque else []),
            {"nombre": "Peso propio de losa", "valor": peso_losa, "unidad": "kN/m²", "cita": CIT["peso_ha"].dict()},
            {"nombre": "Peso de vigas (repartido)", "valor": peso_vigas, "unidad": "kN/m²", "cita": CIT["peso_ha"].dict()},
            {"nombre": "Terminaciones", "valor": d.terminaciones, "unidad": "kN/m²", "cita": Cita("CIRSOC 101-2025", "Tabla 3.1", "dato del proyecto").dict()},
            {"nombre": "Tabiques", "valor": d.tabiques, "unidad": "kN/m²", "cita": CIT["tabiques"].dict()},
            {"nombre": "D total por piso", "valor": D_piso, "unidad": "kN/m²", "cita": CRITERIO.dict()},
            {"nombre": "D de azotea", "valor": D_azotea, "unidad": "kN/m²", "cita": CRITERIO.dict(), "nota": f"incluye {D_az_extra:g} kN/m² de contrapiso, aislación{' y tierra' if 'jardín' in d.azotea else ''}"},
        ],
        "propuesta": {
            "losa": {"espesor": h_losa, "paneles": ls},
            "vigas_x": vx, "vigas_y": vy,
            "columnas": columnas,
            "fundacion": fundacion,
            "hormigon_m3_m2": vol_cv + sum(c["lado"] ** 2 * d.altura_piso * c["cantidad"] for c in columnas) / (Lx * Ly),
        },
        "alternativas": alternativas,
        "disposiciones": disp,
        "supuestos": [
            "Cargas gravitatorias por área tributaria (sin continuidad), 1,2D + 1,6L para resistencia axial y 1,2D + 0,5L para el límite axial sísmico.",
            "Columnas: cuantía 1 % y 30 % de reserva de sección para los momentos (criterio de predimensionado).",
            "Losas macizas con vigas en todos los ejes (αfm > 2). Vigas con alturas de Tabla 9.3.1.1: si soportan mampostería o elementos frágiles, verificar flechas (art. 9.3.2).",
            f"Zapatas aisladas centradas, carga de servicio D + L, tensión neta = q adm − {GAMMA_FUND:g} kN/m³ × profundidad (zapata y relleno).",
            f"Altura de planta baja {h_pb:g} m; pisos {d.altura_piso:g} m; {d.pisos} niveles de losa (el último es la azotea)." + (f" Zona sísmica {zona} elegida en el formulario." if d.zona_sismica >= 0 else ""),
        ],
        "avisos": avisos,
    }
