"""Exportación a Excel: inputs, nodos, curva PQ y gráfico embebido."""

from __future__ import annotations

from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Dict

import pandas as pd

try:
    from openpyxl import Workbook
    from openpyxl.chart import Reference, ScatterChart, Series
    from openpyxl.utils.dataframe import dataframe_to_rows
except ImportError:  # pragma: no cover - dependencia obligatoria del proyecto
    Workbook = None  # type: ignore

from pqtool.core.models import Planta, NodoEstado


def _dataclass_a_filas(obj) -> list:
    """Aplana un dataclass a filas (clave, valor) para la hoja de inputs."""
    if is_dataclass(obj):
        return [(k, v) for k, v in asdict(obj).items()]
    return []


def _inputs_a_df(planta: Planta) -> pd.DataFrame:
    """Convierte la :class:`Planta` en un DataFrame plano clave/valor."""
    filas = []
    filas.append(("planta", planta.nombre))
    filas.append(("codigo_red", planta.codigo_red))
    filas.append(("T_amb_C", planta.T_amb_C))
    filas.append(("V_poi_pu", planta.V_poi_pu))
    filas.append(("n_inversores_por_ct", planta.n_inversores_por_ct))
    filas.append(("n_cts_referencia", planta.n_cts_referencia))
    filas.append(("n_inversores_total", planta.n_inversores_total))
    filas.append(("n_cts_planta", planta.n_cts_planta))
    filas.append(("factor_escala", planta.factor_escala))

    secciones = {
        "inversor": planta.inversor,
        "trafo_mt_bt": planta.trafo_mt_bt,
        "cable_bt": planta.cable_bt,
        "trafo_at_mt": planta.trafo_at_mt,
        "linea_at": planta.linea_at,
    }
    for nombre_seccion, obj in secciones.items():
        if obj is None:
            continue
        for k, v in _dataclass_a_filas(obj):
            filas.append((f"{nombre_seccion}.{k}", v))

    for cable in planta.cables_mt:
        for k, v in _dataclass_a_filas(cable):
            filas.append((f"cables_mt.{cable.ct_nombre}.{k}", v))

    return pd.DataFrame(filas, columns=["parametro", "valor"])


def _nodos_a_df(nodos: Dict[str, NodoEstado]) -> pd.DataFrame:
    filas = [asdict(n) for n in nodos.values()]
    return pd.DataFrame(filas)


def exportar_excel(
    path: Path | str,
    planta: Planta,
    nodos: Dict[str, NodoEstado],
    curva_pq: pd.DataFrame,
) -> Path:
    """Genera un ``.xlsx`` con hojas Inputs, Nodos, Curva PQ y un Gráfico PQ.

    Parameters
    ----------
    path : ruta de salida (carpetas se crean si no existen).
    planta : :class:`Planta` original (para la hoja Inputs).
    nodos : dict de :class:`NodoEstado` (resultado del punto de operación seleccionado).
    curva_pq : DataFrame de :func:`pqtool.core.pq_curve.generar_curva_pq`.

    Returns
    -------
    Path : ruta absoluta del archivo escrito.
    """
    if Workbook is None:
        raise RuntimeError("openpyxl no está instalado")

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    wb = Workbook()

    # --- Hoja Inputs ---
    ws_in = wb.active
    ws_in.title = "Inputs"
    df_in = _inputs_a_df(planta)
    for fila in dataframe_to_rows(df_in, index=False, header=True):
        ws_in.append(fila)

    # --- Hoja Nodos ---
    ws_nodos = wb.create_sheet("Nodos")
    df_nodos = _nodos_a_df(nodos)
    for fila in dataframe_to_rows(df_nodos, index=False, header=True):
        ws_nodos.append(fila)

    # --- Hoja Curva PQ ---
    ws_pq = wb.create_sheet("Curva PQ")
    for fila in dataframe_to_rows(curva_pq, index=False, header=True):
        ws_pq.append(fila)

    # --- Hoja Gráfico ---
    ws_chart = wb.create_sheet("Grafico")
    chart = ScatterChart()
    chart.title = "Curva PQ en el POI"
    chart.x_axis.title = "Q_POI (kVAr)"
    chart.y_axis.title = "P_POI (kW)"
    chart.style = 13

    cols = list(curva_pq.columns)
    n_filas = len(curva_pq)
    idx_P = cols.index("P_POI_kW") + 1
    idx_Q = cols.index("Q_POI_kVAr") + 1

    for pct, grupo in curva_pq.groupby("P_DC_pct"):
        # Escribir los pares (Q, P) del grupo en columnas auxiliares dentro de la hoja gráfico
        col_q_letter = ws_chart.max_column + 1
        col_p_letter = ws_chart.max_column + 2
        ws_chart.cell(row=1, column=col_q_letter, value=f"Q@{pct}%")
        ws_chart.cell(row=1, column=col_p_letter, value=f"P@{pct}%")
        for i, (q, p) in enumerate(zip(grupo["Q_POI_kVAr"], grupo["P_POI_kW"]), start=2):
            ws_chart.cell(row=i, column=col_q_letter, value=q)
            ws_chart.cell(row=i, column=col_p_letter, value=p)
        x_ref = Reference(ws_chart, min_col=col_q_letter, max_col=col_q_letter,
                          min_row=2, max_row=len(grupo) + 1)
        y_ref = Reference(ws_chart, min_col=col_p_letter, max_col=col_p_letter,
                          min_row=2, max_row=len(grupo) + 1)
        serie = Series(y_ref, x_ref, title=f"{int(pct)} % P_DC")
        chart.series.append(serie)

    ws_chart.add_chart(chart, "L2")

    wb.save(path)
    return path.resolve()
