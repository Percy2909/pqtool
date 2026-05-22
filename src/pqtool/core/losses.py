"""Pérdidas activas/reactivas y caída de tensión en ramas serie.

Convenciones:
- Tensiones de línea (V) en kV.
- Corrientes (I) en A.
- Resistencias y reactancias (R, X) en Ω/km, longitudes en km.
- Pérdidas en kW / kVAr (sistema trifásico equilibrado).
"""

from __future__ import annotations

import math
from typing import Tuple

from pqtool.core.models import CableBT, CableMT, LineaAT, TrafoMTBT, TrafoATMT


# --------------------------------------------------------------------------- #
# Cables / líneas
# --------------------------------------------------------------------------- #


def perdidas_cable(
    I_A: float,
    R_ohm_km: float,
    X_ohm_km: float,
    longitud_km: float,
    circuitos: int = 1,
) -> Tuple[float, float]:
    """Pérdidas activas y reactivas en un cable o línea trifásica.

    Fórmulas (sistema trifásico equilibrado, I = corriente por fase total):

        P_loss = 3 · (I/n)² · R · L   ·  n  =  3 · I² · R · L / n
        Q_loss = 3 · (I/n)² · X · L   ·  n  =  3 · I² · X · L / n

    donde ``n`` es el número de circuitos en paralelo (la corriente se reparte).

    Parameters
    ----------
    I_A : float
        Corriente total que atraviesa la rama (suma de circuitos), en A.
    R_ohm_km, X_ohm_km : float
        Resistencia y reactancia por circuito, en Ω/km.
    longitud_km : float
        Longitud de la rama, en km.
    circuitos : int
        Nº de circuitos en paralelo (≥ 1).

    Returns
    -------
    (P_loss_kW, Q_loss_kVAr) : tuple of float
    """
    if circuitos < 1:
        raise ValueError("El número de circuitos debe ser ≥ 1")
    if I_A == 0 or longitud_km == 0:
        return 0.0, 0.0

    I_por_circuito = I_A / circuitos
    P_loss_W = 3.0 * I_por_circuito**2 * R_ohm_km * longitud_km * circuitos
    Q_loss_VAr = 3.0 * I_por_circuito**2 * X_ohm_km * longitud_km * circuitos
    return P_loss_W / 1000.0, Q_loss_VAr / 1000.0


def caida_tension_cable(
    I_A: float,
    R_ohm_km: float,
    X_ohm_km: float,
    longitud_km: float,
    FP: float,
    V_kV: float,
    circuitos: int = 1,
    capacitivo: bool = False,
) -> float:
    """Caída de tensión porcentual aproximada en una rama trifásica.

    Aproximación clásica de Kapp:

        ΔV = √3 · I · (R·cosφ ± X·sinφ) · L     [V de línea]
        ΔV%  = ΔV / V_nom · 100

    El signo del término ``X·sinφ`` depende del carácter de la carga:
    inductiva (+) o capacitiva (−). Si ``capacitivo=True`` se invierte.

    Parameters
    ----------
    I_A : float
        Corriente total por la rama, en A.
    FP : float
        Factor de potencia (cos φ) en el extremo, magnitud ∈ [0, 1].
    V_kV : float
        Tensión nominal de línea, en kV.
    capacitivo : bool
        True → carga/inyección capacitiva (resta término reactivo).

    Returns
    -------
    dV_pct : float
        Caída de tensión en porcentaje (%) respecto de ``V_kV``.
    """
    if V_kV <= 0:
        raise ValueError("V_kV debe ser > 0")
    if circuitos < 1:
        raise ValueError("circuitos debe ser ≥ 1")

    cos_phi = max(min(FP, 1.0), -1.0)
    sin_phi = math.sqrt(max(1.0 - cos_phi**2, 0.0))
    signo = -1.0 if capacitivo else 1.0

    I_por_circuito = I_A / circuitos
    dV_V = math.sqrt(3.0) * I_por_circuito * (
        R_ohm_km * cos_phi + signo * X_ohm_km * sin_phi
    ) * longitud_km
    return dV_V / (V_kV * 1000.0) * 100.0


# --------------------------------------------------------------------------- #
# Transformadores
# --------------------------------------------------------------------------- #


def perdidas_trafo(
    S_kVA: float,
    S_nom_kVA: float,
    Po_kW: float,
    Pcu_kW: float,
    Zcc_pct: float,
    Qo_kVAr: float = 0.0,
) -> Tuple[float, float]:
    """Pérdidas activas y reactivas en un transformador.

    Modelo clásico de dos términos (vacío + carga):

        P_loss = P_o + P_cu · (S / S_nom)²
        Q_loss = Q_o + Q_cc · (S / S_nom)²        con  Q_cc = S_nom · Zcc%

    Parameters
    ----------
    S_kVA : float
        Potencia aparente pasante (kVA).
    S_nom_kVA : float
        Potencia aparente nominal del trafo (kVA).
    Po_kW, Pcu_kW : float
        Pérdidas en vacío y a plena carga (cobre).
    Zcc_pct : float
        Impedancia de cortocircuito en % de S_nom.
    Qo_kVAr : float
        Reactivos en vacío (si 0, se omite el término constante).

    Returns
    -------
    (P_loss_kW, Q_loss_kVAr)
    """
    if S_nom_kVA <= 0:
        raise ValueError("S_nom_kVA debe ser > 0")

    carga = S_kVA / S_nom_kVA
    P_loss = Po_kW + Pcu_kW * carga**2
    Q_cc_kVAr = S_nom_kVA * (Zcc_pct / 100.0)
    Q_loss = Qo_kVAr + Q_cc_kVAr * carga**2
    return P_loss, Q_loss


def caida_tension_trafo(
    S_kVA: float,
    S_nom_kVA: float,
    Zcc_pct: float,
    FP: float,
    Pcu_kW: float = 0.0,
    capacitivo: bool = False,
) -> float:
    """Caída de tensión porcentual aproximada en un trafo.

    Modelo de impedancia equivalente referida a S_nom:

        ε_r% = Pcu / S_nom · 100
        ε_x% = sqrt(Zcc² − ε_r²)
        ΔV%  ≈ (carga) · (ε_r·cosφ ± ε_x·sinφ)

    donde ``carga = S / S_nom`` y el signo del término reactivo depende del
    carácter de la corriente (inductiva +, capacitiva −).
    """
    if S_nom_kVA <= 0:
        raise ValueError("S_nom_kVA debe ser > 0")

    carga = S_kVA / S_nom_kVA
    eps_r = (Pcu_kW / S_nom_kVA) * 100.0 if Pcu_kW > 0 else 0.0
    eps_x = math.sqrt(max(Zcc_pct**2 - eps_r**2, 0.0))

    cos_phi = max(min(FP, 1.0), -1.0)
    sin_phi = math.sqrt(max(1.0 - cos_phi**2, 0.0))
    signo = -1.0 if capacitivo else 1.0

    return carga * (eps_r * cos_phi + signo * eps_x * sin_phi)


# --------------------------------------------------------------------------- #
# Helpers a nivel de equipo (envoltorios convenientes)
# --------------------------------------------------------------------------- #


def perdidas_cable_bt(I_A: float, cable: CableBT) -> Tuple[float, float]:
    """Pérdidas en un :class:`CableBT`."""
    return perdidas_cable(
        I_A, cable.R_ohm_km, cable.X_ohm_km, cable.longitud_km, cable.circuitos
    )


def perdidas_cable_mt(I_A: float, cable: CableMT) -> Tuple[float, float]:
    """Pérdidas en un :class:`CableMT`."""
    return perdidas_cable(
        I_A, cable.R_ohm_km, cable.X_ohm_km, cable.longitud_km, cable.circuitos
    )


def perdidas_linea_at(I_A: float, linea: LineaAT) -> Tuple[float, float]:
    """Pérdidas en una :class:`LineaAT`."""
    return perdidas_cable(
        I_A, linea.R_ohm_km, linea.X_ohm_km, linea.longitud_km, linea.circuitos
    )


def perdidas_trafo_mt_bt(S_kVA: float, trafo: TrafoMTBT) -> Tuple[float, float]:
    """Pérdidas en un :class:`TrafoMTBT`."""
    return perdidas_trafo(
        S_kVA,
        trafo.S_nom_MVA * 1000.0,
        trafo.Po_kW,
        trafo.Pcu_kW,
        trafo.Zcc_pct,
        trafo.Qo_kVAr,
    )


def perdidas_trafo_at_mt(S_kVA: float, trafo: TrafoATMT) -> Tuple[float, float]:
    """Pérdidas en un :class:`TrafoATMT`."""
    return perdidas_trafo(
        S_kVA,
        trafo.S_nom_MVA * 1000.0,
        trafo.Po_kW,
        trafo.Pcu_kW,
        trafo.Zcc_pct,
        trafo.Qo_kVAr,
    )
