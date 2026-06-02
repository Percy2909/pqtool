"""Entrypoint Streamlit de la herramienta de curvas PQ.

Ejecutar con:

    streamlit run src/pqtool/ui/app.py
"""

from __future__ import annotations

import io
import sys
import tempfile
from pathlib import Path

# --- Streamlit Cloud: garantiza importar el paquete desde el código fuente
# montado (src/) y no desde una copia instalada potencialmente cacheada/obsoleta.
# app.py está en src/pqtool/ui/ ⇒ parents[2] == src/.
_SRC_DIR = Path(__file__).resolve().parents[2]
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

import pandas as pd
import streamlit as st

from dataclasses import replace as _replace

from pqtool.core.compliance import (
    cargar_curva_regulatoria,
    resumir_cumplimiento,
    verificar_cumplimiento,
)
from pqtool.core.models import Planta
from pqtool.core.power_flow import resolver_flujo, resolver_flujo_iterativo
from pqtool.core.pq_curve import generar_barrido_fp, generar_curva_pq
from pqtool.io.catalogo import (
    cargar_catalogo,
    construir_inversor_operacion,
    parametros_operacion,
)
from pqtool.io.export_csv import exportar_csv
from pqtool.io.export_excel import exportar_excel
from pqtool.io.presets import cargar_planta, listar_presets
from pqtool.ui import components as comp


DATA_DIR = Path(__file__).resolve().parents[3] / "data"
DEFAULT_PRESET = DATA_DIR / "pv_malambo.json"
CURVAS_REG_DIR = DATA_DIR / "curvas_regulatorias"


# --------------------------------------------------------------------------- #
# State helpers
# --------------------------------------------------------------------------- #


def _cargar_default() -> Planta:
    if DEFAULT_PRESET.exists():
        return cargar_planta(DEFAULT_PRESET)
    raise FileNotFoundError(f"No se encuentra el preset por defecto: {DEFAULT_PRESET}")


def _get_planta() -> Planta:
    if "planta" not in st.session_state:
        st.session_state["planta"] = _cargar_default()
    return st.session_state["planta"]


def _set_planta(planta: Planta) -> None:
    st.session_state["planta"] = planta


# --------------------------------------------------------------------------- #
# UI
# --------------------------------------------------------------------------- #


def main() -> None:
    st.set_page_config(page_title="PQ Tool — Curvas PQ FV", layout="wide")
    st.title("Herramienta de Curvas PQ — Plantas Fotovoltaicas")
    st.caption("DIgSILENT simplificado: parametriza el diseño AC y obtén la curva PQ en el POI.")

    # ---------------------- Sidebar: preset y acciones ---------------------
    with st.sidebar:
        st.header("Proyecto")
        presets = listar_presets(DATA_DIR)
        opciones = {p.stem: p for p in presets}
        if not opciones:
            st.warning("No hay presets en data/. Edita los parámetros manualmente.")
        else:
            preset_seleccionado = st.selectbox(
                "Cargar preset",
                list(opciones.keys()),
                index=0,
                key="preset_selector",
            )
            if st.button("Cargar caso PV Malambo"):
                _set_planta(cargar_planta(DATA_DIR / "pv_malambo.json"))
                st.success("Caso PV Malambo cargado.")
            if st.button("Recargar preset seleccionado"):
                _set_planta(cargar_planta(opciones[preset_seleccionado]))
                st.success(f"Preset {preset_seleccionado} recargado.")

        st.divider()
        st.header("Selección de inversor")
        st.caption(
            "Auto-carga de P_max, S_max, Q_max y V_inv a partir de 4 inputs "
            "(réplica de la Hoja1 «Datos Inv_2»)."
        )
        catalogo = cargar_catalogo()
        if catalogo:
            etiquetas = {
                k: f"{v.get('fabricante', '')} {v.get('modelo', k)}"
                for k, v in catalogo.items()
            }
            # --- Input 1: modelo (lista desplegable) ---
            id_sel = st.selectbox(
                "Modelo del inversor",
                list(catalogo.keys()),
                format_func=lambda k: etiquetas[k],
                key="catalogo_selector",
            )
            datos = catalogo[id_sel]
            # --- Inputs 2-4: T_amb, P.U_inv, S_max@P.U ---
            cA, cB = st.columns(2)
            T_amb_sel = cA.number_input(
                "T_amb (°C)", value=float(_get_planta().T_amb_C), step=1.0,
                key="sel_t_amb",
            )
            PU_inv_sel = cB.number_input(
                "P.U en inversor (bornes)",
                value=1.0, step=0.01, format="%.3f",
                min_value=float(datos.get("PU_min", 0.75)),
                max_value=float(datos.get("PU_max", 1.15)),
                key="sel_pu_inv",
            )
            tiene_2d = bool(datos.get("s_max_pu_tamb"))
            usar_pu = st.selectbox(
                "¿S_max @P.U disponible?",
                options=[True, False],
                format_func=lambda v: "Sí" if v else "No",
                index=0 if tiene_2d else 1,
                key="sel_usar_pu",
                help=(
                    "Sí: S_max se deriva de la tabla 2D S_max(P.U, T_amb) con "
                    "boost por sobretensión. No: S_max = P_max·min(P.U, 1.0)."
                ),
            )
            if usar_pu and not tiene_2d:
                st.warning(
                    "Este modelo no trae tabla S_max@P.U; se usará "
                    "S_max = P_max·min(P.U, 1.0)."
                )

            # --- Outputs derivados (los 4 parámetros) ---
            params = parametros_operacion(datos, T_amb_sel, PU_inv_sel, usar_pu)
            o1, o2 = st.columns(2)
            o1.metric("P_max (kW)", f"{params['P_max_kW']:.1f}")
            o2.metric("S_max (kVA)", f"{params['S_max_kVA']:.1f}")
            o3, o4 = st.columns(2)
            o3.metric(
                "Q_max (kVAr)",
                "n/a" if params["Q_max_kVAr"] is None else f"{params['Q_max_kVAr']:.1f}",
            )
            o4.metric("V_inv (kV)", f"{params['V_inv_kV']:.3f}")

            if st.button("Aplicar inversor + escenario"):
                planta_actual = _get_planta()
                inv_nuevo = construir_inversor_operacion(
                    datos, T_amb_sel, PU_inv_sel, usar_pu
                )
                _set_planta(
                    _replace(planta_actual, inversor=inv_nuevo, T_amb_C=T_amb_sel)
                )
                st.success(
                    f"{etiquetas[id_sel]} aplicado · T={T_amb_sel:.0f} °C · "
                    f"P.U={PU_inv_sel:.3f} · S_max={params['S_max_kVA']:.1f} kVA"
                )

        st.divider()
        st.header("Modo de cálculo")
        usar_iteracion = st.checkbox(
            "Iterar V_inv para cumplir consigna V_POI",
            value=False,
            help=(
                "Activa el método Newton-Raphson sobre V_inv hasta que la tensión "
                "natural en POI iguale la consigna. Más realista para topologías "
                "con caídas significativas, pero más lento (×30 iteraciones)."
            ),
            key="iterar_v_poi",
        )

    planta = _get_planta()

    # ---------------------- Sección 1 — Inputs ------------------------------
    with st.expander("1. Inputs del proyecto", expanded=False):
        inversor = comp.formulario_inversor(planta.inversor)
        trafo = comp.formulario_trafo_mt_bt(planta.trafo_mt_bt)
        cable_bt = comp.formulario_cable_bt(planta.cable_bt)
        cables_mt = comp.formulario_cables_mt(planta.cables_mt)
        trafo_at = comp.formulario_trafo_at_mt(planta.trafo_at_mt)
        linea_at = comp.formulario_linea_at(planta.linea_at)
        escenario = comp.formulario_escenario(planta)

        if st.button("Aplicar inputs"):
            _set_planta(
                Planta(
                    nombre=planta.nombre,
                    inversor=inversor,
                    trafo_mt_bt=trafo,
                    cable_bt=cable_bt,
                    cables_mt=cables_mt,
                    trafo_at_mt=trafo_at,
                    linea_at=linea_at,
                    **escenario,
                )
            )
            st.rerun()

    # ---------------------- Punto de operación ------------------------------
    st.markdown("### Punto de operación")
    c1, c2 = st.columns(2)
    pct = c1.slider("%P_DC (potencia del inversor)", 0, 100, 100, step=5)
    fp = c2.slider(
        "FP_inv  (+ inductivo, − capacitivo)",
        -1.0, 1.0, 1.0, step=0.005, format="%.3f",
    )

    if st.session_state.get("iterar_v_poi"):
        nodos, ramas, info_iter = resolver_flujo_iterativo(
            planta, pct, fp, V_poi_objetivo_pu=planta.V_poi_pu
        )
        st.info(
            f"Iteración convergió={info_iter['convergio']} · "
            f"n_iter={info_iter['n_iter']} · "
            f"V_inv ajustado={info_iter['V_inv_final_kV']:.4f} kV · "
            f"V_POI={info_iter['V_poi_kV']:.4f} kV"
        )
    else:
        nodos, ramas = resolver_flujo(planta, pct, fp)

    # ---------------------- Sección 2 — Nodos -------------------------------
    with st.expander("2. Resultados por nodo (punto de operación)", expanded=True):
        comp.tabla_nodos(nodos)

        st.markdown("**Pérdidas por rama (totales de planta)**")
        df_ramas = pd.DataFrame(
            [
                {
                    "Rama": r.nombre,
                    "P_loss (kW)": round(r.P_loss_kW, 1),
                    "Q_loss (kVAr)": round(r.Q_loss_kVAr, 1),
                    "ΔV (%)": round(r.dV_pct, 3),
                }
                for r in ramas
            ]
        )
        st.dataframe(df_ramas, use_container_width=True, hide_index=True)
        st.metric("Pérdidas activas totales (kW)", f"{sum(r.P_loss_kW for r in ramas):,.0f}")

    # ---------------------- Sección 3 — Curva PQ ----------------------------
    with st.expander("3. Curva PQ en el POI", expanded=True):
        barrido_completo = st.checkbox(
            "Barrido completo de FP (0.0 cap → 0.0 ind)",
            value=False,
            help=(
                "Recorre el FP hasta 0 en ambos sentidos. Los reactivos quedan "
                "acotados por Q_max y la potencia aparente por S_max del "
                "inversor — traza la curva de capacidad completa (forma en D)."
            ),
            key="barrido_completo",
        )
        barrido_fp = (
            generar_barrido_fp(21, fp_min_cap=0.0, fp_min_ind=0.0)
            if barrido_completo
            else None
        )
        with st.spinner("Calculando barrido FP × %P_DC..."):
            df = generar_curva_pq(
                planta, porcentajes_P_DC=(25, 50, 75, 100), barrido_fp=barrido_fp
            )

        # Selector de curva regulatoria (preset o upload)
        c_curva1, c_curva2 = st.columns(2)
        with c_curva1:
            curvas_disponibles = sorted(
                p for p in CURVAS_REG_DIR.glob("*.json") if p.is_file()
            ) if CURVAS_REG_DIR.exists() else []
            opciones_reg = {"(ninguna)": None}
            for p in curvas_disponibles:
                opciones_reg[p.stem] = p
            etiq = st.selectbox(
                "Curva regulatoria preinstalada",
                list(opciones_reg.keys()),
                index=1 if len(opciones_reg) > 1 else 0,
            )
            curva_reg = opciones_reg[etiq]
        with c_curva2:
            csv_red = st.file_uploader(
                "...o sube un CSV (columnas P, Q)", type=["csv"]
            )

        # Construir el DataFrame de curva regulatoria
        curva_red_df = None
        if curva_reg is not None:
            curva_red_df = cargar_curva_regulatoria(curva_reg)
            # adaptar formato para grafico_pq: usa columnas [P, Q]
            curva_red = curva_red_df.rename(
                columns={"P_kW": "P", "Q_kVAr": "Q"}
            )[["P", "Q"]]
        elif csv_red is not None:
            curva_red = pd.read_csv(csv_red)
            curva_red_df = pd.DataFrame({
                "Q_kVAr": curva_red.iloc[:, 1],
                "P_kW": curva_red.iloc[:, 0],
            })
        else:
            curva_red = None

        # Verificación de compliance
        df_marcado = df
        if curva_red_df is not None:
            df_marcado = verificar_cumplimiento(df, curva_red_df)
            resumen = resumir_cumplimiento(df_marcado)
            m1, m2, m3 = st.columns(3)
            m1.metric("Puntos PQ", resumen["total"])
            m2.metric("Cumplen", resumen["n_cumplen"])
            m3.metric("% cumplimiento", f"{resumen['pct_cumplen']:.1f} %")

        fig = comp.grafico_pq(df_marcado, curva_red=curva_red)
        st.plotly_chart(fig, use_container_width=True)

        st.dataframe(df_marcado.round(2), use_container_width=True, hide_index=True)

        # Botones de export ---------------------------------------------------
        c1, c2 = st.columns(2)
        with c1:
            if st.button("Exportar Excel (.xlsx)"):
                with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as fp_tmp:
                    salida = exportar_excel(fp_tmp.name, planta, nodos, df)
                with open(salida, "rb") as fp_open:
                    st.download_button(
                        "Descargar curva_pq.xlsx",
                        data=fp_open.read(),
                        file_name=f"curva_pq_{planta.nombre.replace(' ', '_')}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    )
        with c2:
            buffer = io.StringIO()
            df.to_csv(buffer, index=False)
            st.download_button(
                "Descargar curva_pq.csv",
                data=buffer.getvalue(),
                file_name=f"curva_pq_{planta.nombre.replace(' ', '_')}.csv",
                mime="text/csv",
            )


if __name__ == "__main__":
    main()
