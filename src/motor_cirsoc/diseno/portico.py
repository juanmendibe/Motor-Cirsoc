"""Análisis elástico lineal de pórticos planos (método de rigidez), en Python puro.

Unidades: kN, m. Cada barra admite una carga uniforme en ejes locales
(qx axial, qy perpendicular). Resultados por barra: esfuerzos en n puntos.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field


@dataclass
class Barra:
    i: int
    j: int
    E: float  # kN/m2
    A: float  # m2
    I: float  # m4
    nombre: str = ""


@dataclass
class Portico:
    nudos: list[tuple[float, float]]
    barras: list[Barra]
    apoyos: dict[int, tuple[bool, bool, bool]]  # nudo -> (ux, uy, giro) restringidos


def _geom(p: Portico, b: Barra):
    (x1, y1), (x2, y2) = p.nudos[b.i], p.nudos[b.j]
    L = math.hypot(x2 - x1, y2 - y1)
    return L, (x2 - x1) / L, (y2 - y1) / L


def _k_local(b: Barra, L: float):
    EA, EI = b.E * b.A / L, b.E * b.I
    k = [[0.0] * 6 for _ in range(6)]
    k[0][0] = k[3][3] = EA
    k[0][3] = k[3][0] = -EA
    a, c, d, e = 12 * EI / L**3, 6 * EI / L**2, 4 * EI / L, 2 * EI / L
    for (r, s, v) in [(1, 1, a), (1, 2, c), (1, 4, -a), (1, 5, c), (2, 2, d), (2, 4, -c), (2, 5, e), (4, 4, a), (4, 5, -c), (5, 5, d)]:
        k[r][s] = k[s][r] = v
    return k


def _T(c: float, s: float):
    T = [[0.0] * 6 for _ in range(6)]
    for o in (0, 3):
        T[o][o], T[o][o + 1], T[o + 1][o], T[o + 1][o + 1], T[o + 2][o + 2] = c, s, -s, c, 1.0
    return T


def _mm(A, B):
    return [[sum(A[i][k] * B[k][j] for k in range(len(B))) for j in range(len(B[0]))] for i in range(len(A))]


def _tr(A):
    return [list(r) for r in zip(*A)]


def _resolver(K, F):
    n = len(F)
    M = [row[:] + [F[i]] for i, row in enumerate(K)]
    for c in range(n):
        piv = max(range(c, n), key=lambda r: abs(M[r][c]))
        if abs(M[piv][c]) < 1e-12:
            raise ValueError("Estructura inestable (matriz singular): revisar apoyos")
        M[c], M[piv] = M[piv], M[c]
        for r in range(c + 1, n):
            f = M[r][c] / M[c][c]
            if f:
                for k in range(c, n + 1):
                    M[r][k] -= f * M[c][k]
    x = [0.0] * n
    for r in range(n - 1, -1, -1):
        x[r] = (M[r][n] - sum(M[r][k] * x[k] for k in range(r + 1, n))) / M[r][r]
    return x


@dataclass
class Resultado:
    desplazamientos: list[tuple[float, float, float]]
    esfuerzos: list[list[tuple[float, float, float, float]]]  # por barra: (x, N, V, M) en n puntos
    reacciones: dict[int, tuple[float, float, float]] = field(default_factory=dict)


def analizar(p: Portico, cargas: dict[int, tuple[float, float]], n_puntos: int = 9) -> Resultado:
    """cargas: índice de barra -> (qx, qy) uniformes en ejes locales (kN/m).
    Convención: eje local x de i a j; y a 90° antihorario. N > 0 tracción; M > 0 tracciona la fibra de -y."""
    nn = len(p.nudos)
    K = [[0.0] * (3 * nn) for _ in range(3 * nn)]
    F = [0.0] * (3 * nn)
    info = []
    for ib, b in enumerate(p.barras):
        L, c, s = _geom(p, b)
        kl, T = _k_local(b, L), _T(c, s)
        kg = _mm(_mm(_tr(T), kl), T)
        qx, qy = cargas.get(ib, (0.0, 0.0))
        f_emp = [-qx * L / 2, -qy * L / 2, -qy * L**2 / 12, -qx * L / 2, -qy * L / 2, qy * L**2 / 12]  # fuerzas de empotramiento (local)
        fg = [sum(T[k][r] * f_emp[k] for k in range(6)) for r in range(6)]
        dofs = [3 * b.i, 3 * b.i + 1, 3 * b.i + 2, 3 * b.j, 3 * b.j + 1, 3 * b.j + 2]
        for r in range(6):
            F[dofs[r]] -= fg[r]
            for t in range(6):
                K[dofs[r]][dofs[t]] += kg[r][t]
        info.append((L, kl, T, f_emp, dofs, qx, qy))
    libres = [d for d in range(3 * nn) if not (d // 3 in p.apoyos and p.apoyos[d // 3][d % 3])]
    u_l = _resolver([[K[r][c] for c in libres] for r in libres], [F[r] for r in libres])
    u = [0.0] * (3 * nn)
    for d, v in zip(libres, u_l):
        u[d] = v
    esf = []
    reac: dict[int, list[float]] = {}
    for (L, kl, T, f_emp, dofs, qx, qy) in info:
        ug = [u[d] for d in dofs]
        ul = [sum(T[r][k] * ug[k] for k in range(6)) for r in range(6)]
        f = [sum(kl[r][k] * ul[k] for k in range(6)) + f_emp[r] for r in range(6)]
        fg = [sum(T[k][r] * f[k] for k in range(6)) for r in range(6)]
        for r, d in enumerate(dofs):
            if d // 3 in p.apoyos and p.apoyos[d // 3][d % 3]:
                reac.setdefault(d // 3, [0.0, 0.0, 0.0])[d % 3] += fg[r]
        Ni, Vi, Mi = -f[0], f[1], -f[2]
        pts = []
        for k in range(n_puntos):
            x = L * k / (n_puntos - 1)
            N = Ni - qx * x
            V = Vi + qy * x
            M = Mi + Vi * x + qy * x**2 / 2
            pts.append((x, N, V, M))
        esf.append(pts)
    return Resultado([(u[3 * i], u[3 * i + 1], u[3 * i + 2]) for i in range(nn)], esf, {k: tuple(v) for k, v in reac.items()})


def analizar_casos(p: Portico, casos: dict[str, dict[int, tuple[float, float]]], n_puntos: int = 9) -> dict[str, Resultado]:
    """Igual que `analizar` para varios estados de carga, armando la rigidez una sola vez."""
    nn = len(p.nudos)
    K = [[0.0] * (3 * nn) for _ in range(3 * nn)]
    barras = []
    for b in p.barras:
        L, c, s = _geom(p, b)
        kl, T = _k_local(b, L), _T(c, s)
        kg = _mm(_mm(_tr(T), kl), T)
        dofs = [3 * b.i, 3 * b.i + 1, 3 * b.i + 2, 3 * b.j, 3 * b.j + 1, 3 * b.j + 2]
        for r in range(6):
            for t in range(6):
                K[dofs[r]][dofs[t]] += kg[r][t]
        barras.append((L, kl, T, dofs))
    libres = [d for d in range(3 * nn) if not (d // 3 in p.apoyos and p.apoyos[d // 3][d % 3])]
    Kl = [[K[r][c] for c in libres] for r in libres]
    out = {}
    for nombre, cargas in casos.items():
        F = [0.0] * (3 * nn)
        emp = []
        for ib, (L, kl, T, dofs) in enumerate(barras):
            qx, qy = cargas.get(ib, (0.0, 0.0))
            f_emp = [-qx * L / 2, -qy * L / 2, -qy * L**2 / 12, -qx * L / 2, -qy * L / 2, qy * L**2 / 12]
            if qx or qy:
                for r in range(6):
                    F[dofs[r]] -= sum(T[k][r] * f_emp[k] for k in range(6))
            emp.append((f_emp, qx, qy))
        u_l = _resolver(Kl, [F[r] for r in libres])
        u = [0.0] * (3 * nn)
        for d, v in zip(libres, u_l):
            u[d] = v
        esf = []
        reac: dict[int, list[float]] = {}
        for (L, kl, T, dofs), (f_emp, qx, qy) in zip(barras, emp):
            ug = [u[d] for d in dofs]
            ul = [sum(T[r][k] * ug[k] for k in range(6)) for r in range(6)]
            f = [sum(kl[r][k] * ul[k] for k in range(6)) + f_emp[r] for r in range(6)]
            fg = [sum(T[k][r] * f[k] for k in range(6)) for r in range(6)]
            for r, d in enumerate(dofs):
                if d // 3 in p.apoyos and p.apoyos[d // 3][d % 3]:
                    reac.setdefault(d // 3, [0.0, 0.0, 0.0])[d % 3] += fg[r]
            Ni, Vi, Mi = -f[0], f[1], -f[2]
            pts = []
            for k in range(n_puntos):
                x = L * k / (n_puntos - 1)
                pts.append((x, Ni - qx * x, Vi + qy * x, Mi + Vi * x + qy * x**2 / 2))
            esf.append(pts)
        out[nombre] = Resultado([(u[3 * i], u[3 * i + 1], u[3 * i + 2]) for i in range(nn)], esf, {k: tuple(v) for k, v in reac.items()})
    return out
