"""Tests de la iteración Newton para consigna V_POI."""

from __future__ import annotations

import pytest

from pqtool.core.models import (
    CableBT, CableMT, Inversor, LineaAT, Planta, TrafoATMT, TrafoMTBT,
)
from pqtool.core.power_flow import resolver_flujo_iterativo


def _planta_completa() -> Planta:
    return Planta(
        nombre="iter-test",
        inversor=Inversor("inv", 1000, 1000, 0.4),
        trafo_mt_bt=TrafoMTBT("t1", 1.25, 34.5, 0.4, 6, 2, 12, 0.2),
        cable_bt=CableBT(0.05, 0.05, 0.05),
        cables_mt=[CableMT("ct1", 0.1, 0.1, 0.2, 0.5)],
        trafo_at_mt=TrafoATMT(20.0, 115.0, 34.5, 12, 10, 50, 0.2),
        linea_at=LineaAT(0.15, 0.40, 1.0, 1),
        n_inversores_por_ct=1,
        n_cts_referencia=1,
        n_inversores_total=10,
        n_cts_planta=10,
    )


def test_iteracion_converge():
    """Para una consigna razonable la iteración debe converger."""
    planta = _planta_completa()
    nodos, ramas, info = resolver_flujo_iterativo(
        planta, porcentaje_P_DC=100, FP_inv=1.0, V_poi_objetivo_pu=1.0
    )
    assert info["convergio"], f"info={info}"
    assert info["n_iter"] <= 30


def test_iteracion_consigna_alta():
    """A V_poi consigna 1.05, el inversor debe subir su tensión interna."""
    planta = _planta_completa()
    _, _, info_baja = resolver_flujo_iterativo(
        planta, 100, 1.0, V_poi_objetivo_pu=1.0
    )
    _, _, info_alta = resolver_flujo_iterativo(
        planta, 100, 1.0, V_poi_objetivo_pu=1.05
    )
    assert info_alta["V_inv_final_kV"] > info_baja["V_inv_final_kV"]


def test_iteracion_v_poi_final_cerca_de_objetivo():
    planta = _planta_completa()
    _, _, info = resolver_flujo_iterativo(
        planta, 100, 1.0, V_poi_objetivo_pu=1.0, tolerancia_pu=1e-4
    )
    V_nominal = planta.trafo_at_mt.V_prim_kV
    assert abs(info["V_poi_kV"] - V_nominal) / V_nominal < 1e-3


def test_iteracion_reduce_v_inv_si_consigna_baja():
    planta = _planta_completa()
    _, _, info_baja = resolver_flujo_iterativo(
        planta, 100, 1.0, V_poi_objetivo_pu=0.95
    )
    _, _, info_alta = resolver_flujo_iterativo(
        planta, 100, 1.0, V_poi_objetivo_pu=1.05
    )
    assert info_baja["V_inv_final_kV"] < info_alta["V_inv_final_kV"]
