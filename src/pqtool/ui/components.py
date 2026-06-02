"""Componentes Streamlit reutilizables: formularios y gráficos."""

from __future__ import annotations

from dataclasses import replace as _replace
from typing import Dict

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from pqtool.core.models import (
    CableBT,
    CableMT,
    Inversor,
    LineaAT,
    NodoEstado,
    Planta,
    TrafoATMT,
    TrafoMTBT,
)


# --------------------------------------------------------------------------- #
# Formularios de inputs
# --------------------------------------------------------------------------- #


def formulario_inversor(default: Inversor) -> Inversor:
    st.subheader("Inversor")
    c1, c2, c3 = st.columns(3)
    with c1:
        modelo = st.text_input("Modelo", value=default.modelo)
        P_nom = st.number_input("P_nom (kW)", value=float(default.P_nom_kW), step=10.0)
    with c2:
        S_max = st.number_input("S_max @ 35 °C (kVA)", value=float(default.S_max_kVA), step=10.0)
        V_inv = st.number_input("V_inv (kV)", value=float(default.V_inv_kV), step=0.1, format="%.3f")
    with c3:
        fp_cap = st.number_input("FP min cap", value=float(default.FP_min_cap), step=0.01, min_value=0.0, max_value=1.0)
        fp_ind = st.number_input("FP min ind", value=float(default.FP_min_ind), step=0.01, min_value=0.0, max_value=1.0)
        Q_max = st.number_input(
            "Q_max (kVAr)",
            value=float(default.Q_max_kVAr) if default.Q_max_kVAr is not None else 0.0,
            step=10.0,
            help="Límite de reactivos del inversor. 0 ⇒ sin límite.",
        )
    # Preserva los campos no editables aquí (tablas de derrateo, V_ac_nom,
    # rango P.U, flag S_max@P.U) que vienen de la auto-carga del catálogo.
    return _replace(
        default,
        modelo=modelo,
        P_nom_kW=P_nom,
        S_max_kVA=S_max,
        V_inv_kV=V_inv,
        FP_min_cap=fp_cap,
        FP_min_ind=fp_ind,
        Q_max_kVAr=(Q_max if Q_max > 0 else None),
    )


def formulario_trafo_mt_bt(default: TrafoMTBT) -> TrafoMTBT:
    st.subheader("Trafo MT/BT (centro de transformación)")
    c1, c2, c3 = st.columns(3)
    with c1:
        nombre = st.text_input("Nombre", value=default.nombre)
        S_nom = st.number_input("S_nom (MVA)", value=float(default.S_nom_MVA), step=0.5)
    with c2:
        V_p = st.number_input("V_prim (kV) MT", value=float(default.V_prim_kV), step=0.5)
        V_s = st.number_input("V_sec (kV) BT", value=float(default.V_sec_kV), step=0.1, format="%.3f")
    with c3:
        Zcc = st.number_input("Zcc (%)", value=float(default.Zcc_pct), step=0.1)
        Po = st.number_input("Po (kW)", value=float(default.Po_kW), step=0.5)
        Pcu = st.number_input("Pcu (kW)", value=float(default.Pcu_kW), step=1.0)
        Io = st.number_input("Io (%)", value=float(default.Io_pct), step=0.01)
        Qo = st.number_input("Qo (kVAr)", value=float(default.Qo_kVAr), step=0.5)
    return TrafoMTBT(nombre, S_nom, V_p, V_s, Zcc, Po, Pcu, Io, Qo)


def formulario_cable_bt(default: CableBT) -> CableBT:
    st.subheader("Cable BT (inversor → trafo MT/BT)")
    c1, c2, c3, c4 = st.columns(4)
    R = c1.number_input("R (Ω/km)", value=float(default.R_ohm_km), step=0.01, format="%.4f")
    X = c2.number_input("X (Ω/km)", value=float(default.X_ohm_km), step=0.01, format="%.4f")
    L = c3.number_input("Longitud (km)", value=float(default.longitud_km), step=0.01, format="%.4f")
    n = c4.number_input("Circuitos", value=int(default.circuitos), step=1, min_value=1)
    return CableBT(R, X, L, int(n))


def formulario_cables_mt(default_list):
    st.subheader("Cables MT por CT")
    df_default = pd.DataFrame([c.__dict__ for c in default_list])
    edited = st.data_editor(df_default, num_rows="dynamic", use_container_width=True)
    salida = []
    for _, row in edited.iterrows():
        salida.append(
            CableMT(
                ct_nombre=str(row.get("ct_nombre", "")),
                R_ohm_km=float(row.get("R_ohm_km", 0)),
                X_ohm_km=float(row.get("X_ohm_km", 0)),
                C_uF_km=float(row.get("C_uF_km", 0)),
                longitud_km=float(row.get("longitud_km", 0)),
                circuitos=int(row.get("circuitos", 1)),
            )
        )
    return salida


def formulario_trafo_at_mt(default):
    st.subheader("Trafo AT/MT (opcional)")
    incluir = st.checkbox("Incluir trafo elevador AT/MT", value=default is not None)
    if not incluir:
        return None
    if default is None:
        default = TrafoATMT(60.0, 115.0, 34.5, 13.2, 24.0, 300.0, 0.19, 114.0)
    c1, c2, c3 = st.columns(3)
    S_nom = c1.number_input("S_nom AT (MVA)", value=float(default.S_nom_MVA), step=1.0)
    V_p = c2.number_input("V_prim (kV) AT", value=float(default.V_prim_kV), step=1.0)
    V_s = c3.number_input("V_sec (kV) MT", value=float(default.V_sec_kV), step=0.5)
    Zcc = c1.number_input("Zcc AT (%)", value=float(default.Zcc_pct), step=0.1)
    Po = c2.number_input("Po AT (kW)", value=float(default.Po_kW), step=1.0)
    Pcu = c3.number_input("Pcu AT (kW)", value=float(default.Pcu_kW), step=5.0)
    Io = c1.number_input("Io AT (%)", value=float(default.Io_pct), step=0.01)
    Qo = c2.number_input("Qo AT (kVAr)", value=float(default.Qo_kVAr), step=5.0)
    return TrafoATMT(S_nom, V_p, V_s, Zcc, Po, Pcu, Io, Qo)


def formulario_linea_at(default):
    st.subheader("Línea AT (opcional)")
    incluir = st.checkbox("Incluir línea AT al POI", value=default is not None)
    if not incluir:
        return None
    if default is None:
        default = LineaAT(0.15, 0.40, 1.0, 1)
    c1, c2, c3, c4 = st.columns(4)
    R = c1.number_input("R AT (Ω/km)", value=float(default.R_ohm_km), step=0.01, format="%.4f")
    X = c2.number_input("X AT (Ω/km)", value=float(default.X_ohm_km), step=0.01, format="%.4f")
    L = c3.number_input("L AT (km)", value=float(default.longitud_km), step=0.1, format="%.3f")
    n = c4.number_input("Circuitos AT", value=int(default.circuitos), step=1, min_value=1)
    return LineaAT(R, X, L, int(n))


def formulario_escenario(default: Planta) -> dict:
    st.subheader("Escenario")
    c1, c2, c3, c4 = st.columns(4)
    T = c1.number_input("T_amb (°C)", value=float(default.T_amb_C), step=1.0)
    V = c2.number_input("V_poi (p.u.)", value=float(default.V_poi_pu), step=0.01)
    n_inv_ct = c3.number_input("Inversores por CT (ref.)", value=int(default.n_inversores_por_ct), min_value=1, step=1)
    n_cts_ref = c4.number_input("# CTs de referencia", value=int(default.n_cts_referencia), min_value=1, step=1)
    c5, c6, c7 = st.columns(3)
    n_inv_tot = c5.number_input("# Inversores totales (planta)", value=int(default.n_inversores_total), min_value=1, step=1)
    n_cts_tot = c6.number_input("# CTs (planta)", value=int(default.n_cts_planta), min_value=1, step=1)
    codigo = c7.text_input("Código de red", value=default.codigo_red)
    return {
        "T_amb_C": T,
        "V_poi_pu": V,
        "n_inversores_por_ct": int(n_inv_ct),
        "n_cts_referencia": int(n_cts_ref),
        "n_inversores_total": int(n_inv_tot),
        "n_cts_planta": int(n_cts_tot),
        "codigo_red": codigo,
    }


# --------------------------------------------------------------------------- #
# Resultados
# --------------------------------------------------------------------------- #


def tabla_nodos(nodos: Dict[str, NodoEstado]):
    filas = []
    for n in nodos.values():
        filas.append(
            {
                "Nodo": n.nombre,
                "P (kW)": round(n.P_kW, 1),
                "Q (kVAr)": round(n.Q_kVAr, 1),
                "S (kVA)": round(n.S_kVA, 1),
                "I (A)": round(n.I_A, 1),
                "FP": round(n.FP, 4),
                "V (kV)": round(n.V_kV, 3),
            }
        )
    st.dataframe(pd.DataFrame(filas), use_container_width=True, hide_index=True)


def grafico_pq(df: pd.DataFrame, curva_red: pd.DataFrame | None = None) -> go.Figure:
    """Gráfico Plotly P (Y) vs Q (X) con una curva por %P_DC.

    Si ``df`` incluye una columna booleana ``cumple_creg``, los puntos que
    incumplen se resaltan en rojo, los demás siguen el color del grupo.
    Cuando ``curva_red`` tiene columnas P y Q (o ``P, Q``) se superpone como
    contorno rojo punteado, cerrado.
    """
    fig = go.Figure()
    tiene_compliance = "cumple_creg" in df.columns

    for pct, grupo in df.sort_values(["P_DC_pct", "FP_inv"]).groupby("P_DC_pct"):
        fig.add_trace(
            go.Scatter(
                x=grupo["Q_POI_kVAr"],
                y=grupo["P_POI_kW"],
                mode="lines+markers",
                name=f"{int(pct)} % P_DC",
                hovertemplate=(
                    "P=%{y:,.0f} kW<br>Q=%{x:,.0f} kVAr<br>"
                    "FP_inv=%{customdata[0]:.3f}<br>"
                    "FP_POI=%{customdata[1]:.3f}"
                    "<extra></extra>"
                ),
                customdata=grupo[["FP_inv", "FP_POI"]].values,
            )
        )

    if tiene_compliance:
        incumple = df[~df["cumple_creg"]]
        if not incumple.empty:
            fig.add_trace(
                go.Scatter(
                    x=incumple["Q_POI_kVAr"],
                    y=incumple["P_POI_kW"],
                    mode="markers",
                    name="No cumple",
                    marker=dict(color="red", size=10, symbol="x"),
                    hovertemplate=(
                        "FUERA DE CURVA<br>P=%{y:,.0f} kW<br>Q=%{x:,.0f} kVAr"
                        "<extra></extra>"
                    ),
                )
            )

    # Envolvente: máximo absoluto de cada FP_inv
    df_max = df.loc[df.groupby("FP_inv")["P_POI_kW"].idxmax()].sort_values("Q_POI_kVAr")
    fig.add_trace(
        go.Scatter(
            x=df_max["Q_POI_kVAr"],
            y=df_max["P_POI_kW"],
            mode="lines",
            line=dict(width=3, dash="dash"),
            name="Envolvente",
            opacity=0.5,
        )
    )
    if curva_red is not None and not curva_red.empty:
        # Cerrar el polígono volviendo al primer punto
        x_reg = list(curva_red.iloc[:, 1]) + [curva_red.iloc[0, 1]]
        y_reg = list(curva_red.iloc[:, 0]) + [curva_red.iloc[0, 0]]
        fig.add_trace(
            go.Scatter(
                x=x_reg,
                y=y_reg,
                mode="lines",
                line=dict(color="red", dash="dot", width=2),
                name="Curva regulatoria",
            )
        )
    fig.update_layout(
        xaxis_title="Q en POI (kVAr) — capacitivo (−)  ↔  inductivo (+)",
        yaxis_title="P en POI (kW)",
        legend_title="Punto de operación",
        height=600,
        hovermode="closest",
    )
    return fig
