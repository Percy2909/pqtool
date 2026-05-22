"""Tests para ``pqtool.core.derateo``."""

from __future__ import annotations

import pytest

from pqtool.core.derateo import (
    Q_MAX_KVAR_SG350HX,
    factor_tension,
    p_max_por_temperatura,
    s_max_efectivo,
)


# --------------------------------------------------------------------------- #
# Tabla de temperatura (SG350HX por defecto)
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "T, P_esperado",
    [
        (25, 352),
        (30, 352),
        (35, 336),     # punto clave del proyecto
        (40, 320),
        (50, 295),
        (60, 100),
    ],
)
def test_p_max_valores_tabulados(T, P_esperado):
    assert p_max_por_temperatura(T) == pytest.approx(P_esperado, abs=1e-3)


def test_p_max_interpolacion_lineal():
    """A 32.5 °C debe estar entre 345.6 y 342.4 (≈343.9)."""
    P = p_max_por_temperatura(32.5)
    assert 342.0 < P < 346.0


def test_p_max_clampea_fuera_de_rango():
    assert p_max_por_temperatura(0) == 352   # bajo el rango → 25 °C
    assert p_max_por_temperatura(99) == 100  # sobre el rango → 60 °C


# --------------------------------------------------------------------------- #
# Tabla de tensión
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "V_pu, f_esperado",
    [
        (0.90, 0.900),
        (0.95, 0.950),
        (1.00, 1.000),
        (1.05, 1.0238),
        (1.10, 1.0238),
    ],
)
def test_factor_tension_valores_tabulados(V_pu, f_esperado):
    assert factor_tension(V_pu) == pytest.approx(f_esperado, abs=1e-3)


def test_factor_tension_proporcional_debajo_de_1():
    """Debajo de 1.0 pu el factor es aproximadamente igual a V_pu."""
    for V in (0.80, 0.85, 0.90, 0.95):
        assert factor_tension(V) == pytest.approx(V, abs=1e-2)


def test_factor_tension_plateau_arriba():
    """Por encima de 1.05 pu se mantiene el plateau."""
    f105 = factor_tension(1.05)
    f110 = factor_tension(1.10)
    f115 = factor_tension(1.15)
    assert f105 == f110 == f115


# --------------------------------------------------------------------------- #
# Combinación S_max(T, V)
# --------------------------------------------------------------------------- #


def test_s_max_a_35c_1pu_es_336():
    """Punto nominal del PDF Sungrow: 35 °C, 1.0 pu → 336 kVA."""
    assert s_max_efectivo(35.0, 1.0) == pytest.approx(336.0, abs=0.1)


def test_s_max_a_40c_105pu_336():
    """A 40 °C y 1.05 pu el envelope térmico de S sube a 320·1.0238 ≈ 327.6 kVA.

    Coincide con la Fig.5 del PDF P-Q diagram del SG350HX (Q(t) mode, 1.05Vn).
    """
    S = s_max_efectivo(40.0, 1.05)
    assert S == pytest.approx(320 * 1.0238, abs=0.5)


def test_s_max_a_35c_095pu_baja():
    """A 0.95 pu, S_max baja proporcionalmente: 336·0.95 = 319.2 kVA."""
    assert s_max_efectivo(35.0, 0.95) == pytest.approx(319.2, abs=0.5)


def test_q_max_es_211_2():
    assert Q_MAX_KVAR_SG350HX == pytest.approx(211.2)
