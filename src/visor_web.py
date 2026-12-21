# -*- coding: utf-8 -*-
"""Visor web de los radios censales 2022 de Corrientes: una pagina HTML con mapa interactivo (Leaflet), selector de
indicador, filtro por departamento y ciudad, y ficha del radio al tocarlo.

Uso: python src/visor_web.py
Salida: docs/visor/index.html y radios.json ( se puede publicar con GitHub Pages desde /docs)
"""
import sys as _s, os as _o; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__)))
from provincia import PROV, EPSG, CRS, NOMBRE_PROV
import json, os, glob
import numpy as np
import pandas as pd
import geopandas as gpd

S = f"salidas/provincias/{PROV}"
R = pd.read_csv("salidas/nacional/radios2022.csv")
R = R[R.prov == PROV].merge(pd.read_csv(f"{S}/social_radios2022.csv").drop(columns=["pob", "hogares", "p65m", "h_nbi"]),
                          on="radio", how="left").copy()
V = pd.read_parquet(f"{S}/viviendas_municipio_2022.parquet")
may = lambda c: (V.groupby(["redcoden", c]).totpobv.sum().reset_index().sort_values("totpobv")
                 .groupby("redcoden").tail(1).set_index("redcoden")[c])
AU = pd.read_csv(f"data/provincias/{PROV}/areas_urbanas.csv")
DEP = pd.read_csv(f"data/provincias/{PROV}/departamentos.csv").set_index("dpto").departamento
pc = lambda a, b: (100 * R[a] / R[b].replace(0, np.nan)).round(1)
I = pd.DataFrame({
    "radio": R.radio, "dep": R.dpto.map(DEP),
    "mun": R.radio.map(may("codgl")).map(AU.drop_duplicates("codgl").set_index("codgl").municipio),
    "loc": R.radio.map(may("codloc")).map(AU.set_index("codloc").localidad).fillna("rural u otra localidad"),
    "pob": R.pob, "hog": R.hogares,
    "nbi": pc("h_nbi", "hogares"), "hac": pc("h_hac", "hogares"), "cloaca": pc("h_des_cloaca", "hogares"),
    "agua": pc("h_proc_red", "hogares"), "compu": pc("h_compu", "hogares"), "internet": pc("h_sin_internet", "hogares"),
    "sec": pc("sec20_29", "p20_29"),
    "desoc": (100 * R.desoc14m / (R.ocup14m + R.desoc14m).replace(0, np.nan)).round(1),
    "inac": pc("inac18_64", "p18_64"), "sinos": pc("sin_cobertura", "pob"), "informal": pc("asal_informal", "asalariados"),
    "jub": pc("p65m_jub", "p65m"), "madres": pc("m15_19_madre", "m15_19"),
    "men14": pc("p0_14", "pob"), "may65": pc("p65m", "pob"),
})
# social (censo 2022, social_radios2022.csv)
ram = R["ocupados"] - R["rama_Sin dato"]
I["inf_ocup"] = pc("ocup_informal", "ocupados")
I["mat"] = pc("h_mat_III_IV", "hogares"); I["tierra"] = pc("h_piso_tierra", "hogares")
I["papeles"] = pc("h_sin_papeles", "h_tenencia_resp") if "h_tenencia_resp" in R else np.nan
I["clima"] = pc("h_clima_bajo", "hogares"); I["ipmh"] = pc("h_ipmh_conv", "hogares")
for k_, c_ in [("r_agro", "rama_Agro"), ("r_com", "rama_Comercio"), ("r_cons", "rama_Construccion"),
               ("r_dom", "rama_Servicio domestico"), ("r_adm", "rama_Administracion publica"), ("r_ens", "rama_Ensenanza")]:
    I[k_] = (100 * R[c_] / ram.replace(0, np.nan)).round(1)
I["dens"] = np.nan
# escuelas y salud: distancias desde las construcciones de cada radio (salidas/<dpto>/accesibilidad_escolar.gpkg)
from scipy.spatial import cKDTree
SALUD = pd.read_csv(f"data/provincias/{PROV}/salud/refes_publicos_ubicados.csv").dropna(subset=["lon", "lat"])
SALUD = gpd.GeoDataFrame(geometry=gpd.points_from_xy(SALUD.lon, SALUD.lat), crs=4326).to_crs(EPSG)
arbol = cKDTree(np.c_[SALUD.geometry.x, SALUD.geometry.y])
esc, tip = [], []
for gp in glob.glob("salidas/*/accesibilidad_escolar.gpkg"):
    if "/goya/" in gp and False:
        continue
    Rr = gpd.read_file(gp, layer="accesibilidad_escolar")
    Cc = gpd.read_file(gp, layer="casas").to_crs(EPSG)
    d_, _ = arbol.query(np.c_[Cc.geometry.x, Cc.geometry.y])
    w_ = Cc.m2.clip(lower=20)
    ks = ((d_ * w_).groupby(Cc.radio.to_numpy()).sum() / w_.groupby(Cc.radio.to_numpy()).sum() / 1000)
    esc.append(pd.DataFrame({"radio": Rr.radio, "km_prim": Rr.km_prim.round(2), "km_sec": Rr.km_sec.round(2),
                             "noasis": (100 * Rr.noasis13_17 / Rr.p13_17.replace(0, np.nan)).round(1),
                             "km_salud": Rr.radio.map(ks).round(2)}))
    ga = gp.replace("accesibilidad_escolar.gpkg", "analisis_social.gpkg")
    if os.path.exists(ga):
        t_ = gpd.read_file(ga, layer="radios2022")
        if "tipologia" in t_:
            tip.append(t_[["radio", "tipologia"]])
ESC = pd.concat(esc).drop_duplicates("radio")
I = I.merge(ESC, on="radio", how="left")
if tip:
    I = I.merge(pd.concat(tip).drop_duplicates("radio"), on="radio", how="left")
car = pd.read_csv(f"{S}/Carencias_y_oferta_radios_2022.csv")[["radio", "categoria"]]
I = I.merge(car, on="radio", how="left")
rh = pd.read_csv(f"{S}/Riesgo_hidrico_radios_2022.csv")[["radio", "alt_media", "pct_expuesta"]]
I = I.merge(rh.rename(columns={"alt_media": "altura", "pct_expuesta": "expuesta"}).round(1), on="radio", how="left")
G = gpd.read_file(f"data/provincias/{PROV}/cartografia/radios2022_prov.shp").to_crs(EPSG)
G["radio"] = pd.to_numeric(G.LINK, errors="coerce")
G = G[["radio", "geometry"]].merge(I, on="radio")
G["dens"] = (G.pob / (G.area / 1e6)).round(1)
G["geometry"] = G.geometry.simplify(12)
G = G.to_crs(4326)
gj = json.loads(G.to_json(drop_id=True))


def red(c):
    return [red(x) for x in c] if isinstance(c[0], list) else [round(c[0], 5), round(c[1], 5)]


for f in gj["features"]:
    f["geometry"]["coordinates"] = red(f["geometry"]["coordinates"])
    f["properties"] = {k: (None if isinstance(v, float) and np.isnan(v) else v) for k, v in f["properties"].items()}


# ---------------------------------------------------------------- capas de contexto (para que se vea sin mapa base)
import glob
from shapely.geometry import LineString, Polygon, mapping
from shapely.ops import unary_union


def _lin(el):
    g = el.get("geometry")
    return LineString([(c["lon"], c["lat"]) for c in g]) if g and len(g) >= 2 else None


def _carga(f):
    return json.load(open(f))["elements"] if os.path.exists(f) else []


def _gj(geoms, props, tol, dec=4):
    feats = []
    for g, p in zip(geoms, props):
        g = g.simplify(tol, preserve_topology=False)
        if g.is_empty:
            continue
        m = mapping(g)
        def red2(c):
            return [red2(x) for x in c] if isinstance(c[0], (list, tuple)) else [round(c[0], dec), round(c[1], dec)]
        m = {"type": m["type"], "coordinates": red2(m["coordinates"])}
        feats.append({"type": "Feature", "geometry": m, "properties": p})
    return feats


CTX = {}
rios, lagos = [], []
for e in _carga("data/provincia_corrientes/osm/osm_agua_dpto.json"):
    t = e.get("tags", {}); ln = _lin(e)
    if ln is None:
        continue
    if t.get("waterway") in ("river",) :
        rios.append((ln, {"n": t.get("name", "")}))
    elif ln.is_closed and len(ln.coords) >= 4 and Polygon(ln.coords).area > 2e-4:
        lagos.append((Polygon(ln.coords), {"n": t.get("name", "")}))
CTX["rios"] = _gj([g for g, _ in rios], [p for _, p in rios], 0.0008)
CTX["lagos"] = _gj([g for g, _ in lagos], [p for _, p in lagos], 0.0008)
rut = [(_lin(e), e.get("tags", {})) for e in _carga("data/provincia_corrientes/osm/osm_rutas_dpto.json")]
rut = [(g, {"r": t.get("ref", "").split(";")[0], "t": 1 if t.get("highway") in ("trunk", "primary") else 2})
       for g, t in rut if g is not None and t.get("highway") in ("trunk", "primary", "secondary")]
CTX["rutas"] = _gj([g for g, _ in rut], [p for _, p in rut], 0.0005)
cal = []
for f in glob.glob("data/*/osm/osm_calles_ciudad.json"):
    for e in _carga(f):
        t = e.get("tags", {}); g = _lin(e)
        if g is None:
            continue
        pr = t.get("highway") in ("primary", "secondary", "tertiary", "trunk")
        cal.append((g, {"p": 1 if pr else 0, "n": t.get("name", "") if pr else ""}))
CTX["calles"] = _gj([g for g, _ in cal], [p for _, p in cal], 0.00004, 5)
# localidades: centro de los radios de cada area urbana del censo 2022
lug = []
Gl = gpd.read_file(f"data/provincias/{PROV}/cartografia/radios2022_prov.shp")
Gl["radio"] = pd.to_numeric(Gl.LINK, errors="coerce")
loc_r = may("codloc")
for _, a in AU[AU.pob >= 1000].iterrows():
    g = Gl[Gl.radio.isin(loc_r[loc_r == a.codloc].index)]
    if g.empty:
        continue
    g = g.to_crs(EPSG); g = g[g.area < 3e6] if (g.area < 3e6).any() else g
    c = gpd.GeoSeries([g.union_all().centroid], crs=EPSG).to_crs(4326).iloc[0]
    lug.append({"n": a.localidad, "p": int(a.pob), "x": round(c.x, 4), "y": round(c.y, 4)})
CTX["lugares"] = lug
open("docs/visor/contexto.json", "w", encoding="utf-8").write(json.dumps(CTX, separators=(",", ":"), ensure_ascii=False))
print("contexto:", {k: len(v) for k, v in CTX.items()}, round(os.path.getsize("docs/visor/contexto.json") / 1e6, 1), "MB")

IND = [  # grupo, clave, nombre, mayor es peor (None: neutro; "cat": categorias)
    ("Poblacion", "dens", "Densidad (hab/km2)", None), ("Poblacion", "men14", "Poblacion de 0 a 14 (%)", None),
    ("Poblacion", "may65", "Poblacion de 65 y mas (%)", None),
    ("Hogares y vivienda", "nbi", "Hogares con NBI (%)", True), ("Hogares y vivienda", "ipmh", "Hogares con privacion convergente IPMH (%)", True),
    ("Hogares y vivienda", "hac", "Hacinamiento critico (%)", True), ("Hogares y vivienda", "mat", "Materiales de calidad III y IV (%)", True),
    ("Hogares y vivienda", "tierra", "Piso de tierra (%)", True), ("Hogares y vivienda", "papeles", "Propietarios sin documentacion (%)", True),
    ("Hogares y vivienda", "agua", "Agua de red (%)", False), ("Hogares y vivienda", "cloaca", "Desague a cloaca (%)", False),
    ("Hogares y vivienda", "compu", "Con computadora (%)", False), ("Hogares y vivienda", "internet", "Sin internet (%)", True),
    ("Educacion", "sec", "20 a 29 con secundario completo (%)", False), ("Educacion", "clima", "Hogares con clima educativo bajo (%)", True),
    ("Educacion", "noasis", "13 a 17 que no asiste a la escuela (%)", True),
    ("Educacion", "km_prim", "Km por calles a la primaria mas cercana", True), ("Educacion", "km_sec", "Km por calles a la secundaria mas cercana", True),
    ("Trabajo", "desoc", "Desocupacion (%)", True), ("Trabajo", "inac", "Inactividad 18 a 64 (%)", True),
    ("Trabajo", "inf_ocup", "Ocupados sin aportes jubilatorios (%)", True), ("Trabajo", "informal", "Asalariados sin descuento jubilatorio (%)", True),
    ("Trabajo", "r_agro", "Ocupados en el agro (%)", None), ("Trabajo", "r_com", "Ocupados en comercio (%)", None),
    ("Trabajo", "r_cons", "Ocupados en construccion (%)", None), ("Trabajo", "r_dom", "Ocupados en servicio domestico (%)", None),
    ("Trabajo", "r_adm", "Ocupados en administracion publica (%)", None), ("Trabajo", "r_ens", "Ocupados en ensenanza (%)", None),
    ("Salud y proteccion", "sinos", "Sin obra social, prepaga ni plan estatal (%)", True),
    ("Salud y proteccion", "km_salud", "Km en linea recta al centro de salud publico", True),
    ("Salud y proteccion", "jub", "65+ que cobra jubilacion o pension (%)", False),
    ("Salud y proteccion", "madres", "Madres de 15 a 19 anos (% de las mujeres)", True),
    ("Territorio", "altura", "Altura sobre el nivel del agua (m, areas urbanas)", False),
    ("Territorio", "expuesta", "Construcciones bajas o que estuvieron bajo agua (%)", True),
    ("Tipologias", "tipologia", "Tipologia social del radio (relativa al departamento)", "cat"),
    ("Tipologias", "categoria", "NBI alto y lejos de la oferta publica (areas urbanas)", "cat"),
]
html = """<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Corrientes: radios censales 2022</title>
<meta name="claude:search" content="Mapa interactivo de los radios censales 2022 de la provincia de """ + NOMBRE_PROV + """. Se elige un indicador social, un departamento y una localidad, y al tocar un radio se ve su ficha con todos los valores. Es un visor tipo atlas o tablero geografico.">
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.css">
<script src="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.js"></script>
<style>
html,body{margin:0;height:100%;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;color:#1b1b1b}
#app{display:flex;flex-direction:column;height:100%}
header{padding:10px 14px;border-bottom:1px solid #ddd;display:flex;flex-wrap:wrap;gap:8px 14px;align-items:center}
header h1{font-size:16px;margin:0 8px 0 0}
select{font:inherit;font-size:13px;padding:4px 6px;border:1px solid #bbb;border-radius:6px;max-width:100%}
#map{flex:1;background:#f4f4f2}
.leyenda{background:#fff;padding:8px 10px;border-radius:8px;box-shadow:0 1px 4px rgba(0,0,0,.25);font-size:12px;line-height:1.5}
.leyenda i{display:inline-block;width:14px;height:10px;margin-right:6px;vertical-align:middle}
.ficha{font-size:12.5px;line-height:1.45;min-width:220px}.ficha b{font-size:13.5px}.ficha td{padding:1px 6px 1px 0}
.ficha td:last-child{text-align:right;font-variant-numeric:tabular-nums}
.nota{font-size:11px;color:#666}
.lug{background:none;border:0;box-shadow:none;font-weight:600;color:#222;text-shadow:0 0 3px #fff,0 0 3px #fff,0 0 2px #fff}.lug::before{display:none}
.leaflet-control-layers-toggle{background-image:none!important;width:auto!important;height:auto!important;padding:7px 11px;font-size:13px;color:#222;text-decoration:none}.leaflet-control-layers-toggle::after{content:"Capas y mapa base"}
</style></head><body><div id="app">
<header><h1>Corrientes - radios censales 2022</h1>
<select id="ind"></select><select id="dep"><option value="">Toda la provincia</option></select>
<select id="loc"><option value="">Todas las localidades</option></select>
<span class="nota">Toca un radio para ver todos sus valores. Colores por quintiles de la provincia.</span></header>
<div id="map"></div></div>
<script>
const IND = __IND__;
let D = null;
const PAL_MALO = ["#fff5eb","#fdd0a2","#fd8d3c","#d94801","#7f2704"], PAL_BUENO = ["#7f2704","#d94801","#fd8d3c","#fdd0a2","#fff5eb"],
      PAL_NEUTRO = ["#f2f0f7","#cbc9e2","#9e9ac8","#756bb1","#54278f"];
const map = L.map("map", {preferCanvas: true}).setView([-28.8, -58.0], 7);
map.createPane("ctx"); map.getPane("ctx").style.zIndex = 450; map.getPane("ctx").style.pointerEvents = "none";
map.createPane("nom"); map.getPane("nom").style.zIndex = 460; map.getPane("nom").style.pointerEvents = "none";
const base = {
  "Calles (OpenStreetMap)": L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {attribution: "&copy; OpenStreetMap", maxZoom: 19}),
  "Claro (CARTO)": L.tileLayer("https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png", {attribution: "&copy; OpenStreetMap, &copy; CARTO", maxZoom: 19}),
  "Satelite (Esri)": L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}", {attribution: "Esri, Maxar", maxZoom: 19})};
base["Claro (CARTO)"].addTo(map);
const capasCtx = {};
fetch("contexto.json").then(r => r.json()).then(C => {
  const r = L.canvas({pane: "ctx"});
  capasCtx["Rios y lagunas"] = L.layerGroup([
    L.geoJSON(C.lagos, {pane: "ctx", renderer: r, style: {color: "#3f7fb5", weight: .6, fillColor: "#8fc1e3", fillOpacity: .9}}),
    L.geoJSON(C.rios, {pane: "ctx", renderer: r, style: {color: "#2f6fa8", weight: 1.6}})]).addTo(map);
  capasCtx["Rutas"] = L.geoJSON(C.rutas, {pane: "ctx", renderer: r, style: f => ({color: "#333", weight: f.properties.t === 1 ? 1.8 : .9})}).addTo(map);
  const calles = L.geoJSON(C.calles, {pane: "ctx", renderer: r, style: f => ({color: "#222", weight: f.properties.p ? 1.1 : .35, opacity: .8})});
  capasCtx["Calles (desde zoom 12)"] = calles;
  const nombres = L.layerGroup(C.lugares.map(l => L.marker([l.y, l.x], {pane: "nom", interactive: false,
    icon: L.divIcon({className: "", html: "", iconSize: [0, 0]})}).bindTooltip(l.n, {permanent: true, direction: "center", className: "lug", pane: "nom"})));
  capasCtx["Nombres de localidades"] = nombres;
  const zoomCtx = () => { const z = map.getZoom();
    if (z >= 12) calles.addTo(map); else map.removeLayer(calles);
    nombres.eachLayer(m => { const ok = z >= 10 || (z >= 8 && C.lugares.find(l => l.n === m.getTooltip().getContent()).p >= 5000) || C.lugares.find(l => l.n === m.getTooltip().getContent()).p >= 20000;
      if (ok) m.openTooltip(); else m.closeTooltip(); }); };
  nombres.addTo(map); map.on("zoomend", zoomCtx); zoomCtx();
  L.control.layers(base, capasCtx, {collapsed: true}).addTo(map);
});
const selI = document.getElementById("ind"), selD = document.getElementById("dep"), selL = document.getElementById("loc");
const grupos = {}; IND.forEach(([k, n, m, g]) => { if (!grupos[g]) { grupos[g] = document.createElement("optgroup"); grupos[g].label = g; selI.appendChild(grupos[g]); } grupos[g].appendChild(new Option(n, k)); });
selI.value = "nbi";
const CATCOL = ["#1a9850", "#91cf60", "#fee08b", "#fc8d59", "#d73027", "#7f0000", "#4575b4", "#999999"];
const CATORD = {"categoria": ["NBI alto, lejos de salud y de secundaria", "NBI alto, lejos de salud", "NBI alto, lejos de secundaria", "NBI alto, con oferta cerca", "resto"]};
const CATCOLS = {"categoria": ["#67000d", "#cb181d", "#fb6a4a", "#fcbba1", "#f0f0f0"]};
let cats = [];
const esCat = () => IND.find(x => x[0] === selI.value)[2] === "cat";
let cortes = [], capa = null, ley = null;
const UNIDAD = k => { const n = IND.find(x => x[0] === k)[1];
  if (n.includes("(%") || n.includes("%)")) return " %"; if (n.includes("hab/km2")) return " hab/km²";
  if (n.startsWith("Km")) return " km"; if (n.includes("(m,") || n.includes("(m)")) return " m"; return ""; };
const fmt = v => v == null ? "-" : typeof v === "string" ? v : (Math.round(v * 10) / 10).toLocaleString("es-AR");
function quintiles(k) {
  const v = D.features.map(f => f.properties[k]).filter(x => x != null).sort((a, b) => a - b);
  const c = [0.2, 0.4, 0.6, 0.8].map(q => v[Math.floor(q * (v.length - 1))]);
  // sin cortes repetidos ni por debajo del minimo (por ejemplo, muchos radios en 0%)
  return [...new Set(c)].filter(x => x > v[0]);
}
function pal() { const m = IND.find(x => x[0] === selI.value)[2]; return m === true ? PAL_MALO : m === false ? PAL_BUENO : PAL_NEUTRO; }
function color(v) {
  if (v == null) return "#ffffff";
  if (esCat()) { const i = cats.indexOf(v); return (CATCOLS[selI.value] || CATCOL)[i] || "#cccccc"; }
  const p = pal(), n = cortes.length; let i = 0; while (i < n && v > cortes[i]) i++;
  return p[Math.round(i * (p.length - 1) / Math.max(n, 1))];
}
function ficha(p) {
  let h = `<div class="ficha"><b>Radio ${p.radio}</b><br>${p.loc} - Municipio ${p.mun || "-"} - Dpto. ${p.dep}<table>`;
  h += `<tr><td>Poblacion</td><td>${fmt(p.pob)}</td></tr><tr><td>Hogares</td><td>${fmt(p.hog)}</td></tr>`;
  let g0 = "";
  IND.forEach(([k, n, m, g]) => { if (m === "cat") return; if (g !== g0) { h += `<tr><td colspan=2 style="padding-top:6px"><b>${g}</b></td></tr>`; g0 = g; }
    h += `<tr><td>${n}</td><td>${fmt(p[k])}${p[k] == null ? "" : UNIDAD(k)}</td></tr>`; });
  if (p.tipologia) h += `<tr><td colspan=2 style="padding-top:6px"><b>Tipologia:</b> ${p.tipologia}</td></tr>`;
  if (p.categoria && p.categoria !== "resto") h += `<tr><td colspan=2><i>${p.categoria}</i></td></tr>`;
  return h + "</table></div>";
}
function dibujar() {
  const k = selI.value;
  if (esCat()) { const vs = [...new Set(D.features.map(f => f.properties[k]).filter(x => x != null))];
    cats = CATORD[k] ? CATORD[k].filter(c => vs.includes(c)) : vs.sort(); }
  else cortes = quintiles(k);
  if (capa) map.removeLayer(capa);
  const filtro = f => (!selD.value || f.properties.dep === selD.value) && (!selL.value || f.properties.loc === selL.value);
  capa = L.geoJSON(D, {filter: filtro, style: f => ({fillColor: color(f.properties[k]), fillOpacity: .62, color: "#555", weight: .35}),
    onEachFeature: (f, l) => l.bindPopup(ficha(f.properties), {maxWidth: 320, maxHeight: 320})}).addTo(map);
  if (ley) map.removeControl(ley);
  ley = L.control({position: "bottomright"});
  ley.onAdd = () => { const d = L.DomUtil.create("div", "leyenda"); const tit = "<b>" + IND.find(x => x[0] === k)[1] + "</b><br>";
    if (esCat()) { d.innerHTML = tit + cats.map(c => `<i style="background:${color(c)}"></i>${c}`).join("<br>"); return d; }
    const p = pal(), c = cortes, n = c.length, vmin = Math.min(...D.features.map(f => f.properties[k]).filter(x => x != null));
    const r = [];
    const u = UNIDAD(k);
    for (let i = 0; i <= n; i++) r.push([(i === 0 ? fmt(vmin) + " a " + fmt(c[0]) : i === n ? "mas de " + fmt(c[n - 1]) : fmt(c[i - 1]) + " a " + fmt(c[i])) + u,
                                         p[Math.round(i * (p.length - 1) / Math.max(n, 1))]]);
    if (!n) r.splice(0, r.length, [fmt(vmin), p[0]]);
    d.innerHTML = tit + r.map(([t, col]) => `<i style="background:${col}"></i>${t}`).join("<br>"); return d; };
  ley.addTo(map);
}
function encuadrar() { if (capa && capa.getLayers().length) map.fitBounds(capa.getBounds(), {padding: [10, 10]}); }
selI.onchange = dibujar;
selD.onchange = () => { selL.length = 1;
  [...new Set(D.features.filter(f => f.properties.dep === selD.value).map(f => f.properties.loc))].sort()
    .forEach(l => selL.add(new Option(l, l)));
  dibujar(); encuadrar(); };
selL.onchange = () => { dibujar(); encuadrar(); };
fetch("radios.json").then(r => r.json()).then(j => { D = j;
  [...new Set(D.features.map(f => f.properties.dep))].sort().forEach(d => selD.add(new Option(d, d)));
  dibujar(); });
</script></body></html>"""
html = html.replace("__IND__", json.dumps([[k, n, m, g_] for g_, k, n, m in IND], ensure_ascii=False))
os.makedirs("docs/visor", exist_ok=True)
open("docs/visor/radios.json", "w", encoding="utf-8").write(json.dumps(gj, separators=(",", ":"), ensure_ascii=False))
open("docs/visor/index.html", "w", encoding="utf-8").write(html)
print("radios:", len(G), "| docs/visor/index.html:", round(os.path.getsize("docs/visor/index.html") / 1e6, 1), "MB")
