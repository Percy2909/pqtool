"""Catálogo de inversores: carga JSON → :class:`Inversor`.

Cada inversor se almacena en ``data/inversores/<id>.json`` con la siguiente
estructura:

```json
{
  "id": "sungrow_sg350hx",
  "fabricante": "Sungrow",
  "modelo": "SG350HX",
  "P_nom_kW": 352.0,
  "S_max_kVA": 336.0,
  "V_inv_kV": 0.8,
  "FP_min_cap": 0.80,
  "FP_min_ind": 0.80,
  "Q_max_kVAr": 211.2,
  "derateo_temp":  [[T_amb_C, P_kW], ...],
  "derateo_voltaje": [[V_pu, factor_S], ...]
}
```
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List

from pqtool.core.models import Inversor


CATALOGO_DIR_DEFAULT = (
    Path(__file__).resolve().parents[3] / "data" / "inversores"
)


def listar_catalogo(directorio: Path | str | None = None) -> List[Path]:
    """Lista los archivos JSON disponibles en el directorio del catálogo."""
    d = Path(directorio) if directorio else CATALOGO_DIR_DEFAULT
    if not d.exists():
        return []
    return sorted(p for p in d.glob("*.json") if p.is_file())


def cargar_catalogo(directorio: Path | str | None = None) -> Dict[str, dict]:
    """Carga todos los inversores como dict ``id → datos crudos``.

    No instancia :class:`Inversor` para que la UI pueda mostrar los metadatos
    (fabricante, modelo, notas) antes de instanciar.
    """
    d = Path(directorio) if directorio else CATALOGO_DIR_DEFAULT
    catalogo: Dict[str, dict] = {}
    for path in listar_catalogo(d):
        with path.open("r", encoding="utf-8") as fp:
            raw = json.load(fp)
        catalogo[raw.get("id", path.stem)] = raw
    return catalogo


def cargar_inversor(id_o_path: str | Path) -> Inversor:
    """Carga un inversor concreto del catálogo, por ID o por ruta directa.

    Parameters
    ----------
    id_o_path : str | Path
        - Si es un ``Path`` (o string que termina en ``.json``), lo abre directamente.
        - Si es un ID (string sin extensión), busca ``<CATALOGO_DIR>/<id>.json``.
    """
    if isinstance(id_o_path, Path) or (
        isinstance(id_o_path, str) and id_o_path.endswith(".json")
    ):
        path = Path(id_o_path)
    else:
        path = CATALOGO_DIR_DEFAULT / f"{id_o_path}.json"

    if not path.exists():
        raise FileNotFoundError(f"Inversor no encontrado: {path}")

    with path.open("r", encoding="utf-8") as fp:
        raw = json.load(fp)
    return _inversor_desde_dict(raw)


def _inversor_desde_dict(raw: dict) -> Inversor:
    """Crea un :class:`Inversor` filtrando campos no soportados por el dataclass."""
    campos_validos = {
        "modelo", "P_nom_kW", "S_max_kVA", "V_inv_kV",
        "FP_min_cap", "FP_min_ind", "Q_max_kVAr",
        "derateo_temp", "derateo_voltaje",
    }
    kwargs = {k: v for k, v in raw.items() if k in campos_validos}
    if "modelo" not in kwargs:
        kwargs["modelo"] = raw.get("id", "desconocido")
    return Inversor(**kwargs)
