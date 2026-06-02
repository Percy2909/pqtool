# pqtool — Curvas PQ para plantas fotovoltaicas

Herramienta de cálculo de **curvas P–Q en el Punto de Interconexión (POI)** de
plantas fotovoltaicas. Reemplaza una hoja Excel paramétrica y funciona como un
**DIgSILENT simplificado**: parametrizas el diseño AC (inversores, trafos,
cables, línea AT) y obtienes la curva PQ en el POI junto con el estado de cada
nodo y las pérdidas por rama.

UI: Streamlit · Cálculo: NumPy/Pandas · Gráficos: Plotly · Tests: pytest.

## Instalación

Requisito previo: **Python 3.11+**.

```bash
git clone <repo>
cd pqtool
python3.11 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

(En macOS con Homebrew puedes usar `/opt/homebrew/bin/python3.13`.)

## Ejecutar la UI

```bash
streamlit run src/pqtool/ui/app.py
```

Se abrirá en `http://localhost:8501`. Pasos típicos:

1. En el sidebar pulsa **"Cargar caso PV Malambo"** para precargar el preset.
2. Despliega *Inputs del proyecto* si quieres modificar parámetros (inversor,
   trafos, cables, escenario) y pulsa **"Aplicar inputs"**.
3. Ajusta los sliders `%P_DC` y `FP_inv` para inspeccionar nodos y pérdidas en
   el punto de operación.
4. En la sección **Curva PQ** se calcula automáticamente el barrido FP × %P_DC
   y se grafica con Plotly. Opcionalmente sube un CSV con la curva regulatoria
   (columnas `P, Q`) para superponerla.
5. Botones **Exportar a Excel** / **Exportar a CSV** descargan los resultados.

## Ejecutar los tests

```bash
pytest -q
```

Cobertura del paquete `core`:

```bash
pytest --cov=src/pqtool/core --cov-report=term-missing
```

## Estructura del proyecto

```
pqtool/
├── pyproject.toml
├── src/pqtool/
│   ├── core/
│   │   ├── models.py        # Dataclasses de equipos y estados eléctricos
│   │   ├── losses.py        # Pérdidas en cables y trafos (kW, kVAr, ΔV%)
│   │   ├── power_flow.py    # Propagación aguas arriba inversor → POI
│   │   └── pq_curve.py      # Barrido FP × %P_DC → DataFrame PQ
│   ├── io/
│   │   ├── presets.py       # Carga JSON → Planta
│   │   ├── export_excel.py  # XLSX con Inputs/Nodos/Curva PQ + gráfico
│   │   └── export_csv.py
│   └── ui/
│       ├── app.py           # Entrypoint Streamlit
│       └── components.py    # Formularios y gráficos Plotly
├── tests/                   # losses, power_flow, pq_curve, caso PV Malambo
└── data/
    └── pv_malambo.json      # Preset de validación con valores del PDF Sungrow
```

## Modelo de cálculo (resumen)

**Esquema unifilar** (aguas abajo → aguas arriba):

```
[Inversor] →cable BT→ [Trafo MT/BT] →cable MT→ [Celdas PV] →Trafo AT/MT→ [AT] →Línea AT→ [POI]
```

**Inversor:**

```
P_inv = P_nom · (%P_DC / 100)
Q_inv = P_inv · tan(acos(FP_inv))      (+ inductivo, − capacitivo)
S_inv = √(P² + Q²);  I_inv = S_inv / (√3 · V_inv)
```

**Cable / línea (n circuitos en paralelo):**

```
P_loss = 3 · (I/n)² · R · L · n     →  kW (con L en km, R en Ω/km)
Q_loss = 3 · (I/n)² · X · L · n
ΔV%    = √3 · (I/n) · (R·cosφ ± X·sinφ) · L / V · 100
```

**Transformador:**

```
P_loss = P_o + P_cu · (S/S_nom)²
Q_loss = Q_o + Q_cc · (S/S_nom)²    con  Q_cc = S_nom · Zcc%
ΔV%    ≈ (S/S_nom) · (ε_r·cosφ ± ε_x·sinφ)
```

**Propagación aguas arriba:**

```
P_sup = P_inf − P_loss
Q_sup = Q_inf − Q_loss
V_sup = V_inf · (1 − ΔV%/100)
```

**Factor de escala** para plantas con más CTs que el esquema de referencia:

```
factor_escala = N_inversores_planta / N_inversores_referencia
```

Se aplica en la salida del nodo `mt_pv` para escalar P, Q antes del trafo AT.

**Curva PQ:** se hace un barrido de **21 puntos de FP_inv** (+0.90 cap → 1.0 →
−0.90 ind, pasando por ±0.95, ±0.99, ±0.995) para cada `%P_DC ∈ {25, 50, 75,
100}`. El DataFrame de salida tiene columnas:

```
P_DC_pct · FP_inv · P_POI_kW · Q_POI_kVAr · S_POI_kVA · FP_POI · V_POI_kV
```

**Clamp por S_max del inversor:**

Si la potencia aparente solicitada (`S_req = √(P_req² + Q_req²)`) excede
`S_max_kVA`, el inversor reduce P y Q **proporcionalmente** para mantener el
FP comandado. Es la estrategia típica de inversores FV con derateo por
temperatura (Sungrow, Power Electronics, Huawei). Activar/desactivar el
clamp se hace ajustando `S_max_kVA` (un valor muy alto desactiva el clamp).

**Límite de reactivos (Q_max) y barrido completo de FP:**

Además del clamp por `S_max`, el inversor respeta un límite de reactivos
`Q_max_kVAr` (p.ej. 211.2 kVAr para el SG350HX). En el **barrido completo de
FP** (de 0.0 capacitivo a 0.0 inductivo, checkbox en la sección de curva PQ),
el reactivo satura en `±Q_max` y la aparente en `S_max`, trazando la curva de
capacidad completa (forma en «D»).

**Derateo de S_max por tensión en bornes (P.U) — tabla 2D:**

`S_max` depende de la tensión en bornes del inversor (`P.U_inv`) **y** de la
temperatura ambiente, vía la tabla bidimensional `s_max_pu_tamb`
(`{T_amb: {P.U: S_kVA}}`, fuente: Excel *Datos Inv_2*). La interpolación es
bilineal: proporcional por debajo de `PU_min`, plateau por encima de `PU_max`.
No es separable —p.ej. a 40 °C/1.05 pu la tabla da 336 kVA, no los 327.6 del
modelo `derateo_voltaje` separable (legacy, fallback si no hay tabla 2D)—.
Durante la iteración de consigna V_POI, `S_max` sigue a `V_inv` automáticamente
(`V_inv_kV = V_ac_nom·P.U/1000`).

**Iteración V_POI (Newton-Raphson):**

Cuando el operador del sistema fija la tensión en el POI, la herramienta
puede iterar sobre `V_inv` para que la propagación natural aterrice
exactamente en la consigna. Algoritmo: secante con bracket ±15 % sobre
`V_inv` (cubre el rango normativo 0.85–1.15 pu). Converge en ≤5 iteraciones
para consignas en el rango habitual. Se activa con el toggle en el sidebar
de la UI o llamando a `resolver_flujo_iterativo()`.

**Catálogo de inversores y auto-carga (Hoja1 «Datos Inv_2»):**

Archivos JSON en `data/inversores/` con curva de potencia vs temperatura,
tabla 2D `s_max_pu_tamb`, tensión AC nominal, rango P.U, FP mínimo y Q_max:

- Sungrow SG350HX / SG320HX / SG1100UD
- Huawei SUN2000-215KTL / 330KTL / 506KTL
- TBEA TS330KTL
- Power Electronics FS4200K
- ABB PVS980 (centralizado ~4.2 MVA)

Desde la UI: sidebar → **Selección de inversor** → define 4 inputs
(Modelo, T_amb, P.U_inv, ¿S_max@P.U? Sí/No) y la herramienta auto-carga los
4 outputs (P_max, S_max, Q_max, V_inv) replicando la Hoja1 del Excel. En
código: `parametros_operacion(...)` y `construir_inversor_operacion(...)`.

**Curva regulatoria CREG / CNO:**

Las curvas regulatorias (envolventes de cumplimiento) se almacenan en
`data/curvas_regulatorias/*.json` como polígonos. Incluido por defecto:
Acuerdo CNO 060 para planta declarada 50 MW. La UI superpone la curva,
marca los puntos no conformes en rojo y muestra el porcentaje de
cumplimiento.

> **Limitaciones del MVP** (ver `TODO` en `power_flow.py`):
>
> - No modela eficiencia DC→AC ni consumo de auxiliares (~3 MW residuales vs PDF en PV Malambo).
> - No simula taps de los trafos.
> - No incluye la búsqueda iterativa tipo Solver del Excel (encontrar P declarada óptima).

## Añadir un nuevo proyecto

1. Duplica `data/pv_malambo.json` con otro nombre, p.ej. `data/pv_otro.json`.
2. Edita los parámetros (inversor, trafos, cables, número de CTs, escenario).
3. Reinicia la UI (`streamlit run`) — el sidebar listará el preset automáticamente.

### Esquema JSON

```jsonc
{
  "nombre": "string",
  "codigo_red": "string",
  "T_amb_C": 35.0,
  "V_poi_pu": 1.0,

  "n_inversores_por_ct": 24,     // del esquema de referencia
  "n_cts_referencia": 1,
  "n_cts_planta": 7,
  "n_inversores_total": 170,

  "inversor": { "modelo": "...", "P_nom_kW": 350, "S_max_kVA": 336,
                "V_inv_kV": 0.8, "FP_min_cap": 0.9, "FP_min_ind": 0.9 },

  "trafo_mt_bt": { "nombre": "...", "S_nom_MVA": 9, "V_prim_kV": 34.5,
                   "V_sec_kV": 0.8, "Zcc_pct": 9.5, "Po_kW": 9, "Pcu_kW": 90,
                   "Io_pct": 0.19, "Qo_kVAr": 17.1 },

  "cable_bt":   { "R_ohm_km": 0.099, "X_ohm_km": 0.08, "longitud_km": 0.184, "circuitos": 1 },

  "cables_mt":  [ { "ct_nombre": "CT1", "R_ohm_km": 0.142, "X_ohm_km": 0.124,
                    "C_uF_km": 0.2, "longitud_km": 0.91, "circuitos": 1 } ],

  "trafo_at_mt": { "S_nom_MVA": 60, "V_prim_kV": 115, "V_sec_kV": 34.5,
                   "Zcc_pct": 13.2, "Po_kW": 24, "Pcu_kW": 300,
                   "Io_pct": 0.19, "Qo_kVAr": 114 },

  "linea_at":   { "R_ohm_km": 0.1485, "X_ohm_km": 0.404, "longitud_km": 0.8, "circuitos": 1 }
}
```

## Caso de validación: PV Malambo

`data/pv_malambo.json` contiene los parámetros extraídos del PDF
*"ANEXO I – Curva PQ – Sungrow_Rev1"*. Los tests en
`tests/test_caso_pv_malambo.py` verifican que:

- Pérdidas totales de proyecto ≈ 1 590 kW (±10 %; modelo da 1 456 kW con clamp S_max).
- P_POI a FP=1, 100 % ∈ [54 000, 57 000] kW (modelo da 55 664 kW; spec PDF
  indica 52–53 MW → gap residual ~5 % atribuido a eficiencia DC→AC y auxiliares
  no modelados).
- |FP_POI| > 0.95 en operación unitaria.
- La curva PQ contiene puntos cercanos a (P≈55 505, Q≈−11 718) y
  (P≈54 607, Q≈−21 915) con tolerancia ±5 % en P y ±10 % en Q (con clamp
  S_max el modelo acierta dentro de ±1 % en P y ±7 % en Q).
