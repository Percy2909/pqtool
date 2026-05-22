"""Tests para ``pqtool.core.pq_curve``."""

from __future__ import annotations

import pytest

from pqtool.core.models import CableBT, CableMT, Inversor, Planta, TrafoMTBT
from pqtool.core.pq_curve import (
    COLUMNAS_PQ,
    generar_barrido_fp,
    generar_curva_pq,
)


def _planta_min() -> Planta:
    return Planta(
        nombre="min",
        inversor=Inversor("inv", 1000, 1000, 0.4),
        trafo_mt_bt=TrafoMTBT("t1", 1.25, 34.5, 0.4, 6, 2, 12, 0.2),
        cable_bt=CableBT(0.05, 0.05, 0.05),
        cables_mt=[CableMT("ct1", 0.1, 0.1, 0.2, 0.5)],
        n_inversores_por_ct=1,
        n_cts_referencia=1,
        n_inversores_total=1,
        n_cts_planta=1,
    )


def test_barrido_incluye_extremos():
    fps = generar_barrido_fp(21, 0.90, 0.90)
    # Extremos de magnitud: el más capacitivo es +0.90 y el más inductivo -0.90
    # (ambos comparten |FP| = fp_min). Los valores "cerca de unitario" son
    # ±0.995. 1.0 debe estar exactamente una vez.
    assert min(v for v in fps if v > 0) == pytest.approx(0.90, abs=1e-2)
    assert max(v for v in fps if v < 0) == pytest.approx(-0.90, abs=1e-2)
    assert sum(1 for v in fps if v == 1.0) == 1


def test_barrido_incluye_valores_obligatorios():
    fps = generar_barrido_fp(21, 0.90, 0.90)
    for v in (0.95, 0.99, 0.995, -0.95, -0.99, -0.995, 1.0):
        assert any(abs(v - x) < 1e-3 for x in fps), f"falta {v} en barrido"


def test_barrido_recorrido_natural():
    """En la lista el bloque positivo sube hasta 1.0 y luego el bloque negativo
    decrece desde valores cercanos a -1.0 hasta el límite inductivo."""
    fps = generar_barrido_fp(21, 0.90, 0.90)
    positivos = [v for v in fps if v > 0]
    negativos = [v for v in fps if v < 0]
    assert positivos == sorted(positivos)               # 0.90 → 1.0
    assert negativos == sorted(negativos, reverse=True)  # -0.995 → -0.90


def test_curva_pq_columnas():
    df = generar_curva_pq(_planta_min(), porcentajes_P_DC=(50, 100))
    assert list(df.columns) == list(COLUMNAS_PQ)


def test_curva_pq_filas_total():
    df = generar_curva_pq(_planta_min(), porcentajes_P_DC=(25, 50, 75, 100))
    fps = generar_barrido_fp(21, 0.90, 0.90)
    assert len(df) == 4 * len(fps)


def test_curva_pq_p_crece_con_pct():
    df = generar_curva_pq(_planta_min(), porcentajes_P_DC=(25, 100))
    p25 = df[df["P_DC_pct"] == 25]["P_POI_kW"].max()
    p100 = df[df["P_DC_pct"] == 100]["P_POI_kW"].max()
    assert p100 > p25


def test_curva_pq_q_signo_correcto():
    df = generar_curva_pq(_planta_min(), porcentajes_P_DC=(100,))
    # FP_inv > 0 (inductivo) → Q_POI > 0; FP_inv < 0 (capacitivo) → Q_POI < 0
    ind = df[df["FP_inv"] == 0.90]
    cap = df[df["FP_inv"] == -0.90]
    if not ind.empty:
        assert ind["Q_POI_kVAr"].iloc[0] > 0
    if not cap.empty:
        assert cap["Q_POI_kVAr"].iloc[0] < 0
