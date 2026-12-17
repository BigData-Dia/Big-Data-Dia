"""Fase 5 (sin Streamlit): validar historico_precios.csv y abrir dashboard HTML interactivo."""
import json
import sys
import webbrowser
from pathlib import Path

import pandas as pd


BASE = Path(__file__).resolve().parent.parent
HISTORICO = BASE / "reports/historico_precios.csv"
SALIDA_HTML = BASE / "reports/dashboard_precios.html"

CLAVE_PRODUCTO = ["supermercado", "producto_id"]
CLAVE_PRECIO = CLAVE_PRODUCTO + ["fecha"]
COLUMNAS = [
    "supermercado",
    "producto_id",
    "nombre",
    "fecha",
    "precio_presentacion_eur",
    "cantidad_contenido",
    "unidad_contenido",
    "precio_por_unidad",
]
COLUMNAS_REFERENCIA = [
    "precio_por_unidad_origen",
    "unidad_precio_origen",
    "cantidad_aproximada",
    "formato",
]


def leer_categorias(valor):
    """El CSV conserva una lista JSON, por ejemplo: ["Fruta", "Frescos"]."""
    if pd.isna(valor) or not str(valor).strip():
        return ()
    try:
        categorias = json.loads(valor)
    except (TypeError, ValueError) as error:
        raise ValueError(
            'categorias debe contener una lista JSON, por ejemplo ["Fruta"].'
        ) from error
    if not isinstance(categorias, list) or any(
        not isinstance(categoria, str) or not categoria.strip()
        for categoria in categorias
    ):
        raise ValueError("categorias debe ser una lista JSON de nombres no vacíos.")
    return tuple(sorted({categoria.strip() for categoria in categorias}))


def leer_booleano(valor):
    if pd.isna(valor) or not str(valor).strip():
        return pd.NA
    opciones = {"true": True, "t": True, "false": False, "f": False}
    texto = str(valor).strip().lower()
    if texto not in opciones:
        raise ValueError(
            "cantidad_aproximada debe contener true, false o un campo vacío."
        )
    return opciones[texto]


def leer_historico(archivo):
    """Lee y valida el histórico CSV con las mismas reglas de la Fase 5."""
    datos = pd.read_csv(
        archivo,
        encoding="utf-8-sig",
        dtype={"supermercado": "string", "producto_id": "string", "nombre": "string"},
    )
    faltan = set(COLUMNAS) - set(datos.columns)
    if faltan:
        raise ValueError(f"Faltan columnas: {', '.join(sorted(faltan))}.")
    for columna in ["supermercado", "producto_id", "nombre", "unidad_contenido"]:
        datos[columna] = datos[columna].astype("string").str.strip()
    datos["supermercado"] = datos["supermercado"].str.lower()
    datos["unidad_contenido"] = datos["unidad_contenido"].str.upper()
    datos["fecha"] = pd.to_datetime(datos["fecha"], format="%Y-%m-%d", errors="raise")
    tiene_referencia = any(columna in datos for columna in COLUMNAS_REFERENCIA)
    for columna in COLUMNAS_REFERENCIA:
        if columna not in datos:
            datos[columna] = pd.NA
    for columna in [
        "precio_presentacion_eur",
        "cantidad_contenido",
        "precio_por_unidad",
        "precio_por_unidad_origen",
    ]:
        datos[columna] = pd.to_numeric(datos[columna], errors="raise")
    datos["cantidad_aproximada"] = pd.array(
        datos["cantidad_aproximada"].map(leer_booleano), dtype="boolean"
    )
    datos["unidad_precio_origen"] = (
        datos["unidad_precio_origen"]
        .astype("string")
        .str.strip()
        .str.upper()
        .replace("", pd.NA)
    )
    datos["formato"] = datos["formato"].astype("string").str.strip().replace("", pd.NA)
    obligatorias = CLAVE_PRECIO + [
        "nombre",
        "precio_presentacion_eur",
        "unidad_contenido",
    ]
    if datos[obligatorias].isna().any().any():
        raise ValueError(
            "Faltan identificadores, nombres, fechas, unidades o precios."
        )
    for columna in ["supermercado", "producto_id", "nombre"]:
        if datos[columna].eq("").any():
            raise ValueError(f"Hay valores vacíos en {columna}.")
    if not datos["unidad_contenido"].isin(["KG", "L", "UD"]).all():
        raise ValueError("Las cantidades deben estar expresadas en KG, L o UD.")
    for columna in [
        "precio_presentacion_eur",
        "cantidad_contenido",
        "precio_por_unidad",
        "precio_por_unidad_origen",
    ]:
        valores = (
            datos[columna]
            if columna == "precio_presentacion_eur"
            else datos[columna].dropna()
        )
        if not valores.between(0, float("inf"), inclusive="neither").all():
            raise ValueError(
                f"Los valores informados de {columna} deben ser positivos y finitos."
            )

    origen = datos["precio_por_unidad_origen"].notna()
    if (origen != datos["unidad_precio_origen"].notna()).any():
        raise ValueError("El precio de origen y su unidad deben informarse juntos.")
    if not datos.loc[origen, "unidad_precio_origen"].isin(["KG", "L", "UD"]).all():
        raise ValueError("La unidad del precio de origen debe ser KG, L o UD.")
    exactas = datos["cantidad_aproximada"].eq(False).fillna(False)
    calculado = datos["precio_presentacion_eur"] / datos["cantidad_contenido"]
    esperado = datos["precio_por_unidad_origen"].combine_first(
        calculado.where(exactas)
    )
    referencia_control = esperado if tiene_referencia else calculado
    comprobables = referencia_control.notna() & datos["precio_por_unidad"].notna()
    diferencia = (referencia_control - datos["precio_por_unidad"]).abs()
    if (
        diferencia.loc[comprobables]
        > 0.000001 * referencia_control.loc[comprobables].abs() + 0.000001
    ).any():
        raise ValueError(
            "El precio normalizado no coincide con su referencia o con el cálculo sobre cantidad exacta."
        )
    if (
        tiene_referencia
        and (esperado.isna() != datos["precio_por_unidad"].isna()).any()
    ):
        raise ValueError(
            "Falta el precio normalizado esperado o se ha calculado sin verificar la cantidad."
        )
    datos["precio_por_unidad"] = esperado
    unidad_esperada = datos["unidad_precio_origen"].combine_first(
        datos["unidad_contenido"]
    )
    if "unidad_precio" in datos:
        declarada = datos["unidad_precio"].astype("string").str.strip().str.upper()
        if not declarada.eq(unidad_esperada).fillna(False).all():
            raise ValueError(
                "La unidad del precio normalizado no coincide con su procedencia."
            )
    datos["unidad_precio"] = unidad_esperada
    metodo = pd.Series("sin_datos", index=datos.index)
    metodo.loc[datos["cantidad_aproximada"].isna()] = "sin_verificar"
    metodo.loc[exactas & calculado.notna()] = "calculado"
    metodo.loc[origen] = "fuente"
    if (
        "metodo_precio_por_unidad" in datos
        and not datos["metodo_precio_por_unidad"].eq(metodo).all()
    ):
        raise ValueError(
            "El método del precio normalizado no coincide con sus datos."
        )
    datos["metodo_precio_por_unidad"] = metodo
    if "categorias" in datos.columns:
        datos["categorias"] = datos["categorias"].map(leer_categorias)
    else:
        datos["categorias"] = [()] * len(datos)

    datos = datos.drop_duplicates()
    if datos.duplicated(CLAVE_PRECIO).any():
        raise ValueError(
            "Hay registros distintos para el mismo supermercado, producto y fecha."
        )
    return datos.sort_values(CLAVE_PRECIO).reset_index(drop=True)


def empaquetar_datos(datos):
    """Convierte el DataFrame validado en JSON compacto con diccionarios."""
    sups, sup_idx = [], {}
    fechas, fecha_idx = [], {}
    unidades = ["KG", "L", "UD"]
    u_idx = {u: i for i, u in enumerate(unidades)}
    metodos = ["fuente", "calculado", "sin_verificar", "sin_datos"]
    m_idx = {m: i for i, m in enumerate(metodos)}
    cats, cat_idx = [], {}
    cat_sets, cs_idx = [], {}
    nombres, nom_idx = [], {}
    formatos, fmt_idx = [], {}
    filas = []

    for r in datos.itertuples(index=False):
        s = r.supermercado
        if s not in sup_idx:
            sup_idx[s] = len(sups)
            sups.append(s)
        f = r.fecha.strftime("%Y-%m-%d")
        if f not in fecha_idx:
            fecha_idx[f] = len(fechas)
            fechas.append(f)
        n = r.nombre
        if n not in nom_idx:
            nom_idx[n] = len(nombres)
            nombres.append(n)
        c_ids = []
        for c in r.categorias:
            if c not in cat_idx:
                cat_idx[c] = len(cats)
                cats.append(c)
            c_ids.append(cat_idx[c])
        ct = tuple(c_ids)
        if ct not in cs_idx:
            cs_idx[ct] = len(cat_sets)
            cat_sets.append(list(ct))
        fmt_i = None
        if pd.notna(r.formato):
            fm = str(r.formato)
            if fm not in fmt_idx:
                fmt_idx[fm] = len(formatos)
                formatos.append(fm)
            fmt_i = fmt_idx[fm]
        aprox = None if pd.isna(r.cantidad_aproximada) else (1 if bool(r.cantidad_aproximada) else 0)
        filas.append([
            sup_idx[s],
            str(r.producto_id),
            nom_idx[n],
            fecha_idx[f],
            float(r.precio_presentacion_eur),
            None if pd.isna(r.cantidad_contenido) else float(r.cantidad_contenido),
            u_idx[r.unidad_contenido],
            None if pd.isna(r.precio_por_unidad) else float(r.precio_por_unidad),
            u_idx[r.unidad_precio],
            None if pd.isna(r.precio_por_unidad_origen) else float(r.precio_por_unidad_origen),
            None if pd.isna(r.unidad_precio_origen) else u_idx[r.unidad_precio_origen],
            aprox,
            fmt_i,
            m_idx[r.metodo_precio_por_unidad],
            cs_idx[ct],
        ])

    return {
        "sups": sups,
        "dates": sorted(fechas),
        "dateMap": fechas,
        "units": unidades,
        "mets": metodos,
        "cats": cats,
        "catSets": cat_sets,
        "names": nombres,
        "fmts": formatos,
        "rows": filas,
    }


PLANTILLA_HTML = r"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Comparador de supermercados</title>
<style>
  :root {
    --bg: #f4f6f9;
    --panel: #ffffff;
    --line: #dde3ea;
    --text: #1c2430;
    --muted: #5a6675;
    --accent: #0f766e;
    --accent-soft: #e6f4f2;
    --warn-bg: #fff8e6;
    --warn-bd: #e7c268;
    --warn-tx: #7a5400;
    --err-bg: #fef2f2;
    --err-bd: #f3b4b4;
    --err-tx: #991b1b;
    --up: #b91c1c;
    --up-bg: #fee2e2;
    --down: #15803d;
    --down-bg: #dcfce7;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    font-family: "Segoe UI", system-ui, -apple-system, sans-serif;
    background: var(--bg);
    color: var(--text);
    line-height: 1.45;
  }
  .layout { display: grid; grid-template-columns: 340px minmax(0, 1fr); min-height: 100vh; }
  aside {
    background: var(--panel);
    border-right: 1px solid var(--line);
    padding: 18px 16px;
    display: flex;
    flex-direction: column;
    gap: 14px;
  }
  main { padding: 20px 24px 36px; display: flex; flex-direction: column; gap: 16px; min-width: 0; }
  h1 { margin: 0; font-size: 1.45rem; letter-spacing: -0.01em; }
  h2 { margin: 0 0 8px; font-size: 1.05rem; }
  .caption { margin: 3px 0 0; color: var(--muted); font-size: 0.84rem; }
  .grp { display: flex; flex-direction: column; gap: 5px; }
  .grp > label, .grp-title { font-size: 0.8rem; font-weight: 600; color: var(--muted); text-transform: uppercase; letter-spacing: 0.03em; }
  input[type="text"], input[type="date"], select {
    width: 100%;
    padding: 7px 9px;
    border: 1px solid var(--line);
    border-radius: 7px;
    font-size: 0.88rem;
    background: #fff;
    color: var(--text);
  }
  input[type="file"] { font-size: 0.8rem; }
  .row2 { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
  .checks { display: flex; flex-wrap: wrap; gap: 6px 12px; }
  .checks label { display: inline-flex; align-items: center; gap: 5px; font-size: 0.88rem; cursor: pointer; }
  .btn {
    border: 1px solid var(--line);
    background: #fff;
    color: var(--text);
    border-radius: 7px;
    padding: 5px 10px;
    font-size: 0.8rem;
    cursor: pointer;
  }
  .btn:hover { background: var(--bg); }
  .btn-accent { background: var(--accent); color: #fff; border-color: var(--accent); }
  .btn-accent:hover { filter: brightness(0.95); background: var(--accent); }
  .list-box {
    border: 1px solid var(--line);
    border-radius: 7px;
    max-height: 175px;
    overflow-y: auto;
    background: #fff;
  }
  .list-item {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 6px;
    width: 100%;
    text-align: left;
    border: 0;
    border-bottom: 1px solid #eef1f5;
    background: transparent;
    padding: 6px 8px;
    font-size: 0.81rem;
    cursor: pointer;
    color: var(--text);
  }
  .list-item:last-child { border-bottom: 0; }
  .list-item:hover { background: var(--accent-soft); }
  .list-item.sel { background: #e0f2fe; font-weight: 600; }
  .list-note { padding: 6px 8px; font-size: 0.78rem; color: var(--muted); }
  .chips { display: flex; flex-wrap: wrap; gap: 5px; }
  .chip {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 3px 8px;
    border-radius: 999px;
    background: var(--accent-soft);
    color: var(--accent);
    font-size: 0.78rem;
    font-weight: 500;
  }
  .chip button { border: 0; background: transparent; color: inherit; cursor: pointer; font-weight: 700; padding: 0 2px; }
  .kpis { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; }
  .card {
    background: var(--panel);
    border: 1px solid var(--line);
    border-radius: 10px;
    padding: 14px 16px;
    box-shadow: 0 1px 2px rgba(16, 24, 40, 0.04);
  }
  .kpi-label { font-size: 0.76rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.03em; }
  .kpi-val { font-size: 1.35rem; font-weight: 700; margin-top: 2px; font-variant-numeric: tabular-nums; }
  .alert { padding: 10px 12px; border-radius: 8px; font-size: 0.86rem; border: 1px solid; }
  .alert-warn { background: var(--warn-bg); border-color: var(--warn-bd); color: var(--warn-tx); }
  .alert-err { background: var(--err-bg); border-color: var(--err-bd); color: var(--err-tx); }
  .alert-info { background: #eff6ff; border-color: #bfdbfe; color: #1e40af; }
  .hidden { display: none !important; }
  .chart-wrap { position: relative; width: 100%; }
  svg.chart { width: 100%; height: auto; display: block; }
  .tooltip {
    position: fixed;
    pointer-events: none;
    background: rgba(20, 26, 35, 0.95);
    color: #fff;
    padding: 8px 10px;
    border-radius: 7px;
    font-size: 0.78rem;
    max-width: 300px;
    z-index: 50;
    box-shadow: 0 6px 20px rgba(0, 0, 0, 0.25);
  }
  .legend { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }
  .legend-item {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-size: 0.8rem;
    padding: 4px 8px;
    border: 1px solid var(--line);
    border-radius: 999px;
    background: #fafbfc;
  }
  .swatch { width: 10px; height: 10px; border-radius: 50%; flex: 0 0 auto; }
  .table-wrap { overflow-x: auto; }
  table { width: 100%; border-collapse: collapse; font-size: 0.84rem; font-variant-numeric: tabular-nums; }
  th, td { padding: 7px 9px; border-bottom: 1px solid #eef1f5; text-align: left; vertical-align: top; }
  th { background: #f8fafc; font-weight: 600; color: #334155; white-space: nowrap; }
  td.num, th.num { text-align: right; white-space: nowrap; }
  .badge { display: inline-block; padding: 1px 7px; border-radius: 999px; font-size: 0.76rem; font-weight: 600; }
  .badge-up { background: var(--up-bg); color: var(--up); }
  .badge-down { background: var(--down-bg); color: var(--down); }
  .badge-eq { background: #eef1f5; color: var(--muted); }
  details summary { cursor: pointer; font-weight: 600; font-size: 0.94rem; }
  .toolbar { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin-top: 4px; }
  @media (max-width: 900px) {
    .layout { grid-template-columns: 1fr; }
    aside { border-right: 0; border-bottom: 1px solid var(--line); }
    .kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  }
</style>
</head>
<body>
<div class="layout">
  <aside>
    <div class="grp">
      <div class="grp-title">Añadir históricos CSV (opcional)</div>
      <input type="file" id="csvInput" accept=".csv" multiple>
      <div class="caption">Para añadir otra cadena sin tocar PostgreSQL ni el archivo local.</div>
    </div>

    <div class="grp">
      <div class="grp-title">Supermercados</div>
      <div id="supChecks" class="checks"></div>
    </div>

    <div class="grp">
      <div class="grp-title">Periodo</div>
      <div class="row2">
        <input type="date" id="dateFrom">
        <input type="date" id="dateTo">
      </div>
    </div>

    <div class="grp">
      <label for="catSearch">Categorías (opcional)</label>
      <input type="text" id="catSearch" placeholder="Buscar categoría…">
      <div id="catChips" class="chips"></div>
      <div id="catList" class="list-box"></div>
      <div class="caption">Vacío = todas las categorías.</div>
    </div>

    <div class="grp">
      <label for="measureSel">Medida</label>
      <select id="measureSel">
        <option value="KG">Precio por kg (€/kg)</option>
        <option value="L">Precio por litro (€/L)</option>
        <option value="UD">Precio por unidad (€/ud)</option>
        <option value="PRES">Precio de la presentación (€)</option>
      </select>
    </div>

    <div class="grp">
      <label for="changeSel">Cambios en el periodo</label>
      <select id="changeSel">
        <option value="all">Todos</option>
        <option value="any">Con cualquier cambio</option>
        <option value="up">Han subido</option>
        <option value="down">Han bajado</option>
      </select>
      <div id="changeCounts" class="caption"></div>
    </div>

    <div class="grp">
      <div class="grp-title">Selección rápida</div>
      <div class="toolbar">
        <button type="button" class="btn btn-accent" id="btnExample">Ejemplo (312882 y 312948)</button>
        <button type="button" class="btn" id="btnClear">Limpiar selección</button>
      </div>
    </div>

    <div id="prodSelectors" style="display:flex;flex-direction:column;gap:12px;"></div>
  </aside>

  <main>
    <div>
      <h1>Comparar precios entre supermercados</h1>
      <p class="caption">Generado desde <code>reports/historico_precios.csv</code> sin Streamlit. Cada artículo conserva su nombre e ID de origen.</p>
    </div>

    <div id="msgBox" class="alert alert-err hidden"></div>
    <div id="unverifiedBox" class="alert alert-warn hidden"></div>
    <div id="presWarnBox" class="alert alert-warn hidden">
      Comparas precios de la presentación. Con pesos aproximados, un cambio puede deberse al peso estimado de la pieza. Para comparar el coste por cantidad, elige €/kg, €/L o €/ud.
    </div>
    <div id="omitBox" class="alert alert-info hidden"></div>

    <section class="kpis">
      <div class="card"><div class="kpi-label">Observaciones en periodo</div><div class="kpi-val" id="kpiObs">0</div></div>
      <div class="card"><div class="kpi-label">Productos con filtro</div><div class="kpi-val" id="kpiCat">0</div></div>
      <div class="card"><div class="kpi-label">Productos elegidos</div><div class="kpi-val" id="kpiSel">0</div></div>
      <div class="card"><div class="kpi-label">Fechas comunes</div><div class="kpi-val" id="kpiCommon">0</div></div>
    </section>

    <div id="emptyState" class="card alert-info hidden"></div>

    <section id="resultsArea" style="display:flex;flex-direction:column;gap:16px;">
      <div class="card">
        <h2 id="chartTitle">Evolución del precio</h2>
        <div class="chart-wrap"><svg id="chartSvg" class="chart" viewBox="0 0 920 380" role="img" aria-label="Gráfico de evolución de precios"></svg></div>
        <div id="legendBox" class="legend"></div>
        <p class="caption">Los puntos son observaciones reales de cada captura. Las líneas conectan precios conocidos; no reconstruyen los días sin datos.</p>
      </div>

      <div class="card">
        <h2>Comparación por fecha</h2>
        <div class="table-wrap"><table id="pivotTable"></table></div>
        <p class="caption" id="pivotCaption"></p>
      </div>

      <div class="card">
        <h2>Cambio de cada producto en el periodo</h2>
        <div class="table-wrap"><table id="diffTable"></table></div>
        <p class="caption">Cada cambio compara los extremos conocidos de ese producto. Con una sola captura no se calcula variación.</p>
      </div>

      <div class="card">
        <details>
          <summary>Observaciones utilizadas y cantidades</summary>
          <div class="table-wrap" style="margin-top:10px;"><table id="detailTable"></table></div>
        </details>
        <p class="caption" style="margin-top:8px;">Las categorías y los nombres son los de la ficha exportada. Una categoría común o un precio por kg no garantizan igual calidad, composición o condiciones de promoción.</p>
      </div>
    </section>
  </main>
</div>
<div id="tooltip" class="tooltip hidden"></div>

<script>
const EMBEDDED = __DATA_JSON__;
const COLORS = ["#0f766e","#2563eb","#d97706","#dc2626","#7c3aed","#0891b2","#be185d","#65a30d","#ea580c","#475569"];
const MEDIDAS = {
  KG: { col: "ppu", unit: "KG", label: "€/kg" },
  L:  { col: "ppu", unit: "L",  label: "€/L" },
  UD: { col: "ppu", unit: "UD", label: "€/ud" },
  PRES: { col: "pres", unit: null, label: "€/presentación" }
};
const REQ_COLS = ["supermercado","producto_id","nombre","fecha","precio_presentacion_eur","cantidad_contenido","unidad_contenido","precio_por_unidad"];
const REF_COLS = ["precio_por_unidad_origen","unidad_precio_origen","cantidad_aproximada","formato"];

let rows = [];
const state = {
  sups: new Set(),
  dateFrom: "",
  dateTo: "",
  cats: new Set(),
  catSearch: "",
  measure: "KG",
  change: "all",
  selected: [],
  prodSearch: {}
};

function esc(s) {
  return String(s).replace(/[&<>"']/g, ch => ({ "&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;" }[ch]));
}
function fmtDate(d) {
  const [y, m, day] = d.split("-");
  return `${day}/${m}/${y}`;
}
function fmtNum(v, dec = 4) {
  return Number(v).toLocaleString("es-ES", { minimumFractionDigits: dec, maximumFractionDigits: dec });
}
function fmtQty(v) {
  return Number(v).toLocaleString("es-ES", { maximumFractionDigits: 6 });
}
function rowKey(r) { return JSON.stringify([r.sup, r.pid]); }
function obsKey(r) { return JSON.stringify([r.sup, r.pid, r.fecha]); }
function showErr(msg) {
  const box = document.getElementById("msgBox");
  box.textContent = msg;
  box.classList.toggle("hidden", !msg);
}

function hydrateEmbedded(data) {
  return data.rows.map(a => ({
    sup: data.sups[a[0]],
    pid: a[1],
    nombre: data.names[a[2]],
    fecha: data.dateMap[a[3]],
    pres: a[4],
    qty: a[5],
    uCont: data.units[a[6]],
    ppu: a[7],
    uPpu: data.units[a[8]],
    ppuOrig: a[9],
    uOrig: a[10] === null ? null : data.units[a[10]],
    aprox: a[11] === null ? null : a[11] === 1,
    fmt: a[12] === null ? null : data.fmts[a[12]],
    metodo: data.mets[a[13]],
    cats: data.catSets[a[14]].map(i => data.cats[i])
  }));
}

function parseCSV(text) {
  const src = text.replace(/^\uFEFF/, "");
  const out = [];
  let row = [], cur = "", inQ = false;
  for (let i = 0; i < src.length; i++) {
    const ch = src[i];
    if (inQ) {
      if (ch === '"') {
        if (src[i + 1] === '"') { cur += '"'; i++; }
        else inQ = false;
      } else cur += ch;
    } else if (ch === '"') {
      inQ = true;
    } else if (ch === ',') {
      row.push(cur); cur = "";
    } else if (ch === '\r' || ch === '\n') {
      if (ch === '\r' && src[i + 1] === '\n') i++;
      row.push(cur); cur = "";
      if (row.length > 1 || row[0] !== "") out.push(row);
      row = [];
    } else {
      cur += ch;
    }
  }
  if (cur !== "" || row.length) { row.push(cur); out.push(row); }
  return out;
}

function parseStrictBool(raw) {
  const t = String(raw ?? "").trim().toLowerCase();
  if (t === "") return null;
  if (t === "true" || t === "t") return true;
  if (t === "false" || t === "f") return false;
  throw new Error("cantidad_aproximada debe contener true, false o un campo vacío.");
}

function parsePositiveNum(raw, col, required) {
  const t = String(raw ?? "").trim();
  if (t === "") {
    if (required) throw new Error(`Falta un valor obligatorio en ${col}.`);
    return null;
  }
  const n = Number(t);
  if (!Number.isFinite(n) || n <= 0) throw new Error(`Los valores informados de ${col} deben ser positivos y finitos.`);
  return n;
}

function parseCSVRecords(text, filename) {
  const grid = parseCSV(text);
  if (grid.length < 2) throw new Error(`${filename}: el archivo no contiene filas de datos.`);
  const hdr = grid[0].map(h => h.trim());
  const idx = {};
  hdr.forEach((h, i) => { idx[h] = i; });
  const missing = REQ_COLS.filter(c => !(c in idx));
  if (missing.length) throw new Error(`${filename}: faltan columnas: ${missing.join(", ")}.`);
  const hasRef = REF_COLS.some(c => c in idx);
  const res = [];
  for (let r = 1; r < grid.length; r++) {
    const line = grid[r];
    const get = c => (c in idx ? (line[idx[c]] ?? "") : "");
    const sup = get("supermercado").trim().toLowerCase();
    const pid = get("producto_id").trim();
    const nombre = get("nombre").trim();
    const fecha = get("fecha").trim();
    const uCont = get("unidad_contenido").trim().toUpperCase();
    if (!sup || !pid || !nombre || !fecha || !uCont) throw new Error(`${filename} (fila ${r + 1}): faltan campos obligatorios.`);
    const parsedD = new Date(fecha + "T00:00:00Z");
    if (!/^\d{4}-\d{2}-\d{2}$/.test(fecha) || Number.isNaN(parsedD.getTime()) || parsedD.toISOString().slice(0, 10) !== fecha) throw new Error(`${filename} (fila ${r + 1}): fecha inválida (${fecha}).`);
    if (!["KG","L","UD"].includes(uCont)) throw new Error(`${filename} (fila ${r + 1}): unidad_contenido debe ser KG, L o UD.`);
    const pres = parsePositiveNum(get("precio_presentacion_eur"), "precio_presentacion_eur", true);
    const qty = parsePositiveNum(get("cantidad_contenido"), "cantidad_contenido", false);
    const ppuIn = parsePositiveNum(get("precio_por_unidad"), "precio_por_unidad", false);
    const ppuOrig = parsePositiveNum(get("precio_por_unidad_origen"), "precio_por_unidad_origen", false);
    const uOrigRaw = get("unidad_precio_origen").trim().toUpperCase();
    const uOrig = uOrigRaw === "" ? null : uOrigRaw;
    if ((ppuOrig !== null) !== (uOrig !== null)) throw new Error(`${filename} (fila ${r + 1}): precio de origen y unidad deben informarse juntos.`);
    if (uOrig !== null && !["KG","L","UD"].includes(uOrig)) throw new Error(`${filename} (fila ${r + 1}): unidad_precio_origen debe ser KG, L o UD.`);
    const aprox = parseStrictBool(get("cantidad_aproximada"));
    const fmt = get("formato").trim() || null;
    const calc = qty !== null ? pres / qty : null;
    const expected = ppuOrig !== null ? ppuOrig : (aprox === false ? calc : null);
    const refCtrl = hasRef ? expected : calc;
    if (refCtrl !== null && ppuIn !== null && Math.abs(refCtrl - ppuIn) > 1e-6 * Math.abs(refCtrl) + 1e-6) {
      throw new Error(`${filename} (fila ${r + 1}): precio_por_unidad no coincide con su referencia o cálculo exacto.`);
    }
    if (hasRef && ((expected === null) !== (ppuIn === null))) {
      throw new Error(`${filename} (fila ${r + 1}): falta precio_por_unidad o se calculó sin verificar cantidad.`);
    }
    const uPpuExp = uOrig || uCont;
    if ("unidad_precio" in idx) {
      const dec = get("unidad_precio").trim().toUpperCase();
      if (dec !== uPpuExp) throw new Error(`${filename} (fila ${r + 1}): unidad_precio no coincide con su procedencia.`);
    }
    let metodo = "sin_datos";
    if (aprox === null) metodo = "sin_verificar";
    if (aprox === false && calc !== null) metodo = "calculado";
    if (ppuOrig !== null) metodo = "fuente";
    if ("metodo_precio_por_unidad" in idx) {
      const dm = get("metodo_precio_por_unidad").trim();
      if (dm !== metodo) throw new Error(`${filename} (fila ${r + 1}): metodo_precio_por_unidad no coincide con sus datos.`);
    }
    let cats = [];
    const catRaw = "categorias" in idx ? get("categorias").trim() : "";
    if (catRaw) {
      let parsed;
      try { parsed = JSON.parse(catRaw); } catch { throw new Error(`${filename} (fila ${r + 1}): categorias no es JSON válido.`); }
      if (!Array.isArray(parsed) || parsed.some(x => typeof x !== "string" || !x.trim())) {
        throw new Error(`${filename} (fila ${r + 1}): categorias debe ser una lista JSON de textos.`);
      }
      cats = [...new Set(parsed.map(x => x.trim()))].sort();
    }
    res.push({ sup, pid, nombre, fecha, pres, qty, uCont, ppu: expected, uPpu: uPpuExp, ppuOrig, uOrig, aprox, fmt, metodo, cats });
  }
  return res;
}

function mergeRows(base, extra) {
  const map = new Map();
  const sig = r => JSON.stringify([r.nombre, r.pres, r.qty, r.uCont, r.ppu, r.uPpu, r.ppuOrig, r.uOrig, r.aprox, r.fmt, r.metodo, r.cats]);
  for (const r of [...base, ...extra]) {
    const k = obsKey(r);
    if (map.has(k)) {
      if (sig(map.get(k)) !== sig(r)) {
        throw new Error(`Conflicto: existen registros distintos para (${r.sup}, ${r.pid}, ${r.fecha}).`);
      }
    } else map.set(k, r);
  }
  return [...map.values()].sort((a, b) => a.sup.localeCompare(b.sup) || a.pid.localeCompare(b.pid) || a.fecha.localeCompare(b.fecha));
}

function etiquetaProducto(r) {
  const det = [];
  if (r.fmt) det.push(r.fmt);
  if (r.qty !== null) {
    det.push(`${fmtQty(r.qty)} ${r.uCont}${r.aprox ? " aprox." : ""}`);
  } else det.push("cantidad desconocida");
  return `${r.nombre} — ${det.join(" · ")} (${r.pid})`;
}

function applyMeasure(list, measureKey) {
  const m = MEDIDAS[measureKey];
  const out = [];
  for (const r of list) {
    const v = m.col === "pres" ? r.pres : r.ppu;
    if (v === null) continue;
    if (m.unit !== null && r.uPpu !== m.unit) continue;
    out.push({ ...r, valor: v });
  }
  return out;
}

function getAllDates() {
  return [...new Set(rows.map(r => r.fecha))].sort();
}
function getAllSups() {
  return [...new Set(rows.map(r => r.sup))].sort();
}

function initControls() {
  const sups = getAllSups();
  state.sups = new Set(sups);
  const dates = getAllDates();
  state.dateFrom = dates[0];
  state.dateTo = dates[dates.length - 1];
  const df = document.getElementById("dateFrom");
  const dt = document.getElementById("dateTo");
  df.min = dt.min = dates[0];
  df.max = dt.max = dates[dates.length - 1];
  df.value = state.dateFrom;
  dt.value = state.dateTo;

  const hasExample = rows.some(r => r.sup === "dia" && r.pid === "312882") && rows.some(r => r.sup === "dia" && r.pid === "312948");
  document.getElementById("btnExample").classList.toggle("hidden", !hasExample);
  if (hasExample) {
    const r1 = rows.find(r => r.sup === "dia" && r.pid === "312882");
    const r2 = rows.find(r => r.sup === "dia" && r.pid === "312948");
    state.selected = [rowKey(r1), rowKey(r2)];
  }
  renderSupChecks();
}

function renderSupChecks() {
  const box = document.getElementById("supChecks");
  const sups = getAllSups();
  box.innerHTML = sups.map(s => `
    <label><input type="checkbox" data-sup="${esc(s)}" ${state.sups.has(s) ? "checked" : ""}> ${esc(s)}</label>
  `).join("");
  box.querySelectorAll("input").forEach(inp => {
    inp.addEventListener("change", () => {
      if (inp.checked) state.sups.add(inp.dataset.sup);
      else state.sups.delete(inp.dataset.sup);
      render();
    });
  });
}

function computeSummaryCounts(ambito, measureKey, validCatalogKeys) {
  const valid = applyMeasure(ambito, measureKey);
  const byProd = new Map();
  for (const r of valid) {
    const k = rowKey(r);
    if (!validCatalogKeys.has(k)) continue;
    if (!byProd.has(k)) byProd.set(k, []);
    byProd.get(k).push(r);
  }
  let anySet = new Set(), upSet = new Set(), downSet = new Set();
  for (const [k, arr] of byProd.entries()) {
    arr.sort((a, b) => a.fecha.localeCompare(b.fecha));
    const vals = new Set(arr.map(x => x.valor));
    if (vals.size > 1) anySet.add(k);
    if (arr.length >= 2) {
      const diff = arr[arr.length - 1].valor - arr[0].valor;
      if (diff > 0) upSet.add(k);
      else if (diff < 0) downSet.add(k);
    }
  }
  return { anySet, upSet, downSet };
}

function render() {
  const unv = rows.filter(r => r.metodo === "sin_verificar").length;
  const unvBox = document.getElementById("unverifiedBox");
  unvBox.textContent = `${unv} observaciones sin verificar: disponibles por precio de presentación.`;
  unvBox.classList.toggle("hidden", unv === 0);

  document.getElementById("presWarnBox").classList.toggle("hidden", state.measure !== "PRES");

  const activeSups = getAllSups().filter(s => state.sups.has(s));
  const ambito = rows.filter(r => state.sups.has(r.sup) && r.fecha >= state.dateFrom && r.fecha <= state.dateTo);

  // Última ficha por (supermercado, producto_id) en el ámbito
  const catMap = new Map();
  for (const r of ambito) {
    const k = rowKey(r);
    if (!catMap.has(k) || r.fecha >= catMap.get(k).fecha) catMap.set(k, r);
  }
  let catalogBase = [...catMap.values()];

  // Categorías disponibles
  const allCatKeys = new Set();
  for (const r of catalogBase) for (const c of r.cats) allCatKeys.add(JSON.stringify([r.sup, c]));
  const sortedCatKeys = [...allCatKeys].sort((a, b) => a.localeCompare(b, "es"));
  renderCategoryFilter(sortedCatKeys);

  if (state.cats.size) {
    catalogBase = catalogBase.filter(r => r.cats.some(c => state.cats.has(JSON.stringify([r.sup, c]))));
  }

  const baseKeys = new Set(catalogBase.map(rowKey));
  const { anySet, upSet, downSet } = computeSummaryCounts(ambito, state.measure, baseKeys);
  document.getElementById("changeCounts").textContent =
    `Cambios en ${MEDIDAS[state.measure].label}: ${upSet.size} subidas · ${downSet.size} bajadas · ${anySet.size} con cambio`;

  let catalog = catalogBase;
  if (state.change === "any") catalog = catalogBase.filter(r => anySet.has(rowKey(r)));
  else if (state.change === "up") catalog = catalogBase.filter(r => upSet.has(rowKey(r)));
  else if (state.change === "down") catalog = catalogBase.filter(r => downSet.has(rowKey(r)));

  const catalogByKey = new Map(catalog.map(r => [rowKey(r), r]));
  renderProductSelectors(activeSups, catalog);

  document.getElementById("kpiObs").textContent = ambito.length.toLocaleString("es-ES");
  document.getElementById("kpiCat").textContent = catalog.length.toLocaleString("es-ES");

  const validSelectedKeys = state.selected.filter(k => catalogByKey.has(k));
  document.getElementById("kpiSel").textContent = validSelectedKeys.length.toLocaleString("es-ES");

  const emptyEl = document.getElementById("emptyState");
  const resArea = document.getElementById("resultsArea");
  const omitBox = document.getElementById("omitBox");

  if (!activeSups.length) {
    emptyEl.textContent = "Selecciona al menos un supermercado en la barra lateral.";
    emptyEl.classList.remove("hidden"); resArea.classList.add("hidden"); omitBox.classList.add("hidden");
    document.getElementById("kpiCommon").textContent = "0";
    return;
  }
  if (state.dateFrom > state.dateTo) {
    emptyEl.textContent = "La fecha inicial no puede ser posterior a la final.";
    emptyEl.classList.remove("hidden"); resArea.classList.add("hidden"); omitBox.classList.add("hidden");
    document.getElementById("kpiCommon").textContent = "0";
    return;
  }
  if (!validSelectedKeys.length) {
    emptyEl.textContent = "Elige uno o más productos en la barra lateral (puedes buscar por nombre o ID).";
    emptyEl.classList.remove("hidden"); resArea.classList.add("hidden"); omitBox.classList.add("hidden");
    document.getElementById("kpiCommon").textContent = "0";
    return;
  }

  const selSet = new Set(validSelectedKeys);
  const seleccion = ambito.filter(r => selSet.has(rowKey(r)));
  const obs = applyMeasure(seleccion, state.measure);
  const unitLabel = MEDIDAS[state.measure].label;
  const omitidas = seleccion.length - obs.length;
  omitBox.textContent = `Se omiten ${omitidas} observaciones sin precio verificado compatible con ${unitLabel} o con otra unidad de referencia.`;
  omitBox.classList.toggle("hidden", omitidas === 0);

  if (!obs.length) {
    emptyEl.textContent = `No hay precios comparables para ${unitLabel} con los productos y fechas elegidos.`;
    emptyEl.classList.remove("hidden"); resArea.classList.add("hidden");
    document.getElementById("kpiCommon").textContent = "0";
    return;
  }

  emptyEl.classList.add("hidden");
  resArea.classList.remove("hidden");

  const seriesMeta = validSelectedKeys.map((k, i) => {
    const prod = catalogByKey.get(k);
    return { key: k, color: COLORS[i % COLORS.length], label: `${prod.sup} — ${etiquetaProducto(prod)}` };
  });

  document.getElementById("chartTitle").textContent = `Evolución del precio (${unitLabel})`;
  renderChart(obs, seriesMeta, unitLabel);
  const common = renderPivot(obs, seriesMeta, unitLabel);
  document.getElementById("kpiCommon").textContent = common.toLocaleString("es-ES");
  renderDiff(obs, seriesMeta, unitLabel);
  renderDetail(seleccion);
}

function renderCategoryFilter(allCatKeys) {
  const chips = document.getElementById("catChips");
  const active = [...state.cats].filter(k => allCatKeys.includes(k));
  chips.innerHTML = active.map(k => {
    const [s, c] = JSON.parse(k);
    return `<span class="chip">${esc(s)} — ${esc(c)} <button type="button" data-rmcat="${esc(k)}">×</button></span>`;
  }).join("");
  chips.querySelectorAll("button").forEach(b => {
    b.addEventListener("click", () => { state.cats.delete(b.dataset.rmcat); render(); });
  });

  const q = state.catSearch.trim().toLowerCase();
  const filtered = allCatKeys.filter(k => {
    if (!q) return true;
    const [s, c] = JSON.parse(k);
    return `${s} — ${c}`.toLowerCase().includes(q);
  });
  const list = document.getElementById("catList");
  const shown = filtered.slice(0, 80);
  list.innerHTML = shown.map(k => {
    const [s, c] = JSON.parse(k);
    const isSel = state.cats.has(k);
    return `<button type="button" class="list-item ${isSel ? "sel" : ""}" data-cat="${esc(k)}"><span>${esc(s)} — ${esc(c)}</span><span>${isSel ? "✓" : "+"}</span></button>`;
  }).join("") + (filtered.length > 80 ? `<div class="list-note">Mostrando 80 de ${filtered.length}. Escribe para filtrar.</div>` : "");
  list.querySelectorAll("button[data-cat]").forEach(b => {
    b.addEventListener("click", () => {
      const k = b.dataset.cat;
      if (state.cats.has(k)) state.cats.delete(k); else state.cats.add(k);
      render();
    });
  });
}

function renderProductSelectors(activeSups, catalog) {
  const wrap = document.getElementById("prodSelectors");
  const prevFocus = document.activeElement && document.activeElement.dataset ? document.activeElement.dataset.ps : null;
  const prevPos = prevFocus ? document.activeElement.selectionStart : null;
  wrap.innerHTML = "";
  const selSet = new Set(state.selected);
  for (const sup of activeSups) {
    const items = catalog.filter(r => r.sup === sup).sort((a, b) => a.nombre.localeCompare(b.nombre, "es") || a.pid.localeCompare(b.pid));
    const q = (state.prodSearch[sup] || "").trim().toLowerCase();
    const matches = items.filter(r => !q || r.nombre.toLowerCase().includes(q) || r.pid.toLowerCase().includes(q));
    const shown = matches.slice(0, 100);
    const chosenHere = items.filter(r => selSet.has(rowKey(r)));

    const sec = document.createElement("div");
    sec.className = "grp";
    sec.innerHTML = `
      <label>Productos de ${esc(sup)} (${matches.length})</label>
      <input type="text" data-ps="${esc(sup)}" value="${esc(state.prodSearch[sup] || "")}" placeholder="Busca por nombre o ID…">
      <div class="chips">${chosenHere.map(r => `<span class="chip">${esc(r.pid)} · ${esc(r.nombre.slice(0, 26))}${r.nombre.length > 26 ? "…" : ""} <button type="button" data-rm="${esc(rowKey(r))}">×</button></span>`).join("")}</div>
      <div class="list-box">
        ${shown.map(r => {
          const k = rowKey(r);
          const isSel = selSet.has(k);
          return `<button type="button" class="list-item ${isSel ? "sel" : ""}" data-pk="${esc(k)}"><span>${esc(etiquetaProducto(r))}</span><span>${isSel ? "✓" : "+"}</span></button>`;
        }).join("") || '<div class="list-note">Sin productos con estos filtros.</div>'}
        ${matches.length > 100 ? `<div class="list-note">Mostrando 100 de ${matches.length}. Afina la búsqueda por nombre o ID.</div>` : ""}
      </div>
    `;
    const inp = sec.querySelector("input");
    inp.addEventListener("input", e => {
      state.prodSearch[sup] = e.target.value;
      render();
    });
    sec.querySelectorAll("button[data-rm]").forEach(b => {
      b.addEventListener("click", () => {
        state.selected = state.selected.filter(k => k !== b.dataset.rm);
        render();
      });
    });
    sec.querySelectorAll("button[data-pk]").forEach(b => {
      b.addEventListener("click", () => {
        const k = b.dataset.pk;
        if (state.selected.includes(k)) state.selected = state.selected.filter(x => x !== k);
        else state.selected.push(k);
        render();
      });
    });
    wrap.appendChild(sec);
  }
  if (prevFocus) {
    const again = [...wrap.querySelectorAll("input[data-ps]")].find(el => el.dataset.ps === prevFocus);
    if (again) { again.focus(); if (prevPos !== null) again.setSelectionRange(prevPos, prevPos); }
  }
}

function renderChart(obs, seriesMeta, unitLabel) {
  const svg = document.getElementById("chartSvg");
  const tip = document.getElementById("tooltip");
  const W = 920, H = 380, ml = 68, mr = 24, mt = 20, mb = 64;
  const pw = W - ml - mr, ph = H - mt - mb;
  const dates = [...new Set(obs.map(r => r.fecha))].sort();
  const tVals = dates.map(d => Date.parse(d + "T00:00:00Z"));
  const minT = Math.min(...tVals), maxT = Math.max(...tVals);
  const maxY = Math.max(...obs.map(r => r.valor)) * 1.15;
  const xPos = d => minT === maxT ? ml + pw / 2 : ml + ((Date.parse(d + "T00:00:00Z") - minT) / (maxT - minT)) * pw;
  const yPos = v => mt + ph - (v / maxY) * ph;

  let markup = "";
  const yTicks = 5;
  for (let i = 0; i <= yTicks; i++) {
    const val = (maxY / yTicks) * i;
    const y = yPos(val);
    markup += `<line x1="${ml}" y1="${y}" x2="${W - mr}" y2="${y}" stroke="#e5e9f0" stroke-width="1"/>`;
    markup += `<text x="${ml - 8}" y="${y + 4}" text-anchor="end" font-size="11" fill="#5a6675">${esc(fmtNum(val, maxY < 10 ? 2 : 1))}</text>`;
  }
  markup += `<line x1="${ml}" y1="${mt}" x2="${ml}" y2="${mt + ph}" stroke="#94a3b8" stroke-width="1"/>`;
  markup += `<line x1="${ml}" y1="${mt + ph}" x2="${W - mr}" y2="${mt + ph}" stroke="#94a3b8" stroke-width="1"/>`;

  const xTickDates = dates.length <= 12 ? dates : dates.filter((_, idx) => idx === 0 || idx === dates.length - 1 || idx % Math.ceil(dates.length / 7) === 0);
  for (const d of xTickDates) {
    const x = xPos(d);
    markup += `<line x1="${x}" y1="${mt + ph}" x2="${x}" y2="${mt + ph + 5}" stroke="#94a3b8"/>`;
    markup += `<text x="${x}" y="${mt + ph + 20}" text-anchor="middle" font-size="11" fill="#5a6675">${esc(fmtDate(d))}</text>`;
  }
  markup += `<text x="${ml + pw / 2}" y="${H - 12}" text-anchor="middle" font-size="12" fill="#334155">Fecha de la captura</text>`;
  markup += `<text transform="translate(18 ${mt + ph / 2}) rotate(-90)" text-anchor="middle" font-size="12" fill="#334155">Precio (${esc(unitLabel)})</text>`;

  const pts = [];
  for (const sm of seriesMeta) {
    const sObs = obs.filter(r => rowKey(r) === sm.key).sort((a, b) => a.fecha.localeCompare(b.fecha));
    if (!sObs.length) continue;
    if (sObs.length >= 2) {
      const pathD = sObs.map((r, idx) => `${idx ? "L" : "M"} ${xPos(r.fecha).toFixed(2)} ${yPos(r.valor).toFixed(2)}`).join(" ");
      markup += `<path d="${pathD}" fill="none" stroke="${sm.color}" stroke-width="2.5"/>`;
    }
    for (const r of sObs) {
      const cx = xPos(r.fecha), cy = yPos(r.valor);
      const id = pts.length;
      pts.push({ r, sm });
      markup += `<circle class="pt" data-pt="${id}" cx="${cx}" cy="${cy}" r="5" fill="${sm.color}" stroke="#fff" stroke-width="1.5" style="cursor:pointer;"/>`;
    }
  }
  svg.innerHTML = markup;
  svg.querySelectorAll(".pt").forEach(el => {
    el.addEventListener("mouseenter", e => {
      const { r, sm } = pts[Number(el.dataset.pt)];
      tip.innerHTML = `<strong>${esc(sm.label)}</strong><br>Fecha: ${esc(fmtDate(r.fecha))}<br>Valor: ${esc(fmtNum(r.valor, 4))} ${esc(unitLabel)}<br>Presentación: ${esc(fmtNum(r.pres, 2))} € (${r.qty !== null ? esc(fmtQty(r.qty) + " " + r.uCont) : "sin cantidad"}${r.aprox ? " aprox." : ""})<br>Método: ${esc(r.metodo)}`;
      tip.classList.remove("hidden");
    });
    el.addEventListener("mousemove", e => {
      tip.style.left = Math.min(window.innerWidth - 315, e.clientX + 14) + "px";
      tip.style.top = Math.max(8, e.clientY - 12) + "px";
    });
    el.addEventListener("mouseleave", () => tip.classList.add("hidden"));
  });

  const leg = document.getElementById("legendBox");
  leg.innerHTML = seriesMeta.map(sm => `
    <span class="legend-item"><span class="swatch" style="background:${sm.color};"></span>${esc(sm.label)} <button type="button" class="btn" style="padding:0 5px;border:0;font-weight:700;" data-rml="${esc(sm.key)}">×</button></span>
  `).join("");
  leg.querySelectorAll("button").forEach(b => {
    b.addEventListener("click", () => {
      state.selected = state.selected.filter(k => k !== b.dataset.rml);
      render();
    });
  });
}

function renderPivot(obs, seriesMeta, unitLabel) {
  const dates = [...new Set(obs.map(r => r.fecha))].sort();
  const lookup = new Map(obs.map(r => [JSON.stringify([r.fecha, rowKey(r)]), r.valor]));
  let common = 0;
  let html = `<thead><tr><th>Fecha</th>${seriesMeta.map(s => `<th class="num">${esc(s.label)}</th>`).join("")}</tr></thead><tbody>`;
  for (const d of dates) {
    const vals = seriesMeta.map(s => { const lk = JSON.stringify([d, s.key]); return lookup.has(lk) ? lookup.get(lk) : null; });
    if (vals.every(v => v !== null)) common++;
    html += `<tr><td>${esc(fmtDate(d))}</td>${vals.map(v => `<td class="num">${v === null ? "—" : esc(fmtNum(v, 4))}</td>`).join("")}</tr>`;
  }
  html += "</tbody>";
  document.getElementById("pivotTable").innerHTML = html;
  document.getElementById("pivotCaption").textContent =
    `Valores en ${unitLabel}. Fechas con precio para todos los artículos: ${common}. Los huecos («—») indican ausencia de un dato comparable en esa fecha.`;
  return common;
}

function renderDiff(obs, seriesMeta, unitLabel) {
  let html = `<thead><tr><th>Producto</th><th class="num">Capturas</th><th>Primera fecha</th><th>Última fecha</th><th class="num">Primer precio</th><th class="num">Último precio</th><th class="num">Cambio</th><th class="num">Variación (%)</th></tr></thead><tbody>`;
  for (const sm of seriesMeta) {
    const arr = obs.filter(r => rowKey(r) === sm.key).sort((a, b) => a.fecha.localeCompare(b.fecha));
    if (!arr.length) {
      html += `<tr><td>${esc(sm.label)}</td><td class="num">0</td><td colspan="6">—</td></tr>`;
      continue;
    }
    const ini = arr[0], fin = arr[arr.length - 1];
    if (arr.length < 2) {
      html += `<tr><td>${esc(sm.label)}</td><td class="num">${arr.length}</td><td>${esc(fmtDate(ini.fecha))}</td><td>${esc(fmtDate(fin.fecha))}</td><td class="num">${esc(fmtNum(ini.valor, 4))}</td><td class="num">${esc(fmtNum(fin.valor, 4))}</td><td class="num">—</td><td class="num">—</td></tr>`;
    } else {
      const diff = fin.valor - ini.valor;
      const pct = (diff / ini.valor) * 100;
      const cls = diff > 0 ? "badge-up" : (diff < 0 ? "badge-down" : "badge-eq");
      const sign = diff > 0 ? "+" : "";
      html += `<tr><td>${esc(sm.label)}</td><td class="num">${arr.length}</td><td>${esc(fmtDate(ini.fecha))}</td><td>${esc(fmtDate(fin.fecha))}</td><td class="num">${esc(fmtNum(ini.valor, 4))}</td><td class="num">${esc(fmtNum(fin.valor, 4))}</td><td class="num"><span class="badge ${cls}">${sign}${esc(fmtNum(diff, 4))} ${esc(unitLabel)}</span></td><td class="num"><span class="badge ${cls}">${sign}${esc(fmtNum(pct, 2))} %</span></td></tr>`;
    }
  }
  html += "</tbody>";
  document.getElementById("diffTable").innerHTML = html;
}

function renderDetail(seleccion) {
  const sorted = [...seleccion].sort((a, b) => a.sup.localeCompare(b.sup) || a.pid.localeCompare(b.pid) || a.fecha.localeCompare(b.fecha));
  let html = `<thead><tr><th>Supermercado</th><th>ID</th><th>Nombre</th><th>Fecha</th><th class="num">Presentación (€)</th><th class="num">Cantidad</th><th>Unidad</th><th class="num">€/ud norm.</th><th>Ud precio</th><th class="num">€/ud origen</th><th>Aprox.</th><th>Método</th><th>Categorías</th></tr></thead><tbody>`;
  for (const r of sorted) {
    html += `<tr><td>${esc(r.sup)}</td><td>${esc(r.pid)}</td><td>${esc(r.nombre)}</td><td>${esc(fmtDate(r.fecha))}</td><td class="num">${esc(fmtNum(r.pres, 2))}</td><td class="num">${r.qty === null ? "—" : esc(fmtQty(r.qty))}</td><td>${esc(r.uCont)}</td><td class="num">${r.ppu === null ? "—" : esc(fmtNum(r.ppu, 4))}</td><td>${esc(r.uPpu)}</td><td class="num">${r.ppuOrig === null ? "—" : esc(fmtNum(r.ppuOrig, 2))}</td><td>${r.aprox === null ? "—" : (r.aprox ? "Sí" : "No")}</td><td>${esc(r.metodo)}</td><td>${esc(r.cats.join(", "))}</td></tr>`;
  }
  html += "</tbody>";
  document.getElementById("detailTable").innerHTML = html;
}

// Eventos
document.getElementById("dateFrom").addEventListener("change", e => { state.dateFrom = e.target.value; render(); });
document.getElementById("dateTo").addEventListener("change", e => { state.dateTo = e.target.value; render(); });
document.getElementById("catSearch").addEventListener("input", e => { state.catSearch = e.target.value; render(); });
document.getElementById("measureSel").addEventListener("change", e => { state.measure = e.target.value; render(); });
document.getElementById("changeSel").addEventListener("change", e => { state.change = e.target.value; render(); });
document.getElementById("btnClear").addEventListener("click", () => { state.selected = []; render(); });
document.getElementById("btnExample").addEventListener("click", () => {
  const r1 = rows.find(r => r.sup === "dia" && r.pid === "312882");
  const r2 = rows.find(r => r.sup === "dia" && r.pid === "312948");
  state.selected = [];
  if (r1) state.selected.push(rowKey(r1));
  if (r2) state.selected.push(rowKey(r2));
  state.measure = "KG";
  state.change = "all";
  document.getElementById("measureSel").value = "KG";
  document.getElementById("changeSel").value = "all";
  render();
});
document.getElementById("csvInput").addEventListener("change", async e => {
  showErr("");
  const files = [...e.target.files];
  if (!files.length) return;
  try {
    let extra = [];
    for (const f of files) {
      const text = await f.text();
      extra = extra.concat(parseCSVRecords(text, f.name));
    }
    rows = mergeRows(rows, extra);
    const dates = getAllDates();
    const df = document.getElementById("dateFrom"), dt = document.getElementById("dateTo");
    df.min = dt.min = dates[0];
    df.max = dt.max = dates[dates.length - 1];
    state.dateFrom = dates[0]; state.dateTo = dates[dates.length - 1];
    df.value = state.dateFrom; dt.value = state.dateTo;
    for (const s of getAllSups()) state.sups.add(s);
    renderSupChecks();
    render();
  } catch (err) {
    showErr(`No se pueden utilizar los históricos: ${err.message}`);
  } finally {
    e.target.value = "";
  }
});

// Inicio
rows = hydrateEmbedded(EMBEDDED);
initControls();
render();
</script>
</body>
</html>
"""


def main():
    if not HISTORICO.is_file():
        raise FileNotFoundError(
            f"No se encuentra {HISTORICO}. Comprueba que historico_precios.csv está en reports/."
        )
    datos = leer_historico(HISTORICO)
    if datos.empty:
        raise ValueError("historico_precios.csv no contiene observaciones.")

    paquete = empaquetar_datos(datos)
    json_seguro = (
        json.dumps(paquete, ensure_ascii=False, separators=(",", ":"))
        .replace("</", "<\\/")
        .replace("<script", "\\u003cscript")
    )
    html_final = PLANTILLA_HTML.replace("__DATA_JSON__", json_seguro)
    SALIDA_HTML.parent.mkdir(parents=True, exist_ok=True)
    SALIDA_HTML.write_text(html_final, encoding="utf-8")

    print(
        f"OK: {len(datos)} observaciones cargadas -> {SALIDA_HTML} "
        f"({SALIDA_HTML.stat().st_size / 1024:.1f} KB)"
    )
    if "--no-open" not in sys.argv:
        webbrowser.open(SALIDA_HTML.resolve().as_uri())


if __name__ == "__main__":
    main()