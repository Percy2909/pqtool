"""Generación de la curva PQ en el POI.

Barrido típico:
- ``%P_DC`` ∈ {25, 50, 75, 100}.
- 21 valores de FP_inv: +0.90 capacitivo → 1.0 → −0.90 inductivo (pasando por
  0.95, 0.99, 0.995 obligatoriamente).

Convención de signo del FP en el resultado:
- FP_inv > 0  → operación inductiva (Q > 0 en POI).
- FP_inv < 0  → operación capacitiva (Q < 0 en POI).
- FP_inv = ±1 (o 1.0) → operación unitaria.
"""

from __future__ import annotations

from typing import Iterable, List, Tuple

import numpy as np
import pandas as pd

from pqtool.core.models import Planta
from pqtool.core.power_flow import resolver_flujo


# --------------------------------------------------------------------------- #
# Barrido de FP
# --------------------------------------------------------------------------- #


_FP_OBLIGATORIOS = (0.95, 0.99, 0.995)


def generar_barrido_fp(
    n_puntos: int = 21,
    fp_min_cap: float = 0.90,
    fp_min_ind: float = 0.90,
) -> List[float]:
    """Devuelve ``n_puntos`` valores de FP siguiendo la secuencia natural

        +fp_min_cap  →  +1.0  →  −fp_min_ind

    El orden de la lista es el de recorrido del barrido (capacitivo decreciente
    en magnitud hasta unitario, e inductivo creciente en magnitud hasta el
    límite). Garantiza que ``±0.95``, ``±0.99``, ``±0.995`` y ``1.0`` están
    presentes y que ``1.0`` aparece una única vez.
    """
    if n_puntos < 7:
        raise ValueError("n_puntos debe ser ≥ 7 para incluir valores obligatorios")

    medios = (n_puntos - 1) // 2
    # capacitivo: de fp_min_cap (más cap) a casi 1.0 — incluye 1.0 al final
    cap = np.linspace(+fp_min_cap, 1.0, medios + 1).tolist()
    # inductivo: arranca justo por debajo de 1.0 (negativo) y baja hasta -fp_min_ind
    paso_ind = (1.0 - fp_min_ind) / medios
    ind = [-(1.0 - paso_ind * (i + 1)) for i in range(medios)]

    barrido: List[float] = cap + ind

    # Insertar los obligatorios si no están (con tolerancia razonable)
    obligatorios = [+v for v in _FP_OBLIGATORIOS] + [-v for v in _FP_OBLIGATORIOS]
    for v in obligatorios:
        if not any(abs(v - x) < 1e-3 for x in barrido):
            # Insertar manteniendo el orden de recorrido
            if v > 0:
                # añadir en la sección capacitiva, antes del 1.0
                idx_1 = barrido.index(1.0)
                barrido.insert(idx_1, v)
            else:
                # añadir en la sección inductiva, en posición ordenada
                # tras 1.0, en orden decreciente (de -0.995 a -0.90)
                barrido.append(v)

    # Re-ordenar: cap (creciente |FP| → 1.0) + ind (desde 1.0 hacia el límite)
    cap_part = sorted({x for x in barrido if x > 0}, key=lambda v: (v, v))
    cap_part = sorted(cap_part)  # ascendente: 0.90 → 1.0
    ind_part = sorted({x for x in barrido if x < 0}, reverse=True)  # -0.995 → -0.90

    return cap_part + ind_part


# --------------------------------------------------------------------------- #
# Generación de la curva PQ
# --------------------------------------------------------------------------- #


COLUMNAS_PQ: Tuple[str, ...] = (
    "P_DC_pct",
    "FP_inv",
    "P_POI_kW",
    "Q_POI_kVAr",
    "S_POI_kVA",
    "FP_POI",
    "V_POI_kV",
)


def generar_curva_pq(
    planta: Planta,
    porcentajes_P_DC: Iterable[float] = (25, 50, 75, 100),
    barrido_fp: Iterable[float] | None = None,
) -> pd.DataFrame:
    """Calcula la curva PQ en el POI para todas las combinaciones de ``%P_DC × FP_inv``.

    Parameters
    ----------
    planta : Planta
        Esquema completo (los parámetros eléctricos no varían durante el barrido).
    porcentajes_P_DC : iterable of float
        Valores de %P_DC a evaluar (p.ej. ``(25, 50, 75, 100)``).
    barrido_fp : iterable of float, optional
        Valores de FP_inv a evaluar. Si es ``None`` se genera con
        :func:`generar_barrido_fp` usando los límites del inversor.

    Returns
    -------
    pandas.DataFrame
        Una fila por ``(P_DC_pct, FP_inv)`` con las magnitudes en el POI.
    """
    if barrido_fp is None:
        barrido_fp = generar_barrido_fp(
            21,
            fp_min_cap=planta.inversor.FP_min_cap,
            fp_min_ind=planta.inversor.FP_min_ind,
        )
    barrido_fp = list(barrido_fp)
    porcentajes_P_DC = list(porcentajes_P_DC)

    filas: List[dict] = []
    for pct in porcentajes_P_DC:
        for fp in barrido_fp:
            nodos, _ = resolver_flujo(planta, pct, fp)
            poi = nodos["poi"]
            filas.append(
                {
                    "P_DC_pct": pct,
                    "FP_inv": fp,
                    "P_POI_kW": poi.P_kW,
                    "Q_POI_kVAr": poi.Q_kVAr,
                    "S_POI_kVA": poi.S_kVA,
                    "FP_POI": poi.FP,
                    "V_POI_kV": poi.V_kV,
                }
            )
    df = pd.DataFrame(filas, columns=list(COLUMNAS_PQ))
    return df
