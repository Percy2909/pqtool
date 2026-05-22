"""Tests para ``pqtool.core.power_flow``."""

from __future__ import annotations

import math

import pytest

from pqtool.core.models import (
    CableBT,
    CableMT,
    Inversor,
    LineaAT,
    Planta,
    TrafoATMT,
    TrafoMTBT,
)
from pqtool.core.power_flow import punto_operacion_inversor, resolver_flujo


# --------------------------------------------------------------------------- #
# punto_operacion_inversor
# --------------------------------------------------------------------------- #


def test_punto_operacion_fp_unitario():
    nodo = punto_operacion_inversor(P_nom_kW=350, porcentaje_P_DC=100, FP_inv=1.0, V_inv_kV=0.8)
    assert nodo.P_kW == pytest.approx(350)
    assert nodo.Q_kVAr == pytest.approx(0, abs=1e-3)
    assert nodo.S_kVA == pytest.approx(350)
    assert nodo.I_A == pytest.approx(350 / (math.sqrt(3) * 0.8), rel=1e-6)


def test_punto_operacion_capacitivo_signo():
    nodo = punto_operacion_inversor(350, 100, FP_inv=-0.9, V_inv_kV=0.8)
    assert nodo.Q_kVAr < 0
    assert nodo.S_kVA == pytest.approx(350 / 0.9, rel=1e-3)


def test_punto_operacion_inductivo_signo():
    nodo = punto_operacion_inversor(350, 100, FP_inv=0.9, V_inv_kV=0.8)
    assert nodo.Q_kVAr > 0


def test_punto_operacion_porcentaje_parcial():
    nodo = punto_operacion_inversor(400, 50, FP_inv=1.0, V_inv_kV=0.8)
    assert nodo.P_kW == pytest.approx(200)


def test_clamp_s_max_no_aplica_si_no_se_alcanza():
    """Si S_inv < S_max, P y Q no cambian."""
    nodo = punto_operacion_inversor(350, 100, FP_inv=1.0, V_inv_kV=0.8, S_max_kVA=500)
    assert nodo.P_kW == pytest.approx(350)
    assert nodo.S_kVA == pytest.approx(350)


def test_clamp_s_max_recorta_a_fp_unitario():
    """A FP=1, S=P, así que el clamp reduce P hasta S_max."""
    nodo = punto_operacion_inversor(350, 100, FP_inv=1.0, V_inv_kV=0.8, S_max_kVA=336)
    assert nodo.P_kW == pytest.approx(336)
    assert nodo.S_kVA == pytest.approx(336)
    assert abs(nodo.Q_kVAr) < 1e-3


def test_clamp_s_max_preserva_fp_capacitivo():
    """A FP=-0.9 (cap), el clamp escala P y Q proporcionalmente.

    S_req = 350 / 0.9 = 388.9 kVA > 336 ⇒ factor = 336/388.9 = 0.864.
    P_clamp = 350·0.864 = 302.4 kW;  Q_clamp = -(350·tan(acos(0.9)))·0.864 ≈ -146.5.
    FP resultante debe seguir siendo 0.9 (en magnitud) y negativo (capacitivo).
    """
    nodo = punto_operacion_inversor(350, 100, FP_inv=-0.9, V_inv_kV=0.8, S_max_kVA=336)
    assert nodo.S_kVA == pytest.approx(336, rel=1e-4)
    assert abs(nodo.FP) == pytest.approx(0.9, rel=1e-3)
    assert nodo.Q_kVAr < 0  # capacitivo
    assert nodo.P_kW == pytest.approx(336 * 0.9, rel=1e-3)


def test_clamp_s_max_sin_clamp_si_es_none():
    nodo = punto_operacion_inversor(350, 100, FP_inv=-0.9, V_inv_kV=0.8, S_max_kVA=None)
    assert nodo.S_kVA == pytest.approx(350 / 0.9, rel=1e-3)


# --------------------------------------------------------------------------- #
# resolver_flujo en planta sintética
# --------------------------------------------------------------------------- #


def _planta_pequena() -> Planta:
    """Planta sintética: 1 inversor por CT, 1 CT, sin AT, sin línea AT."""
    return Planta(
        nombre="test",
        inversor=Inversor("test-inv", P_nom_kW=1000, S_max_kVA=1000, V_inv_kV=0.4),
        trafo_mt_bt=TrafoMTBT("t1", 1.25, 34.5, 0.4, Zcc_pct=6, Po_kW=2, Pcu_kW=12, Io_pct=0.2),
        cable_bt=CableBT(R_ohm_km=0.05, X_ohm_km=0.05, longitud_km=0.05),
        cables_mt=[CableMT("ct1", 0.1, 0.1, 0.2, 0.5)],
        trafo_at_mt=None,
        linea_at=None,
        n_inversores_por_ct=1,
        n_cts_referencia=1,
        n_inversores_total=1,
        n_cts_planta=1,
    )


def test_resolver_flujo_devuelve_todos_los_nodos():
    planta = _planta_pequena()
    nodos, ramas = resolver_flujo(planta, 100, 1.0)
    for nombre in ("inversor", "bt", "mt_ct", "mt_pv", "at", "poi"):
        assert nombre in nodos
    nombres_ramas = {r.nombre for r in ramas}
    assert {"cable_bt", "trafo_mt_bt", "cable_mt"} <= nombres_ramas


def test_resolver_flujo_perdidas_son_positivas_con_inyeccion():
    planta = _planta_pequena()
    _, ramas = resolver_flujo(planta, 100, 1.0)
    for r in ramas:
        assert r.P_loss_kW >= 0


def test_p_poi_menor_que_p_inversor():
    planta = _planta_pequena()
    nodos, _ = resolver_flujo(planta, 100, 1.0)
    assert nodos["poi"].P_kW < nodos["inversor"].P_kW


def test_factor_escala_aplica_en_mt_pv():
    planta = _planta_pequena()
    planta.n_inversores_total = 5
    planta.n_cts_planta = 5
    planta.n_cts_referencia = 1
    planta.n_inversores_por_ct = 1
    assert planta.factor_escala == 5.0
    nodos, _ = resolver_flujo(planta, 100, 1.0)
    assert nodos["mt_pv"].P_kW > nodos["mt_ct"].P_kW * 4  # escalado x5 menos pérdidas


def test_capacitivo_produce_q_poi_negativo():
    planta = _planta_pequena()
    nodos, _ = resolver_flujo(planta, 100, -0.9)
    assert nodos["poi"].Q_kVAr < 0


def test_inductivo_produce_q_poi_positivo():
    planta = _planta_pequena()
    nodos, _ = resolver_flujo(planta, 100, 0.9)
    assert nodos["poi"].Q_kVAr > 0


def test_potencia_cero_a_25_por_ciento():
    planta = _planta_pequena()
    nodos25, _ = resolver_flujo(planta, 25, 1.0)
    nodos100, _ = resolver_flujo(planta, 100, 1.0)
    assert nodos25["poi"].P_kW < nodos100["poi"].P_kW
