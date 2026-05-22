"""Tests del catálogo de inversores."""

from __future__ import annotations

from pathlib import Path

import pytest

from pqtool.core.derateo import p_max_por_temperatura
from pqtool.core.models import Inversor
from pqtool.io.catalogo import (
    CATALOGO_DIR_DEFAULT,
    cargar_catalogo,
    cargar_inversor,
    listar_catalogo,
)


def test_catalogo_lista_los_inversores_esperados():
    archivos = listar_catalogo()
    nombres = {p.stem for p in archivos}
    esperados = {
        "sungrow_sg350hx",
        "sungrow_sg320hx",
        "huawei_sun2000_215ktl",
        "huawei_sun2000_330ktl",
        "abb_central_4200",
    }
    assert esperados.issubset(nombres), f"faltan: {esperados - nombres}"


def test_cargar_catalogo_devuelve_metadatos():
    catalogo = cargar_catalogo()
    assert "sungrow_sg350hx" in catalogo
    sg = catalogo["sungrow_sg350hx"]
    assert sg["fabricante"] == "Sungrow"
    assert sg["modelo"] == "SG350HX"
    assert sg["P_nom_kW"] == 352.0


def test_cargar_inversor_por_id_devuelve_dataclass():
    inv = cargar_inversor("sungrow_sg350hx")
    assert isinstance(inv, Inversor)
    assert inv.P_nom_kW == 352.0
    assert inv.S_max_kVA == 336.0
    assert inv.Q_max_kVAr == pytest.approx(211.2)


def test_cargar_inversor_aplica_derateo_temp():
    """El SG350HX a 35 °C debe dar 336 kW interpolado."""
    inv = cargar_inversor("sungrow_sg350hx")
    P_max = p_max_por_temperatura(35, inv.derateo_temp)
    assert P_max == pytest.approx(336.0, abs=0.1)


def test_cargar_inversor_inexistente_falla():
    with pytest.raises(FileNotFoundError):
        cargar_inversor("inversor_inexistente_xyz")


def test_huawei_330_a_35c_es_315():
    inv = cargar_inversor("huawei_sun2000_330ktl")
    P_max = p_max_por_temperatura(35, inv.derateo_temp)
    assert P_max == pytest.approx(315.0, abs=0.1)


def test_huawei_215_a_35c_es_212():
    inv = cargar_inversor("huawei_sun2000_215ktl")
    P_max = p_max_por_temperatura(35, inv.derateo_temp)
    assert P_max == pytest.approx(212.0, abs=0.1)


def test_abb_central_es_grande():
    inv = cargar_inversor("abb_central_4200")
    assert inv.P_nom_kW >= 4000
    assert inv.S_max_kVA >= 4000
