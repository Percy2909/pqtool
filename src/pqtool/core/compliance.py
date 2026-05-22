"""Verificación de cumplimiento contra curvas regulatorias (CREG, CNO, etc.).

Una "curva regulatoria" se define como un **polígono cerrado** en el plano P-Q
(P en kW eje Y, Q en kVAr eje X). La planta cumple si su punto de operación
``(Q_POI, P_POI)`` cae **dentro o sobre el borde** del polígono.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable, List, Tuple

import numpy as np
import pandas as pd


# --------------------------------------------------------------------------- #
# Geometría: punto dentro de polígono
# --------------------------------------------------------------------------- #


def _punto_en_poligono(
    x: float, y: float, poligono: Iterable[Tuple[float, float]]
) -> bool:
    """Ray casting clásico — punto ``(x, y)`` dentro del polígono cerrado.

    El polígono se asume cerrado por orden secuencial (no es necesario repetir
    el primer punto al final).
    """
    pts = list(poligono)
    n = len(pts)
    if n < 3:
        return False
    dentro = False
    j = n - 1
    for i in range(n):
        xi, yi = pts[i]
        xj, yj = pts[j]
        intersecta = ((yi > y) != (yj > y)) and (
            x < (xj - xi) * (y - yi) / (yj - yi + 1e-30) + xi
        )
        if intersecta:
            dentro = not dentro
        j = i
    return dentro


# --------------------------------------------------------------------------- #
# Carga de curva regulatoria
# --------------------------------------------------------------------------- #


def cargar_curva_regulatoria(path: Path | str) -> pd.DataFrame:
    """Carga un JSON de curva regulatoria como DataFrame con columnas Q_kVAr, P_kW.

    Soporta dos formatos:
    - JSON con clave ``puntos`` (lista de dicts ``{Q_kVAr, P_kW}``).
    - CSV con dos columnas ``P, Q`` (sin distinción de unidad — el llamante
      debe asegurar que coincidan).
    """
    path = Path(path)
    if path.suffix.lower() == ".json":
        with path.open("r", encoding="utf-8") as fp:
            raw = json.load(fp)
        puntos = raw["puntos"]
        df = pd.DataFrame(puntos)
        return df[["Q_kVAr", "P_kW"]]
    elif path.suffix.lower() == ".csv":
        df = pd.read_csv(path)
        # Asume primera col = P, segunda col = Q
        return pd.DataFrame({"Q_kVAr": df.iloc[:, 1], "P_kW": df.iloc[:, 0]})
    else:
        raise ValueError(f"Formato no soportado: {path.suffix}")


# --------------------------------------------------------------------------- #
# Verificación PQ ⊂ curva regulatoria
# --------------------------------------------------------------------------- #


def verificar_cumplimiento(
    df_pq: pd.DataFrame, curva_regulatoria: pd.DataFrame
) -> pd.DataFrame:
    """Marca los puntos de la curva PQ del proyecto como conformes o no.

    Devuelve un DataFrame con las mismas filas que ``df_pq`` más una columna
    booleana ``cumple_creg``: True si ``(Q_POI_kVAr, P_POI_kW)`` cae dentro
    del polígono ``curva_regulatoria``.
    """
    poligono = list(zip(curva_regulatoria["Q_kVAr"], curva_regulatoria["P_kW"]))
    cumple = [
        _punto_en_poligono(q, p, poligono)
        for q, p in zip(df_pq["Q_POI_kVAr"], df_pq["P_POI_kW"])
    ]
    salida = df_pq.copy()
    salida["cumple_creg"] = cumple
    return salida


def resumir_cumplimiento(df_pq_marcado: pd.DataFrame) -> dict:
    """Resumen agregado de cumplimiento: % puntos OK, peor punto, etc."""
    total = len(df_pq_marcado)
    if total == 0:
        return {"total": 0, "n_cumplen": 0, "pct": 0.0}
    n_ok = int(df_pq_marcado["cumple_creg"].sum())
    return {
        "total": total,
        "n_cumplen": n_ok,
        "n_incumplen": total - n_ok,
        "pct_cumplen": 100.0 * n_ok / total,
    }
