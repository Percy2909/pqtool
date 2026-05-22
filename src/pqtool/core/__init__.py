"""Núcleo de cálculo eléctrico: modelos, pérdidas, flujo de potencia, curva PQ."""

from pqtool.core.models import (
    Inversor,
    TrafoMTBT,
    CableBT,
    CableMT,
    TrafoATMT,
    LineaAT,
    Planta,
    NodoEstado,
    RamaEstado,
)
from pqtool.core.losses import (
    perdidas_cable,
    perdidas_trafo,
    caida_tension_cable,
)
from pqtool.core.power_flow import (
    punto_operacion_inversor,
    resolver_flujo,
    resolver_flujo_iterativo,
)
from pqtool.core.compliance import (
    cargar_curva_regulatoria,
    verificar_cumplimiento,
    resumir_cumplimiento,
)
from pqtool.core.derateo import (
    p_max_por_temperatura,
    factor_tension,
    s_max_efectivo,
)
from pqtool.core.pq_curve import (
    generar_barrido_fp,
    generar_curva_pq,
)

__all__ = [
    "Inversor",
    "TrafoMTBT",
    "CableBT",
    "CableMT",
    "TrafoATMT",
    "LineaAT",
    "Planta",
    "NodoEstado",
    "RamaEstado",
    "perdidas_cable",
    "perdidas_trafo",
    "caida_tension_cable",
    "punto_operacion_inversor",
    "resolver_flujo",
    "resolver_flujo_iterativo",
    "generar_barrido_fp",
    "generar_curva_pq",
    "cargar_curva_regulatoria",
    "verificar_cumplimiento",
    "resumir_cumplimiento",
    "p_max_por_temperatura",
    "factor_tension",
    "s_max_efectivo",
]
