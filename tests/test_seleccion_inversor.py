"""Tests de la auto-carga de parámetros del inversor (Hoja1 «Datos Inv_2»).

Cubre:
- Interpolación bilineal ``s_max_2d`` contra celdas conocidas del Excel.
- ``parametros_operacion``: réplica de los 4 outputs de la Hoja1.
- Derateo de S_max por tensión en bornes (P.U) y por temperatura.
- Límite de Q_max (kVAr) en el barrido completo de FP.
"""

from __future__ import annotations

import math

import pytest

from pqtool.core.derateo import s_max_2d
from pqtool.core.power_flow import (
    limites_efectivos_inversor,
    pu_inv_efectivo,
    punto_operacion_inversor,
)
from pqtool.io.catalogo import (
    cargar_catalogo,
    construir_inversor_operacion,
    parametros_operacion,
)


# --------------------------------------------------------------------------- #
# Tabla 2D S_max(P.U, T_amb)
# --------------------------------------------------------------------------- #


@pytest.fixture(scope="module")
def sg350hx():
    return cargar_catalogo()["sungrow_sg350hx"]


def test_s_max_2d_celdas_directas(sg350hx):
    """Valores tabulados exactos del Excel (sin interpolar)."""
    t = sg350hx["s_max_pu_tamb"]
    assert s_max_2d(25, 1.0, t) == pytest.approx(352.0)
    assert s_max_2d(40, 1.0, t) == pytest.approx(320.0)
    assert s_max_2d(40, 1.05, t) == pytest.approx(336.0)
    assert s_max_2d(50, 0.95, t) == pytest.approx(280.3)


def test_s_max_2d_interp_temperatura(sg350hx):
    """35 °C interpola entre 30 °C y 40 °C (Hoja1 columna «S_max @P.U»)."""
    t = sg350hx["s_max_pu_tamb"]
    # 1.05 pu: (352 @30 + 336 @40)/2 = 344
    assert s_max_2d(35, 1.05, t) == pytest.approx(344.0)
    # 1.0 pu: (352 + 320)/2 = 336
    assert s_max_2d(35, 1.0, t) == pytest.approx(336.0)
    # 0.8 pu: (281.6 + 256)/2 = 268.8
    assert s_max_2d(35, 0.8, t) == pytest.approx(268.8)


def test_s_max_2d_clamp_pu(sg350hx):
    """P.U fuera de rango: plateau arriba (1.15→1.1) y proporcional abajo."""
    t = sg350hx["s_max_pu_tamb"]
    # 1.15 pu (clamp a PU_max=1.15, plateau de 1.1) ⇒ 344 a 35 °C
    assert s_max_2d(35, 1.15, t, PU_min=0.75, PU_max=1.15) == pytest.approx(344.0)
    # 0.75 pu: extiende proporcional desde 0.8 (268.8·0.75/0.8 = 252)
    assert s_max_2d(35, 0.75, t, PU_min=0.75, PU_max=1.15) == pytest.approx(252.0)


def test_s_max_2d_clamp_temperatura(sg350hx):
    """Fuera del rango de temperatura, se mantiene el extremo."""
    t = sg350hx["s_max_pu_tamb"]
    assert s_max_2d(10, 1.0, t) == pytest.approx(352.0)   # ≤25 °C
    assert s_max_2d(80, 1.0, t) == pytest.approx(100.0)   # ≥60 °C


# --------------------------------------------------------------------------- #
# parametros_operacion — réplica de la Hoja1
# --------------------------------------------------------------------------- #


def test_hoja1_outputs_sg350hx(sg350hx):
    """SG350HX, T=35 °C, P.U=1.05, S_max@P.U=Sí ⇒ los 4 outputs de la Hoja1."""
    p = parametros_operacion(sg350hx, 35, 1.05, usar_s_max_pu=True)
    assert p["P_max_kW"] == pytest.approx(336.0, abs=0.1)
    assert p["S_max_kVA"] == pytest.approx(344.0, abs=0.1)
    assert p["Q_max_kVAr"] == pytest.approx(211.2)
    assert p["V_inv_kV"] == pytest.approx(0.84, abs=1e-3)


def test_hoja1_no_usa_tabla_pu(sg350hx):
    """S_max@P.U=No ⇒ S_max = P_max·min(P.U, 1.0) (columna «S_max = P_max»)."""
    # P.U ≥ 1 ⇒ S_max = P_max (sin boost por sobretensión)
    assert parametros_operacion(sg350hx, 35, 1.05, usar_s_max_pu=False)["S_max_kVA"] == pytest.approx(336.0)
    # P.U < 1 ⇒ proporcional
    assert parametros_operacion(sg350hx, 35, 0.90, usar_s_max_pu=False)["S_max_kVA"] == pytest.approx(302.4)


def test_2d_difiere_del_separable(sg350hx):
    """A (40 °C, 1.05 pu) la tabla 2D da 336, NO 327.6 del modelo separable."""
    s = parametros_operacion(sg350hx, 40, 1.05, usar_s_max_pu=True)["S_max_kVA"]
    assert s == pytest.approx(336.0, abs=0.1)
    assert abs(s - 320 * 1.0238) > 5  # claramente distinto del separable


def test_pu_inv_define_v_inv(sg350hx):
    """V_inv = V_ac_nom · P.U. SG350HX (800 V) a 1.05 pu ⇒ 0.84 kV."""
    inv = construir_inversor_operacion(sg350hx, 35, 1.05, True)
    assert inv.V_inv_kV == pytest.approx(0.84, abs=1e-3)
    # y pu_inv_efectivo lo recupera
    assert pu_inv_efectivo(inv) == pytest.approx(1.05, abs=1e-3)


def test_limites_efectivos_siguen_v_inv(sg350hx):
    """``limites_efectivos_inversor`` deriva el P.U de V_inv del propio inversor."""
    inv = construir_inversor_operacion(sg350hx, 40, 1.05, True)
    P_max, S_max, Q_max = limites_efectivos_inversor(inv, 40)
    assert P_max == pytest.approx(320.0, abs=0.1)
    assert S_max == pytest.approx(336.0, abs=0.1)
    assert Q_max == pytest.approx(211.2)


# --------------------------------------------------------------------------- #
# Límite de Q_max (kVAr) en el barrido completo de FP
# --------------------------------------------------------------------------- #


def test_q_max_acota_barrido_completo(sg350hx):
    """En el barrido de FP de 0 cap a 0 ind, |Q| nunca supera Q_max."""
    inv = construir_inversor_operacion(sg350hx, 35, 1.0, True)
    P_max, S_max, Q_max = limites_efectivos_inversor(inv, 35)
    fps = [i / 20.0 for i in range(-20, 21)]  # -1.0 .. 1.0
    for fp in fps:
        if fp == 0:
            continue
        n = punto_operacion_inversor(
            inv.P_nom_kW, 100, fp, inv.V_inv_kV,
            S_max_kVA=S_max, P_max_kW=P_max, Q_max_kVAr=Q_max,
        )
        assert abs(n.Q_kVAr) <= Q_max + 1e-6, f"fp={fp}: Q={n.Q_kVAr}"
        assert n.S_kVA <= S_max + 1e-6, f"fp={fp}: S={n.S_kVA}"


def test_q_max_saturado_a_fp_bajo(sg350hx):
    """A FP bajo (alto reactivo) el inversor satura en Q_max."""
    inv = construir_inversor_operacion(sg350hx, 35, 1.0, True)
    P_max, S_max, Q_max = limites_efectivos_inversor(inv, 35)
    n = punto_operacion_inversor(
        inv.P_nom_kW, 100, 0.1, inv.V_inv_kV,
        S_max_kVA=S_max, P_max_kW=P_max, Q_max_kVAr=Q_max,
    )
    assert n.Q_kVAr == pytest.approx(Q_max, abs=0.5)


# --------------------------------------------------------------------------- #
# Catálogo ampliado
# --------------------------------------------------------------------------- #


def test_catalogo_incluye_nuevos_inversores():
    cat = cargar_catalogo()
    for jid in ("tbea_ts330ktl", "huawei_sun2000_506ktl",
                "sungrow_sg1100ud", "power_electronics_fs4200k"):
        assert jid in cat, f"falta {jid}"


def test_tbea_tiene_tabla_2d():
    """TBEA TS330KTL trae tabla S_max@P.U; a 35 °C/1.0 pu ⇒ ~354.75 (interp)."""
    tbea = cargar_catalogo()["tbea_ts330ktl"]
    # 35 °C entre 30 (363) y 40 (330) a 1.0 pu ⇒ 346.5
    s = parametros_operacion(tbea, 35, 1.0, True)["S_max_kVA"]
    assert s == pytest.approx((363 + 330) / 2, abs=0.1)
