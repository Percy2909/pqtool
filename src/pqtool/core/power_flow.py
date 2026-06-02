"""Flujo de potencia simplificado aguas arriba: inversor → POI.

Propagación directa (no iterativa) en una topología radial:

    [Inversor] ──cable BT──> [Trafo MT/BT] ──cable MT──> [Celdas PV (MT)]
        ──Trafo AT/MT──> [Barra AT] ──Línea AT──> [POI]

Para cada rama:
    P_sup = P_inf − P_loss_rama        (signo: inyecta hacia el POI)
    Q_sup = Q_inf − Q_loss_rama
    V_sup ≈ V_inf · (1 − dV_rama%/100)  → tensión disminuye con la corriente
                                          y aumenta con la generación capacitiva

TODO: Paso 4 — iteración con derrateo por tensión (Newton-Raphson sobre V_inv
para cumplir consigna de V_POI y límites de inversor). En este MVP el cálculo
es directo: se asume V en cada barra a partir de la consigna del POI.
"""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Dict, List, Tuple

from pqtool.core.derateo import p_max_por_temperatura, factor_tension, s_max_2d
from pqtool.core.losses import (
    caida_tension_cable,
    caida_tension_trafo,
    perdidas_cable_bt,
    perdidas_cable_mt,
    perdidas_linea_at,
    perdidas_trafo_at_mt,
    perdidas_trafo_mt_bt,
)
from pqtool.core.models import Inversor, NodoEstado, Planta, RamaEstado


def pu_inv_efectivo(inversor: Inversor) -> float:
    """Tensión en bornes [pu] del inversor a partir de ``V_inv_kV``.

    Si el inversor declara ``V_ac_nom_V`` (tensión AC nominal), el P.U se
    deriva de ``V_inv_kV / V_ac_nom`` — así el derrateo de ``S_max`` sigue
    automáticamente a ``V_inv`` durante la iteración de consigna V_POI.
    Si no, se asume 1.0 pu (compatibilidad con presets sin tensión nominal).
    """
    if inversor.V_ac_nom_V:
        return inversor.V_inv_kV * 1000.0 / inversor.V_ac_nom_V
    return 1.0


def limites_efectivos_inversor(
    inversor: Inversor, T_amb_C: float, V_pu: float | None = None
) -> Tuple[float, float, float]:
    """Calcula (P_max, S_max, Q_max) efectivos para un escenario (T, P.U bornes).

    - ``P_max``: interpolado de ``derateo_temp`` o, si no hay, ``P_nom_kW``.
    - ``S_max`` (prioridad descendente):
        1. Tabla 2D ``s_max_pu_tamb`` si existe y ``usar_s_max_pu`` ⇒
           ``s_max_2d(T, P.U)`` (fuente preferente, Excel «Datos Inv_2»).
        2. ``derateo_voltaje`` separable (legacy) ⇒ ``P_max·f_voltaje(P.U)``.
        3. Sin tabla 2D y ``usar_s_max_pu = False`` ⇒ ``P_max·min(P.U, 1.0)``
           (columna «S_max = P_max» de la Hoja1, sin boost por sobretensión).
        4. ``S_max_kVA`` estático.
    - ``Q_max``: ``Q_max_kVAr`` del inversor, o ``inf`` si no se declara.

    El ``V_pu`` (tensión en bornes) por defecto se deriva del propio inversor
    (``pu_inv_efectivo``); pásalo explícito solo para forzar un escenario.
    """
    PU = pu_inv_efectivo(inversor) if V_pu is None else V_pu

    if inversor.derateo_temp is not None:
        P_max = p_max_por_temperatura(T_amb_C, inversor.derateo_temp)
    else:
        P_max = inversor.P_nom_kW

    if inversor.usar_s_max_pu and inversor.s_max_pu_tamb:
        S_max = s_max_2d(
            T_amb_C, PU, inversor.s_max_pu_tamb,
            PU_min=inversor.PU_min, PU_max=inversor.PU_max,
        )
    elif inversor.derateo_voltaje is not None:
        S_max = P_max * factor_tension(PU, inversor.derateo_voltaje)
    elif not inversor.usar_s_max_pu and inversor.derateo_temp is not None:
        S_max = P_max * min(PU, 1.0)
    else:
        S_max = inversor.S_max_kVA

    Q_max = inversor.Q_max_kVAr if inversor.Q_max_kVAr is not None else float("inf")
    return P_max, S_max, Q_max


def punto_operacion_inversor(
    P_nom_kW: float,
    porcentaje_P_DC: float,
    FP_inv: float,
    V_inv_kV: float,
    S_max_kVA: float | None = None,
    P_max_kW: float | None = None,
    Q_max_kVAr: float | None = None,
) -> NodoEstado:
    """Calcula P, Q, S, I, FP en bornes del inversor.

    Fórmulas:
        P_inv = P_nom · (%P_DC / 100)
        Q_inv = P_inv · tan(acos(FP_inv))        FP < 0 ⇒ capacitivo
        S_inv = √(P² + Q²)
        I_inv = S_inv · 1000 / (√3 · V_inv · 1000) = S_inv / (√3 · V_inv)
                                                         (S en kVA, V en kV, I en A)

    Modelo de clamp (preserva FP comandado — "PF mode" de Sungrow):

        S_req  = P_req / |FP|
        S_op_max = min(S_max,  P_max / |FP|)
        S_op   = min(S_req, S_op_max)
        P_op   = S_op · |FP|
        Q_op   = signo_Q · S_op · sin(acos(|FP|))

    El cálculo de ``S_op_max`` combina ambas restricciones (térmica + chip DC)
    en una única envolvente sobre S antes de proyectar a P y Q. Así el FP
    comandado se respeta exactamente y el resultado coincide con el modelo
    del Excel PV Malambo (Sungrow_Rev1) que opera a S=S_max y P = S·|FP|.

    El parámetro opcional ``Q_max_kVAr`` (modo Q(t)) limita el reactivo
    independientemente del FP: si tras el cálculo ``|Q_op| > Q_max``, se
    reduce Q a ±Q_max y se recalcula S y FP efectivo.

    Convención de signo del FP en este modelo:
        FP > 0  → inductivo (Q > 0, absorbe reactivos desde la red)
        FP < 0  → capacitivo (Q < 0, inyecta reactivos)
        FP = 1  → unitario (Q = 0)
    """
    P_req = P_nom_kW * (porcentaje_P_DC / 100.0)
    fp_mag = max(min(abs(FP_inv), 1.0), 1e-6)
    signo_Q = 1.0 if FP_inv > 0 else -1.0

    # Envolvente máxima sobre S combinando S_max y P_max
    S_op_max = math.inf
    if S_max_kVA is not None and S_max_kVA > 0:
        S_op_max = min(S_op_max, S_max_kVA)
    if P_max_kW is not None and P_max_kW > 0:
        S_op_max = min(S_op_max, P_max_kW / fp_mag)

    S_req = P_req / fp_mag
    S_inv = min(S_req, S_op_max)

    P_inv = S_inv * fp_mag
    Q_inv = signo_Q * S_inv * math.sqrt(max(1.0 - fp_mag**2, 0.0))

    # Clamp Q_max (firmware Q(t)) — sobre-escribe la convención FP
    if Q_max_kVAr is not None and Q_max_kVAr > 0 and abs(Q_inv) > Q_max_kVAr:
        Q_inv = math.copysign(Q_max_kVAr, Q_inv)
        S_inv = math.sqrt(P_inv**2 + Q_inv**2)

    I_inv = S_inv / (math.sqrt(3.0) * V_inv_kV) if V_inv_kV > 0 else 0.0
    fp_efectivo = (P_inv / S_inv) if S_inv > 0 else 1.0
    if Q_inv < 0:
        fp_efectivo = -fp_efectivo  # mantén convención: cap → FP negativo en reporte

    return NodoEstado(
        nombre="inversor",
        P_kW=P_inv,
        Q_kVAr=Q_inv,
        S_kVA=S_inv,
        I_A=I_inv,
        FP=fp_efectivo,
        V_kV=V_inv_kV,
    )


# Tolerancia para considerar Q≈0 al asignar signo al FP. Evita que pequeñas
# pérdidas reactivas hagan que un punto a FP=1 aparezca como capacitivo en el reporte.
_TOL_Q_PARA_FP = 1.0  # kVAr


def _fp_de(P_kW: float, Q_kVAr: float) -> Tuple[float, float, float]:
    """Devuelve (S, FP_con_signo, signo_cap). FP_con_signo: '−' = capacitivo.

    Si ``|Q|`` está por debajo de la tolerancia se considera operación unitaria
    (FP positivo). Esto evita que pequeñas pérdidas reactivas hagan que un punto
    con FP_inv=1 aparezca como capacitivo en los reportes.
    """
    S = math.sqrt(P_kW**2 + Q_kVAr**2)
    if S <= 0:
        return 0.0, 1.0, 1.0
    fp = abs(P_kW) / S
    if Q_kVAr < -_TOL_Q_PARA_FP:
        fp = -fp  # capacitivo
    signo_cap = -1.0 if Q_kVAr < -_TOL_Q_PARA_FP else 1.0
    return S, fp, signo_cap


def resolver_flujo(
    planta: Planta,
    porcentaje_P_DC: float,
    FP_inv: float,
    V_poi_pu: float | None = None,
) -> Tuple[Dict[str, NodoEstado], List[RamaEstado]]:
    """Resuelve el flujo aguas arriba para un punto de operación.

    Devuelve el estado eléctrico de cada nodo (``inversor``, ``bt``, ``mt_ct``,
    ``mt_pv``, ``at``, ``poi``) y la lista de ramas con sus pérdidas y ΔV.

    Notas
    -----
    - La propagación es directa: a P,Q del extremo inferior se les resta la
      pérdida de la rama para obtener P,Q en el extremo superior.
    - El factor de escala se aplica en ``mt_pv`` para representar la suma del
      resto de CTs equivalentes al de referencia.
    - La tensión se aproxima multiplicativamente: ``V_sup = V_inf · (1 − dV%/100)``.
      (Caída de tensión aguas abajo ⇒ V crece hacia el POI cuando hay inyección
      capacitiva neta y decrece con inyección inductiva).
    """
    if V_poi_pu is None:
        V_poi_pu = planta.V_poi_pu

    # ----------------------------- INVERSOR --------------------------------
    # S_max se derratea por la tensión en BORNES del inversor (P.U_inv), que se
    # deriva de V_inv_kV/V_ac_nom — no por la tensión en el POI. Así la
    # iteración de consigna V_POI (que ajusta V_inv) actualiza S_max acorde.
    P_max_kW, S_max_kVA, Q_max_kVAr = limites_efectivos_inversor(
        planta.inversor, planta.T_amb_C
    )
    nodo_inv = punto_operacion_inversor(
        planta.inversor.P_nom_kW,
        porcentaje_P_DC,
        FP_inv,
        planta.inversor.V_inv_kV,
        S_max_kVA=S_max_kVA,
        P_max_kW=P_max_kW,
        Q_max_kVAr=Q_max_kVAr if Q_max_kVAr != float("inf") else None,
    )

    capacitivo = nodo_inv.Q_kVAr < 0
    ramas: List[RamaEstado] = []

    # Factores de escala para pasar pérdidas locales (por-inversor o por-CT) a
    # totales de planta a la hora de REPORTAR las ramas. El cálculo de P,Q a
    # lo largo del flujo usa los valores locales y aplica ``factor_escala`` solo
    # en mt_pv (consistente con el spec).
    f_inv_total = planta.n_inversores_total  # nº de inversores reales en planta
    f_ct_total = planta.factor_escala  # nº equivalente de "CTs de referencia"

    # --------------------------- CABLE BT (1 inversor → trafo MT/BT) --------
    P_loss_bt, Q_loss_bt = perdidas_cable_bt(nodo_inv.I_A, planta.cable_bt)
    dV_bt = caida_tension_cable(
        nodo_inv.I_A,
        planta.cable_bt.R_ohm_km,
        planta.cable_bt.X_ohm_km,
        planta.cable_bt.longitud_km,
        FP=abs(nodo_inv.FP),
        V_kV=planta.inversor.V_inv_kV,
        circuitos=planta.cable_bt.circuitos,
        capacitivo=capacitivo,
    )
    ramas.append(
        RamaEstado("cable_bt", P_loss_bt * f_inv_total, Q_loss_bt * f_inv_total, dV_bt)
    )

    P_bt = nodo_inv.P_kW - P_loss_bt
    Q_bt = nodo_inv.Q_kVAr - Q_loss_bt
    V_bt = planta.inversor.V_inv_kV * (1 - dV_bt / 100.0)
    S_bt, fp_bt, _ = _fp_de(P_bt, Q_bt)
    I_bt = S_bt / (math.sqrt(3.0) * V_bt) if V_bt > 0 else 0.0
    nodo_bt = NodoEstado("bt", P_bt, Q_bt, S_bt, I_bt, fp_bt, V_bt)

    # ----------------- TRAFO MT/BT (suma de inversores por CT) --------------
    # En el lado MT del CT se acumulan los `n_inversores_por_ct` inversores.
    P_bt_ct = P_bt * planta.n_inversores_por_ct
    Q_bt_ct = Q_bt * planta.n_inversores_por_ct
    S_bt_ct = math.sqrt(P_bt_ct**2 + Q_bt_ct**2)
    P_loss_tmtbt, Q_loss_tmtbt = perdidas_trafo_mt_bt(S_bt_ct, planta.trafo_mt_bt)
    dV_tmtbt = caida_tension_trafo(
        S_bt_ct,
        planta.trafo_mt_bt.S_nom_MVA * 1000.0,
        planta.trafo_mt_bt.Zcc_pct,
        FP=abs(fp_bt),
        Pcu_kW=planta.trafo_mt_bt.Pcu_kW,
        capacitivo=capacitivo,
    )
    ramas.append(
        RamaEstado("trafo_mt_bt", P_loss_tmtbt * f_ct_total, Q_loss_tmtbt * f_ct_total, dV_tmtbt)
    )

    P_mt_ct = P_bt_ct - P_loss_tmtbt
    Q_mt_ct = Q_bt_ct - Q_loss_tmtbt
    V_mt_ct = planta.trafo_mt_bt.V_prim_kV * (1 - dV_tmtbt / 100.0)
    S_mt_ct, fp_mt_ct, _ = _fp_de(P_mt_ct, Q_mt_ct)
    I_mt_ct = S_mt_ct / (math.sqrt(3.0) * V_mt_ct) if V_mt_ct > 0 else 0.0
    nodo_mt_ct = NodoEstado("mt_ct", P_mt_ct, Q_mt_ct, S_mt_ct, I_mt_ct, fp_mt_ct, V_mt_ct)

    # ----------------- CABLE MT (CT → celdas PV) ----------------------------
    # Usamos el promedio ponderado por longitud o, en su defecto, el primero.
    cable_mt = _cable_mt_equivalente(planta)
    P_loss_mt, Q_loss_mt = perdidas_cable_mt(I_mt_ct, cable_mt)
    dV_mt = caida_tension_cable(
        I_mt_ct,
        cable_mt.R_ohm_km,
        cable_mt.X_ohm_km,
        cable_mt.longitud_km,
        FP=abs(fp_mt_ct),
        V_kV=V_mt_ct,
        circuitos=cable_mt.circuitos,
        capacitivo=capacitivo,
    )
    ramas.append(
        RamaEstado("cable_mt", P_loss_mt * f_ct_total, Q_loss_mt * f_ct_total, dV_mt)
    )

    P_mt_pv_unitario = P_mt_ct - P_loss_mt
    Q_mt_pv_unitario = Q_mt_ct - Q_loss_mt

    # Suma de todos los CTs en celdas PV mediante factor de escala
    P_mt_pv = P_mt_pv_unitario * planta.factor_escala
    Q_mt_pv = Q_mt_pv_unitario * planta.factor_escala
    S_mt_pv, fp_mt_pv, _ = _fp_de(P_mt_pv, Q_mt_pv)
    V_mt_pv = V_mt_ct * (1 - dV_mt / 100.0)
    I_mt_pv = S_mt_pv / (math.sqrt(3.0) * V_mt_pv) if V_mt_pv > 0 else 0.0
    nodo_mt_pv = NodoEstado("mt_pv", P_mt_pv, Q_mt_pv, S_mt_pv, I_mt_pv, fp_mt_pv, V_mt_pv)

    # ----------------- TRAFO AT/MT (opcional) -------------------------------
    if planta.trafo_at_mt is not None:
        P_loss_tatmt, Q_loss_tatmt = perdidas_trafo_at_mt(S_mt_pv, planta.trafo_at_mt)
        dV_tatmt = caida_tension_trafo(
            S_mt_pv,
            planta.trafo_at_mt.S_nom_MVA * 1000.0,
            planta.trafo_at_mt.Zcc_pct,
            FP=abs(fp_mt_pv),
            Pcu_kW=planta.trafo_at_mt.Pcu_kW,
            capacitivo=capacitivo,
        )
        ramas.append(RamaEstado("trafo_at_mt", P_loss_tatmt, Q_loss_tatmt, dV_tatmt))

        P_at = P_mt_pv - P_loss_tatmt
        Q_at = Q_mt_pv - Q_loss_tatmt
        V_at = planta.trafo_at_mt.V_prim_kV * (1 - dV_tatmt / 100.0)
        S_at, fp_at, _ = _fp_de(P_at, Q_at)
        I_at = S_at / (math.sqrt(3.0) * V_at) if V_at > 0 else 0.0
        nodo_at = NodoEstado("at", P_at, Q_at, S_at, I_at, fp_at, V_at)
    else:
        nodo_at = replace(nodo_mt_pv, nombre="at")

    # ----------------- LÍNEA AT (opcional) ----------------------------------
    if planta.linea_at is not None:
        P_loss_linea, Q_loss_linea = perdidas_linea_at(nodo_at.I_A, planta.linea_at)
        dV_linea = caida_tension_cable(
            nodo_at.I_A,
            planta.linea_at.R_ohm_km,
            planta.linea_at.X_ohm_km,
            planta.linea_at.longitud_km,
            FP=abs(nodo_at.FP),
            V_kV=nodo_at.V_kV,
            circuitos=planta.linea_at.circuitos,
            capacitivo=capacitivo,
        )
        ramas.append(RamaEstado("linea_at", P_loss_linea, Q_loss_linea, dV_linea))

        P_poi = nodo_at.P_kW - P_loss_linea
        Q_poi = nodo_at.Q_kVAr - Q_loss_linea
    else:
        P_poi = nodo_at.P_kW
        Q_poi = nodo_at.Q_kVAr

    S_poi, fp_poi, _ = _fp_de(P_poi, Q_poi)
    V_poi = (
        planta.trafo_at_mt.V_prim_kV * V_poi_pu
        if planta.trafo_at_mt is not None
        else nodo_at.V_kV * V_poi_pu
    )
    I_poi = S_poi / (math.sqrt(3.0) * V_poi) if V_poi > 0 else 0.0
    nodo_poi = NodoEstado("poi", P_poi, Q_poi, S_poi, I_poi, fp_poi, V_poi)

    nodos = {
        "inversor": nodo_inv,
        "bt": nodo_bt,
        "mt_ct": nodo_mt_ct,
        "mt_pv": nodo_mt_pv,
        "at": nodo_at,
        "poi": nodo_poi,
    }
    return nodos, ramas


# --------------------------------------------------------------------------- #
# Iteración: consigna V_POI (Paso 4 — Newton-Raphson simplificado)
# --------------------------------------------------------------------------- #


def _v_poi_natural_desde_v_inv(
    planta: Planta, V_inv_kV: float, ramas: List[RamaEstado]
) -> float:
    """Cascada V_inv → V_POI usando ratios de trafos y dV de cada rama.

    Para cada elemento serie:
        V_aguas_arriba = V_aguas_abajo · ratio_trafo · (1 − dV_rama%/100)

    donde ``ratio_trafo = V_prim/V_sec`` para trafos (cables/líneas usan ratio=1).
    """
    dV = {r.nombre: r.dV_pct for r in ramas}

    V = V_inv_kV
    # Cable BT
    V *= (1 - dV.get("cable_bt", 0) / 100.0)
    # Trafo MT/BT
    if planta.trafo_mt_bt is not None:
        ratio = planta.trafo_mt_bt.V_prim_kV / planta.trafo_mt_bt.V_sec_kV
        V *= ratio * (1 - dV.get("trafo_mt_bt", 0) / 100.0)
    # Cable MT
    V *= (1 - dV.get("cable_mt", 0) / 100.0)
    # Trafo AT
    if planta.trafo_at_mt is not None:
        ratio = planta.trafo_at_mt.V_prim_kV / planta.trafo_at_mt.V_sec_kV
        V *= ratio * (1 - dV.get("trafo_at_mt", 0) / 100.0)
    # Línea AT
    V *= (1 - dV.get("linea_at", 0) / 100.0)
    return V


def resolver_flujo_iterativo(
    planta: Planta,
    porcentaje_P_DC: float,
    FP_inv: float,
    V_poi_objetivo_pu: float,
    tolerancia_pu: float = 1e-4,
    max_iter: int = 30,
) -> Tuple[Dict[str, NodoEstado], List[RamaEstado], dict]:
    """Resuelve el flujo iterando ``V_inv_kV`` hasta cumplir consigna de V_POI.

    Útil cuando el operador del sistema fija la tensión en el POI (consigna del
    SCADA) y se necesita conocer la tensión real en barras del inversor.

    Algoritmo: secante (Newton aproximado) sobre el residuo

        g(V_inv) = V_poi_natural(V_inv) − V_poi_objetivo

    Donde ``V_poi_natural`` se calcula con :func:`_v_poi_natural_desde_v_inv`
    propagando V_inv aguas arriba a través de los ratios de los trafos y las
    caídas de cada rama.

    Returns
    -------
    nodos, ramas, info
        ``info``: ``{n_iter, residuo_kV, convergio, V_inv_final_kV, V_poi_kV}``
    """
    from dataclasses import replace as _replace

    V_nominal_poi_kV = (
        planta.trafo_at_mt.V_prim_kV
        if planta.trafo_at_mt is not None
        else (
            planta.linea_at.R_ohm_km  # nunca llega — defensa
            and planta.inversor.V_inv_kV
        )
        or planta.inversor.V_inv_kV
    )
    V_poi_objetivo_kV = V_poi_objetivo_pu * V_nominal_poi_kV
    V_inv_seed = planta.inversor.V_inv_kV

    def residuo_para(V_inv_kV: float):
        inv_nuevo = _replace(planta.inversor, V_inv_kV=V_inv_kV)
        planta_local = _replace(planta, inversor=inv_nuevo)
        nodos, ramas = resolver_flujo(
            planta_local, porcentaje_P_DC, FP_inv, V_poi_pu=V_poi_objetivo_pu
        )
        V_poi_real = _v_poi_natural_desde_v_inv(planta_local, V_inv_kV, ramas)
        return nodos, ramas, V_poi_real, V_poi_real - V_poi_objetivo_kV

    # Bracket inicial (±15 % de V_inv) — cubre el rango normativo 0.85–1.15 pu
    V_lo, V_hi = V_inv_seed * 0.85, V_inv_seed * 1.15
    _, _, _, res_lo = residuo_para(V_lo)
    _, _, _, res_hi = residuo_para(V_hi)

    V_mid = V_inv_seed
    nodos, ramas, V_poi_real, residuo = residuo_para(V_mid)
    convergio = False
    tolerancia_kV = tolerancia_pu * V_nominal_poi_kV

    for n in range(1, max_iter + 1):
        if abs(residuo) < tolerancia_kV:
            convergio = True
            break

        # Paso secante
        if abs(res_hi - res_lo) > 1e-12:
            V_next = V_hi - res_hi * (V_hi - V_lo) / (res_hi - res_lo)
        else:
            V_next = 0.5 * (V_lo + V_hi)
        # Clampear al bracket (estabilidad)
        V_next = max(min(V_next, V_hi), V_lo)

        nodos, ramas, V_poi_real, residuo = residuo_para(V_next)
        # Actualizar el bracket
        if res_lo * residuo < 0:
            V_hi, res_hi = V_next, residuo
        else:
            V_lo, res_lo = V_next, residuo
        V_mid = V_next

    # Sobreescribir V_POI con el valor calculado naturalmente
    nodos["poi"].V_kV = V_poi_real
    info = {
        "n_iter": n,
        "residuo_kV": residuo,
        "convergio": convergio,
        "V_inv_final_kV": V_mid,
        "V_poi_kV": V_poi_real,
    }
    return nodos, ramas, info


def _cable_mt_equivalente(planta: Planta):
    """Devuelve un :class:`CableMT` equivalente promediando los tramos de cada CT.

    En el MVP los CTs se modelan como ramas paralelas equivalentes; usamos un
    cable medio ponderado por longitud. Si solo hay un cable, lo devuelve tal cual.
    """
    cables = planta.cables_mt
    if not cables:
        from pqtool.core.models import CableMT  # import local para evitar ciclo

        return CableMT("eq", 0.0, 0.0, 0.0, 0.0, 1)
    if len(cables) == 1:
        return cables[0]

    total_l = sum(c.longitud_km for c in cables) or 1.0
    R = sum(c.R_ohm_km * c.longitud_km for c in cables) / total_l
    X = sum(c.X_ohm_km * c.longitud_km for c in cables) / total_l
    C = sum(c.C_uF_km * c.longitud_km for c in cables) / total_l
    L_prom = total_l / len(cables)

    from pqtool.core.models import CableMT

    return CableMT(
        ct_nombre="equivalente",
        R_ohm_km=R,
        X_ohm_km=X,
        C_uF_km=C,
        longitud_km=L_prom,
        circuitos=1,
    )
