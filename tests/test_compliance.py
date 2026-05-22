"""Tests del módulo de cumplimiento contra curva regulatoria."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from pqtool.core.compliance import (
    cargar_curva_regulatoria,
    resumir_cumplimiento,
    verificar_cumplimiento,
)


CURVA_CREG_PATH = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "curvas_regulatorias"
    / "acuerdo_060_50mw.json"
)


def test_cargar_curva_creg_estructura():
    df = cargar_curva_regulatoria(CURVA_CREG_PATH)
    assert list(df.columns) == ["Q_kVAr", "P_kW"]
    assert len(df) >= 6  # polígono cerrado


def test_punto_dentro_es_compliant():
    """Un punto claramente dentro del polígono debe cumplir."""
    df_creg = cargar_curva_regulatoria(CURVA_CREG_PATH)
    df_pq = pd.DataFrame({
        "P_POI_kW":   [30_000, 50_000, 25_000],
        "Q_POI_kVAr": [     0,     0,    5_000],
    })
    salida = verificar_cumplimiento(df_pq, df_creg)
    assert salida["cumple_creg"].all()


def test_punto_fuera_no_compliant():
    """Un punto fuera del polígono (P alto + Q muy capacitivo) no cumple."""
    df_creg = cargar_curva_regulatoria(CURVA_CREG_PATH)
    df_pq = pd.DataFrame({
        "P_POI_kW":   [50_000, 60_000],
        "Q_POI_kVAr": [-25_000, 0],
    })
    salida = verificar_cumplimiento(df_pq, df_creg)
    assert not salida["cumple_creg"].any()


def test_resumir_cumplimiento_porcentajes():
    df_creg = cargar_curva_regulatoria(CURVA_CREG_PATH)
    df_pq = pd.DataFrame({
        "P_POI_kW":   [30_000, 30_000, 30_000, 90_000],
        "Q_POI_kVAr": [     0,  5_000, -5_000,      0],
    })
    salida = verificar_cumplimiento(df_pq, df_creg)
    resumen = resumir_cumplimiento(salida)
    assert resumen["total"] == 4
    assert resumen["n_cumplen"] == 3
    assert resumen["n_incumplen"] == 1
    assert resumen["pct_cumplen"] == pytest.approx(75.0)


def test_resumen_dataframe_vacio():
    resumen = resumir_cumplimiento(pd.DataFrame(columns=["cumple_creg"]))
    assert resumen["total"] == 0
