"""Tests unitarios para ``pqtool.core.losses``."""

from __future__ import annotations

import math

import pytest

from pqtool.core.losses import (
    caida_tension_cable,
    caida_tension_trafo,
    perdidas_cable,
    perdidas_trafo,
)


# --------------------------------------------------------------------------- #
# Cable
# --------------------------------------------------------------------------- #


def test_perdidas_cable_caso_basico():
    # 100 A, 0.1 Ω/km · 1 km, sin reactancia → 3·100²·0.1·1 = 3000 W = 3 kW
    P, Q = perdidas_cable(I_A=100, R_ohm_km=0.1, X_ohm_km=0.0, longitud_km=1.0)
    assert P == pytest.approx(3.0, rel=1e-6)
    assert Q == pytest.approx(0.0)


def test_perdidas_cable_con_circuitos_paralelo():
    # 2 circuitos: I por circuito = 50 A → P_circuito = 3·50²·0.1 = 750 W
    # × 2 circuitos = 1500 W = 1.5 kW (mitad que con 1 circuito)
    P, Q = perdidas_cable(I_A=100, R_ohm_km=0.1, X_ohm_km=0.0, longitud_km=1.0, circuitos=2)
    assert P == pytest.approx(1.5, rel=1e-6)
    P1, _ = perdidas_cable(I_A=100, R_ohm_km=0.1, X_ohm_km=0.0, longitud_km=1.0)
    assert P == pytest.approx(P1 / 2.0)


def test_perdidas_cable_corriente_cero():
    P, Q = perdidas_cable(I_A=0, R_ohm_km=0.1, X_ohm_km=0.1, longitud_km=1.0)
    assert P == 0 and Q == 0


def test_perdidas_cable_circuitos_invalidos():
    with pytest.raises(ValueError):
        perdidas_cable(100, 0.1, 0.1, 1.0, circuitos=0)


def test_caida_tension_cable_inductiva():
    # I=100A, R=X=0.1, L=1km, V=10kV, FP=1 → ΔV = √3·100·0.1·1 / 10000 · 100
    dV = caida_tension_cable(100, 0.1, 0.1, 1.0, FP=1.0, V_kV=10.0)
    esperado = math.sqrt(3) * 100 * 0.1 / 10000 * 100
    assert dV == pytest.approx(esperado, rel=1e-6)


def test_caida_tension_capacitiva_es_menor():
    """Una corriente capacitiva produce ΔV menor (o negativa) frente a inductiva."""
    dV_ind = caida_tension_cable(100, 0.1, 0.3, 1.0, FP=0.9, V_kV=10.0, capacitivo=False)
    dV_cap = caida_tension_cable(100, 0.1, 0.3, 1.0, FP=0.9, V_kV=10.0, capacitivo=True)
    assert dV_cap < dV_ind


def test_caida_tension_v_invalida():
    with pytest.raises(ValueError):
        caida_tension_cable(100, 0.1, 0.1, 1.0, 1.0, V_kV=0.0)


# --------------------------------------------------------------------------- #
# Trafo
# --------------------------------------------------------------------------- #


def test_perdidas_trafo_a_plena_carga():
    # S=S_nom → carga=1 → P=Po+Pcu, Q=Qo + S_nom·Zcc%
    P, Q = perdidas_trafo(
        S_kVA=1000, S_nom_kVA=1000, Po_kW=2, Pcu_kW=10, Zcc_pct=6, Qo_kVAr=5
    )
    assert P == pytest.approx(12.0)
    assert Q == pytest.approx(5 + 1000 * 0.06)


def test_perdidas_trafo_a_media_carga():
    # carga=0.5 → P = Po + Pcu·0.25
    P, Q = perdidas_trafo(500, 1000, Po_kW=2, Pcu_kW=10, Zcc_pct=6)
    assert P == pytest.approx(2 + 10 * 0.25)
    assert Q == pytest.approx(1000 * 0.06 * 0.25)


def test_perdidas_trafo_s_nom_invalida():
    with pytest.raises(ValueError):
        perdidas_trafo(100, 0, 1, 1, 6)


def test_caida_tension_trafo_basica():
    # Zcc=6%, Pcu=10kW, S_nom=1000kVA → ε_r=1%, ε_x=√(36−1)=5.916%
    # A plena carga FP=1 → ΔV ≈ ε_r·1 = 1%
    dV = caida_tension_trafo(1000, 1000, Zcc_pct=6, FP=1.0, Pcu_kW=10)
    assert dV == pytest.approx(1.0, rel=1e-2)


def test_caida_tension_trafo_carga_reactiva():
    """Con FP=0 (carga puramente reactiva inductiva) ΔV ≈ ε_x · 1."""
    dV = caida_tension_trafo(1000, 1000, Zcc_pct=6, FP=0.0, Pcu_kW=10)
    assert dV == pytest.approx(math.sqrt(36 - 1), rel=1e-2)
