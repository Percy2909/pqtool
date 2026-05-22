"""Carga de presets de planta desde ``data/*.json``."""

from __future__ import annotations

import json
from pathlib import Path
from typing import List

from pqtool.core.models import (
    CableBT,
    CableMT,
    Inversor,
    LineaAT,
    Planta,
    TrafoATMT,
    TrafoMTBT,
)


DATA_DIR_DEFAULT = Path(__file__).resolve().parents[3] / "data"


def listar_presets(data_dir: Path | str | None = None) -> List[Path]:
    """Devuelve los archivos ``.json`` disponibles en el directorio de datos."""
    d = Path(data_dir) if data_dir else DATA_DIR_DEFAULT
    if not d.exists():
        return []
    return sorted(p for p in d.glob("*.json") if p.is_file())


def cargar_planta(path: Path | str) -> Planta:
    """Construye una :class:`Planta` a partir de un JSON de preset.

    El esquema esperado se documenta en ``data/pv_malambo.json``.
    """
    path = Path(path)
    with path.open("r", encoding="utf-8") as fp:
        raw = json.load(fp)

    inv = Inversor(**raw["inversor"])
    trafo_mt_bt = TrafoMTBT(**raw["trafo_mt_bt"])
    cable_bt = CableBT(**raw["cable_bt"])
    cables_mt = [CableMT(**c) for c in raw["cables_mt"]]
    trafo_at_mt = TrafoATMT(**raw["trafo_at_mt"]) if raw.get("trafo_at_mt") else None
    linea_at = LineaAT(**raw["linea_at"]) if raw.get("linea_at") else None

    return Planta(
        nombre=raw.get("nombre", path.stem),
        inversor=inv,
        trafo_mt_bt=trafo_mt_bt,
        cable_bt=cable_bt,
        cables_mt=cables_mt,
        trafo_at_mt=trafo_at_mt,
        linea_at=linea_at,
        n_inversores_por_ct=raw.get("n_inversores_por_ct", 1),
        n_cts_referencia=raw.get("n_cts_referencia", 1),
        n_inversores_total=raw.get("n_inversores_total", 1),
        n_cts_planta=raw.get("n_cts_planta", 1),
        T_amb_C=raw.get("T_amb_C", 35.0),
        V_poi_pu=raw.get("V_poi_pu", 1.0),
        codigo_red=raw.get("codigo_red", ""),
    )
