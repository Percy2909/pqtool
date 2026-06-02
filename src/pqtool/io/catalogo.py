"""Catálogo de inversores: carga JSON → :class:`Inversor`.

Incluye la auto-carga de parámetros estilo Hoja1 del Excel «Datos Inv_2»
(``parametros_operacion`` / ``construir_inversor_operacion``).
.. versionchanged:: 0.2.0 tabla 2D S_max(P.U, T_amb) y selección por 4 inputs.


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
    path = _resolver_path(id_o_path)
    if not path.exists():
        raise FileNotFoundError(f"Inversor no encontrado: {path}")

    with path.open("r", encoding="utf-8") as fp:
        raw = json.load(fp)
    return _inversor_desde_dict(raw)


_CAMPOS_INVERSOR = {
    "modelo", "P_nom_kW", "S_max_kVA", "V_inv_kV",
    "FP_min_cap", "FP_min_ind", "Q_max_kVAr",
    "derateo_temp", "derateo_voltaje",
    "s_max_pu_tamb", "V_ac_nom_V", "PU_min", "PU_max", "usar_s_max_pu",
}


def _inversor_desde_dict(raw: dict) -> Inversor:
    """Crea un :class:`Inversor` filtrando campos no soportados por el dataclass."""
    kwargs = {k: v for k, v in raw.items() if k in _CAMPOS_INVERSOR}
    if "modelo" not in kwargs:
        kwargs["modelo"] = raw.get("id", "desconocido")
    return Inversor(**kwargs)


# --------------------------------------------------------------------------- #
# Auto-carga de parámetros (Hoja1 del Excel "Datos Inv_2")
#
# A partir de 4 inputs — modelo, T_amb, P.U_inv y si se usa la tabla S_max@P.U —
# se derivan los 4 outputs del inversor: P_max, S_max, Q_max y V_inv.
# --------------------------------------------------------------------------- #


def parametros_operacion(
    raw: dict | str | Path,
    T_amb_C: float,
    PU_inv: float,
    usar_s_max_pu: bool = True,
) -> dict:
    """Calcula (P_max, S_max, Q_max, V_inv) replicando la Hoja1 del Excel.

    Parameters
    ----------
    raw : dict | str | Path
        Datos crudos del inversor (dict del catálogo) o ID/ruta del JSON.
    T_amb_C : float
        Temperatura ambiente del escenario [°C].
    PU_inv : float
        Tensión en bornes del inversor [pu].
    usar_s_max_pu : bool
        ``True`` ⇒ S_max desde la tabla 2D ``s_max_pu_tamb`` (con boost de
        sobretensión). ``False`` ⇒ ``S_max = P_max·min(P.U, 1.0)``.

    Returns
    -------
    dict con claves ``P_max_kW``, ``S_max_kVA``, ``Q_max_kVAr``, ``V_inv_kV``.
    """
    from pqtool.core.derateo import p_max_por_temperatura, s_max_2d

    if not isinstance(raw, dict):
        with _resolver_path(raw).open("r", encoding="utf-8") as fp:
            raw = json.load(fp)

    PU_min = float(raw.get("PU_min", 0.75))
    PU_max = float(raw.get("PU_max", 1.15))
    PU_clamp = max(min(PU_inv, PU_max), PU_min)

    if raw.get("derateo_temp"):
        P_max = p_max_por_temperatura(T_amb_C, raw["derateo_temp"])
    else:
        P_max = float(raw.get("P_nom_kW", 0.0))

    tabla_2d = raw.get("s_max_pu_tamb")
    if usar_s_max_pu and tabla_2d:
        S_max = s_max_2d(T_amb_C, PU_clamp, tabla_2d, PU_min=PU_min, PU_max=PU_max)
    else:
        S_max = P_max * min(PU_clamp, 1.0)

    Q_max = raw.get("Q_max_kVAr")

    V_ac_nom_V = raw.get("V_ac_nom_V")
    if V_ac_nom_V:
        V_inv_kV = V_ac_nom_V * PU_clamp / 1000.0
    else:
        V_inv_kV = float(raw.get("V_inv_kV", 0.0)) * PU_clamp

    return {
        "P_max_kW": round(P_max, 4),
        "S_max_kVA": round(S_max, 4),
        "Q_max_kVAr": Q_max,
        "V_inv_kV": round(V_inv_kV, 6),
    }


def construir_inversor_operacion(
    raw: dict | str | Path,
    T_amb_C: float,
    PU_inv: float,
    usar_s_max_pu: bool = True,
) -> Inversor:
    """Instancia un :class:`Inversor` ya configurado para el escenario (T, P.U).

    El ``V_inv_kV`` resultante corresponde a ``V_ac_nom·P.U`` y ``usar_s_max_pu``
    queda fijado, de modo que el resto del flujo (``limites_efectivos_inversor``)
    reproduce S_max coherente con la tabla 2D sin recálculos adicionales.
    """
    if not isinstance(raw, dict):
        with _resolver_path(raw).open("r", encoding="utf-8") as fp:
            raw = json.load(fp)

    params = parametros_operacion(raw, T_amb_C, PU_inv, usar_s_max_pu)
    inv = _inversor_desde_dict(raw)
    inv.V_inv_kV = params["V_inv_kV"]
    inv.usar_s_max_pu = usar_s_max_pu
    return inv


def _resolver_path(id_o_path: str | Path) -> Path:
    if isinstance(id_o_path, Path) or (
        isinstance(id_o_path, str) and id_o_path.endswith(".json")
    ):
        return Path(id_o_path)
    return CATALOGO_DIR_DEFAULT / f"{id_o_path}.json"
