"""Modelos de dominio para una planta fotovoltaica.

Cada dataclass representa un equipo eléctrico o el estado eléctrico de un nodo.
Variables en español para coherencia con la práctica de ingeniería FV
(P kW, Q kVAr, S kVA, V kV, I A, FP, Zcc%).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class Inversor:
    """Inversor solar trifásico.

    Atributos
    ---------
    modelo : str
        Identificador comercial (p.ej. ``SUNGROW 350HX``).
    P_nom_kW : float
        Potencia activa nominal AC (kW), a temperatura de referencia (25–30 °C)
        y tensión nominal.
    S_max_kVA : float
        Potencia aparente máxima estática (kVA), a la temperatura de diseño
        documentada en el datasheet (p.ej. 336 kVA @ 35 °C para SG350HX).
        Si las tablas de derrateo (``derateo_temp`` / ``derateo_voltaje``) no
        están presentes, este valor se usa como clamp constante.
    V_inv_kV : float
        Tensión nominal AC en barras del inversor (kV línea-línea).
    FP_min_cap, FP_min_ind : float
        FP mínimo capacitivo / inductivo admisibles por firmware.
    Q_max_kVAr : float, opcional
        Límite de reactivos del firmware en modo Q(t). Si ``None`` no se
        aplica.
    derateo_temp : list of (T_amb_°C, P_max_kW), opcional
        Tabla de derrateo por temperatura ambiente a V = 1.0 pu. Si presente,
        ``P_max(T)`` se interpola linealmente y reemplaza al ``P_nom_kW``
        como límite del lado DC. Datos típicos del datasheet (p.ej. Fig.1 del
        documento *SG320HX/SG350HX Characteristics Curves*).
    derateo_voltaje : list of (V_pu, factor_S), opcional
        Tabla de derrateo por tensión (modelo *separable* legacy).
        ``factor_S(V)`` multiplica al límite térmico ``P_max(T)`` para obtener
        ``S_max(T, V)``. Se usa solo si no hay tabla 2D ``s_max_pu_tamb``.
    s_max_pu_tamb : dict {T_amb_°C: {P.U_inv: S_max_kVA}}, opcional
        Tabla **bidimensional** de S_max [kVA] en función de la tensión en
        bornes (P.U) y la temperatura ambiente. Es la fuente preferente cuando
        está presente y ``usar_s_max_pu`` es ``True`` (Excel *Datos Inv_2*,
        hoja «Base de Datos»). No es separable: por encima de 1.0 pu el plateau
        de S depende de la temperatura de forma no proporcional.
    V_ac_nom_V : float, opcional
        Tensión AC nominal del inversor en voltios (p.ej. 800 V para SG350HX).
        Define la relación P.U_inv ↔ V_inv: ``V_inv_kV = V_ac_nom_V·P.U/1000``.
    PU_min, PU_max : float
        Rango admisible de tensión en bornes [pu] (clamp del derrateo S_max).
    usar_s_max_pu : bool
        Si ``True`` (y hay tabla 2D) ``S_max`` se deriva de ``s_max_pu_tamb``;
        si ``False`` se usa ``S_max = P_max(T)·min(P.U, 1.0)`` (equivale a la
        columna «S_max = P_max» de la Hoja1, sin boost por sobretensión).
    """

    modelo: str
    P_nom_kW: float
    S_max_kVA: float
    V_inv_kV: float
    FP_min_cap: float = 0.90
    FP_min_ind: float = 0.90
    Q_max_kVAr: float | None = None
    derateo_temp: list | None = None
    derateo_voltaje: list | None = None
    s_max_pu_tamb: dict | None = None
    V_ac_nom_V: float | None = None
    PU_min: float = 0.75
    PU_max: float = 1.15
    usar_s_max_pu: bool = True


@dataclass
class TrafoMTBT:
    """Transformador elevador del centro de transformación (CT)."""

    nombre: str
    S_nom_MVA: float
    V_prim_kV: float       # MT (p.ej. 34.5)
    V_sec_kV: float        # BT (p.ej. 0.8)
    Zcc_pct: float
    Po_kW: float           # pérdidas en vacío
    Pcu_kW: float          # pérdidas en cortocircuito a S_nom
    Io_pct: float          # corriente de vacío (%)
    Qo_kVAr: float = 0.0   # reactivos en vacío (si se da, prevalece sobre Io_pct)


@dataclass
class CableBT:
    """Cable de baja tensión inversor → trafo MT/BT."""

    R_ohm_km: float
    X_ohm_km: float
    longitud_km: float
    circuitos: int = 1


@dataclass
class CableMT:
    """Cable de media tensión (CT → celdas PV)."""

    ct_nombre: str
    R_ohm_km: float
    X_ohm_km: float
    C_uF_km: float = 0.0
    longitud_km: float = 0.0
    circuitos: int = 1


@dataclass
class TrafoATMT:
    """Transformador elevador AT/MT (opcional)."""

    S_nom_MVA: float
    V_prim_kV: float       # AT (p.ej. 115)
    V_sec_kV: float        # MT (p.ej. 34.5)
    Zcc_pct: float
    Po_kW: float
    Pcu_kW: float
    Io_pct: float
    Qo_kVAr: float = 0.0


@dataclass
class LineaAT:
    """Línea de alta tensión barra AT → POI (opcional)."""

    R_ohm_km: float
    X_ohm_km: float
    longitud_km: float
    circuitos: int = 1


@dataclass
class Planta:
    """Esquema completo de una planta FV.

    El número de inversores y CTs del esquema de referencia se usa para
    calcular el ``factor_escala`` cuando la planta real tiene más equipos.
    """

    nombre: str
    inversor: Inversor
    trafo_mt_bt: TrafoMTBT
    cable_bt: CableBT
    cables_mt: List[CableMT]
    trafo_at_mt: Optional[TrafoATMT] = None
    linea_at: Optional[LineaAT] = None

    n_inversores_por_ct: int = 1
    n_cts_referencia: int = 1
    n_inversores_total: int = 1
    n_cts_planta: int = 1

    T_amb_C: float = 35.0
    V_poi_pu: float = 1.0
    codigo_red: str = ""

    @property
    def factor_escala(self) -> float:
        """factor_escala = N_inversores_planta / N_inversores_referencia."""
        n_ref = max(self.n_cts_referencia * self.n_inversores_por_ct, 1)
        return self.n_inversores_total / n_ref


@dataclass
class NodoEstado:
    """Estado eléctrico en una barra (snapshot de un punto de operación)."""

    nombre: str
    P_kW: float = 0.0
    Q_kVAr: float = 0.0
    S_kVA: float = 0.0
    I_A: float = 0.0
    FP: float = 1.0
    V_kV: float = 0.0


@dataclass
class RamaEstado:
    """Pérdidas y caída de tensión en una rama serie."""

    nombre: str
    P_loss_kW: float = 0.0
    Q_loss_kVAr: float = 0.0
    dV_pct: float = 0.0
