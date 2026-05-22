"""Exportación de la curva PQ a CSV."""

from __future__ import annotations

from pathlib import Path

import pandas as pd


def exportar_csv(df: pd.DataFrame, path: Path | str) -> Path:
    """Escribe el DataFrame de la curva PQ a un CSV (UTF-8, separador coma).

    Returns
    -------
    Path : ruta absoluta del archivo escrito.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, encoding="utf-8")
    return path.resolve()
