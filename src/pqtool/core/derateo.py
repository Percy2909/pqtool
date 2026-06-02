"""Tablas de derrateo del inversor por temperatura ambiente y tensión de red.

Extraídas del proyecto Sungrow SG350HX (ref. ``PQ_Sungow_Rev1.xlsx``):

- **Derrateo por T_amb** — hoja ``Pérdidas (1)``, celdas C132–C167. Tabla a
  Vac = 800 V (= 1.0 pu) y Pf = 1. Devuelve la potencia activa máxima del
  inversor en kW.
- **Derrateo por tensión** — hoja ``Perdidas @Up (2)``, celdas F91–F181. Tabla
  a 35 °C. Es un factor multiplicativo (S_pu) que se aplica sobre el límite
  térmico base. Para V ≤ 1.0 pu el factor es aproximadamente proporcional a V
  (igual a V_pu, "regla de los 800V"); para V ∈ [1.0, 1.05] pu sube linealmente
  desde 1.000 hasta 1.024 (plateau superior 344/336); para V ≥ 1.05 pu el
  factor se mantiene en 1.024.

Para temperaturas distintas a 35 °C, el factor de tensión sigue siendo válido
**como aproximación**: la curva del PDF (Fig.4–6, P-Q diagrams) mantiene la
misma forma de derrateo proporcional por debajo de 1.0 pu y plateau por
encima, aunque los valores absolutos cambian. El modelo asume separabilidad:

    S_max(T, V) = P_max(T) · f_voltaje(V_pu)
    P_max(T, V) = P_max(T)                  (no depende de V; chip DC)
"""

from __future__ import annotations

from bisect import bisect_left
from typing import Iterable, Tuple


# --------------------------------------------------------------------------- #
# Tabla T_amb → P_max (kW), Vac = 1.0 pu, Pf = 1
# Fuente: Excel hoja "Pérdidas (1)" C132–C167
# --------------------------------------------------------------------------- #


_TABLA_TEMP_SUNGROW_SG350HX: Tuple[Tuple[float, float], ...] = (
    (25.0, 352.0),
    (30.0, 352.0),
    (31.0, 348.8),
    (32.0, 345.6),
    (33.0, 342.4),
    (34.0, 339.2),
    (35.0, 336.0),
    (36.0, 332.8),
    (37.0, 329.6),
    (38.0, 326.4),
    (39.0, 323.2),
    (40.0, 320.0),
    (41.0, 317.5),
    (42.0, 315.0),
    (43.0, 312.5),
    (44.0, 310.0),
    (45.0, 307.5),
    (46.0, 305.0),
    (47.0, 302.5),
    (48.0, 300.0),
    (49.0, 297.5),
    (50.0, 295.0),
    (51.0, 275.5),
    (52.0, 256.0),
    (53.0, 236.5),
    (54.0, 217.0),
    (55.0, 197.5),
    (56.0, 178.0),
    (57.0, 158.5),
    (58.0, 139.0),
    (59.0, 119.5),
    (60.0, 100.0),
)


# --------------------------------------------------------------------------- #
# Tabla V_pu → factor S (relativo a S a 1.0 pu)
# Fuente: Excel hoja "Perdidas @Up (2)" F91–F181, normalizado / 336
# --------------------------------------------------------------------------- #


_TABLA_VOLT_SUNGROW_SG350HX: Tuple[Tuple[float, float], ...] = (
    (0.75, 0.750),   # 252 / 336
    (0.80, 0.800),   # 268.8 / 336
    (0.85, 0.850),   # 285.6 / 336
    (0.90, 0.900),   # 302.4 / 336
    (0.95, 0.950),   # 319.2 / 336
    (1.00, 1.000),   # 336    / 336
    (1.045, 1.0214), # 343.2  / 336
    (1.05, 1.0238),  # 344    / 336  (plateau superior comienza)
    (1.10, 1.0238),  # 344    / 336
    (1.15, 1.0238),  # 344    / 336  (fuera de rango — sobretensión por encima)
)


# --------------------------------------------------------------------------- #
# Interpolación lineal genérica sobre una tabla creciente
# --------------------------------------------------------------------------- #


def _interp_lineal(
    x: float, tabla: Iterable[Tuple[float, float]]
) -> float:
    """Interpolación lineal sobre una secuencia de pares (x_i, y_i) ordenados.

    Fuera del rango se clampa al extremo (constante por encima/debajo).
    """
    puntos = list(tabla)
    xs = [p[0] for p in puntos]
    ys = [p[1] for p in puntos]
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    i = bisect_left(xs, x)
    x0, x1 = xs[i - 1], xs[i]
    y0, y1 = ys[i - 1], ys[i]
    if x1 == x0:
        return y0
    return y0 + (y1 - y0) * (x - x0) / (x1 - x0)


# --------------------------------------------------------------------------- #
# API pública
# --------------------------------------------------------------------------- #


def p_max_por_temperatura(
    T_amb_C: float,
    tabla: Iterable[Tuple[float, float]] | None = None,
) -> float:
    """Potencia activa máxima [kW] del inversor a temperatura ambiente ``T_amb_C``.

    A Vac = 1.0 pu y Pf = 1. Se asume separabilidad: P_max no depende de la
    tensión (el límite es del lado DC / chip).
    """
    return _interp_lineal(T_amb_C, tabla or _TABLA_TEMP_SUNGROW_SG350HX)


def factor_tension(
    V_pu: float,
    tabla: Iterable[Tuple[float, float]] | None = None,
) -> float:
    """Factor multiplicativo sobre S_max(T) en función de la tensión [pu].

    - ``V_pu = 1.0`` ⇒ factor 1.0 (referencia).
    - ``V_pu < 1.0`` ⇒ factor < 1.0 (proporcional ≈ V).
    - ``V_pu ∈ [1.0, 1.05]`` ⇒ rampa lineal hasta el plateau superior.
    - ``V_pu ≥ 1.05`` ⇒ plateau a ~1.024 (= 344/336 para SG350HX a 35 °C).
    """
    return _interp_lineal(V_pu, tabla or _TABLA_VOLT_SUNGROW_SG350HX)


def s_max_efectivo(
    T_amb_C: float,
    V_pu: float = 1.0,
    tabla_temp: Iterable[Tuple[float, float]] | None = None,
    tabla_volt: Iterable[Tuple[float, float]] | None = None,
) -> float:
    """Potencia aparente máxima efectiva [kVA] = P_max(T) · f_voltaje(V).

    Modelo separable. Es el límite que debe respetar el inversor en operación;
    el chip de potencia mantiene el límite de P activa (P_max) constante con V,
    mientras que el envelope térmico de S crece ligeramente con V (por la
    reducción de corriente AC a igual potencia).
    """
    P_T = p_max_por_temperatura(T_amb_C, tabla_temp)
    f_V = factor_tension(V_pu, tabla_volt)
    return P_T * f_V


# --------------------------------------------------------------------------- #
# Tabla 2D S_max(P.U, T_amb) — fuente preferente (Excel "Datos Inv_2")
# --------------------------------------------------------------------------- #


def _interp_pu_en_curva(
    PU: float, curva: list[tuple[float, float]]
) -> float:
    """Interpola S_max en una curva ``[(P.U, S_kVA), ...]`` ordenada por P.U.

    - ``P.U`` por debajo de la menor clave ⇒ **proporcional** a la tensión
      (``S(min)·P.U/min``), igual que el Excel extiende 0.8→0.75 (252 = 268.8·
      0.75/0.8).
    - ``P.U`` por encima de la mayor clave ⇒ **plateau** (constante, igual al
      último valor; sobretensión limitada por firmware).
    - En el rango: interpolación lineal.
    """
    xs = [p[0] for p in curva]
    ys = [p[1] for p in curva]
    if PU <= xs[0]:
        return ys[0] * (PU / xs[0]) if xs[0] > 0 else ys[0]
    if PU >= xs[-1]:
        return ys[-1]
    i = bisect_left(xs, PU)
    x0, x1 = xs[i - 1], xs[i]
    y0, y1 = ys[i - 1], ys[i]
    return y0 + (y1 - y0) * (PU - x0) / (x1 - x0) if x1 != x0 else y0


def s_max_2d(
    T_amb_C: float,
    PU_inv: float,
    tabla: dict,
    PU_min: float = 0.75,
    PU_max: float = 1.15,
) -> float:
    """Interpolación bilineal de ``S_max`` [kVA] sobre la tabla 2D del inversor.

    ``tabla`` tiene la forma ``{T_amb: {P.U: S_kVA}}`` (claves numéricas o
    string, se normalizan a float). El P.U se clampa al rango
    ``[PU_min, PU_max]``; la temperatura se clampa al rango de la tabla.

    Reproduce exactamente la Hoja1 del Excel «Datos Inv_2»: p.ej. para SG350HX
    a 35 °C / 1.05 pu devuelve 344 kVA (interp. entre 30 °C→352 y 40 °C→336).
    """
    # Normalizar claves de temperatura a float, preservando la clave original
    por_temp = {float(t): sub for t, sub in tabla.items()}
    temps = sorted(por_temp)
    PU_clamp = max(min(PU_inv, PU_max), PU_min)

    def curva_de(t_key: float) -> list[tuple[float, float]]:
        return sorted((float(pu), float(s)) for pu, s in por_temp[t_key].items())

    # localizar bracket de temperatura (clamp fuera de rango)
    if T_amb_C <= temps[0]:
        t_lo = t_hi = temps[0]
    elif T_amb_C >= temps[-1]:
        t_lo = t_hi = temps[-1]
    else:
        i = bisect_left(temps, T_amb_C)
        t_lo, t_hi = temps[i - 1], temps[i]

    s_lo = _interp_pu_en_curva(PU_clamp, curva_de(t_lo))
    if t_hi == t_lo:
        return s_lo
    s_hi = _interp_pu_en_curva(PU_clamp, curva_de(t_hi))
    return s_lo + (s_hi - s_lo) * (T_amb_C - t_lo) / (t_hi - t_lo)


# Constantes del modelo Sungrow SG350HX
Q_MAX_KVAR_SG350HX = 211.2
