# -*- coding: utf-8 -*-
"""
Accesibilidad escolar en el departamento Goya (censo 2022 + escuelas + red vial OSM).
- Demanda: chicos de 6-12 (primaria) y 13-17 (secundaria) por radio, y cuantos no asisten.
- Oferta: escuelas con coordenadas (Georef) y su nivel (padron oficial si esta; si no, por el nombre).
- Distancia por calles y caminos (OSM) desde cada radio a la escuela mas cercana de cada nivel:
  se promedia sobre los nodos de la red dentro del radio (en el campo la gente vive sobre los caminos).
Uso: python3 accesibilidad_escolar.py [carpeta_escuelas] [padron_corrientes.csv]
"""
import sys as _s, os as _o; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__)))
from provincia import PROV, EPSG, CRS, NOMBRE_PROV
import json, os, re, sys
import numpy as np
import pandas as pd
import geopandas as gpd
import networkx as nx
from shapely.geometry import Point
from scipy.spatial import cKDTree
from config import M, SAL, DATA, NAC   # municipio elegido (variable de entorno MUNICIPIO)

ESC = sys.argv[1] if len(sys.argv) > 1 else f"{DATA}/escuelas"
PADRON = sys.argv[2] if len(sys.argv) > 2 else None
OUT = SAL
SHP22 = os.environ.get("SHP22", f"data/provincias/{PROV}/cartografia/radios2022_prov.shp")
# para los demas departamentos de la provincia (escuelas_provincia.py pasa estas rutas)
RED = os.environ.get("RED", f"{ESC}/osm_red_vial.json")
GEOREF = os.environ.get("GEOREF", f"{ESC}/georef_establecimientos_goya.json")
OSMESC = os.environ.get("OSMESC", f"{ESC}/osm_escuelas.json")
PERSONAS = os.environ.get("PERSONAS", f"{OUT}/personas_goya2022_edu.parquet")
SLUG = M["nombre"].lower().replace(" ", "_")

# ---------------------------------------------------------------- red vial
el = json.load(open(RED))["elements"]
VEL = {"motorway": 80, "trunk": 70, "primary": 60, "secondary": 50, "tertiary": 40}   # solo para referencia
G = nx.Graph()
coords = {}
for w in el:
    if w.get("type") != "way" or "geometry" not in w:
        continue
    gs = w["geometry"]
    ns = w.get("nodes") or [(round(g["lon"], 7), round(g["lat"], 7)) for g in gs]   # sin ids: el nodo es la coordenada
    for n, g in zip(ns, gs):
        coords[n] = (g["lon"], g["lat"])
    for a, b in zip(ns[:-1], ns[1:]):
        G.add_edge(a, b)
ids = np.empty(len(coords), dtype=object); ids[:] = list(coords)
pts = gpd.GeoSeries(gpd.points_from_xy([coords[i][0] for i in ids], [coords[i][1] for i in ids]), crs=4326).to_crs(EPSG)
XY = np.c_[pts.x, pts.y]
pos = {n: XY[i] for i, n in enumerate(ids)}
for a, b in G.edges:
    G[a][b]["w"] = float(np.hypot(*(pos[a] - pos[b])))
comp = max(nx.connected_components(G), key=len)          # nos quedamos con la red conectada principal
G = G.subgraph(comp).copy()
keep = np.array([n in comp for n in ids])
ids, XY = ids[keep], XY[keep]
arbol = cKDTree(XY)
print("red:", G.number_of_nodes(), "nodos,", G.number_of_edges(), "tramos, km:", round(sum(d["w"] for *_, d in G.edges(data=True)) / 1000))

# ---------------------------------------------------------------- escuelas y nivel
E = pd.DataFrame(json.load(open(GEOREF))["establecimientos_educativos"])
E["lat"], E["lon"] = E.centroide.str["lat"], E.centroide.str["lon"]
E["cueanexo"] = E.id.astype(str)
E["cue"] = E.cueanexo.str[:7]


def nivel_por_nombre(n):
    n = n.upper()
    niv = set()
    adultos = bool(re.search(r"ADULT|TERMINALIDAD|C\.E\.S\.A|CENTRO DE EDUCACION SECUNDARIA", n))
    if re.search(r"J\.I\.N|JARDIN|INICIAL|DESARROLLO INFANTIL|MATERNAL", n): niv.add("inicial")
    if re.search(r"SUPERIOR|PROFESORADO|LENGUAS|COMPUTACION|EDUCACI[OÓ]N F[IÍ]SICA", n) and not re.search(r"COLEGIO", n): niv.add("superior/otros")
    if not adultos and re.search(r"COLEGIO|SECUNDARI|E\.F\.A|TECNICA|NORMAL|BACHILLER|COMERCIAL|AGROTECNICA|I\.S\.|IS\.", n): niv.add("secundario")
    if not adultos and re.search(r"PRIMARIA|^ESCUELA N|^ESCUELA Nº|^ESCUELA N°|NORMAL|PARROQUIAL|INSTITUTO", n): niv.add("primario")
    if adultos: niv.add("adultos")
    if "ESPECIAL" in n: niv = {"especial"}
    return niv


if PADRON and os.path.exists(PADRON):
    # padron oficial: columnas de oferta de educacion COMUN (Primario, Secundario, Secundario - INET)
    P = pd.read_csv(PADRON, dtype=str)
    # con escuelas de toda la provincia (escuelas_provincia) se usa el padron de la provincia: la escuela mas cercana
    # puede estar en otro departamento
    P = P[P["Código de departamento"].astype(str).str.strip().str[:2] == str(M["dpto"])[:2]].copy() if os.environ.get("TODA_PROVINCIA") \
        else P[P["Código de departamento"].astype(str).str.strip() == str(M["dpto"])].copy()
    P["cueanexo"] = P.Cueanexo.str.replace(r"\D", "", regex=True).str.zfill(9)
    si = lambda c: P[c].fillna("").str.strip().eq("1") if c in P else False
    P["p_prim"] = si("Primario")
    P["p_sec"] = si("Secundario") | si("Secundario - INET")
    P["p_adult"] = si("Adultos")
    E = E.merge(P[["cueanexo", "p_prim", "p_sec", "p_adult", "Sector", "Ámbito", "Localidad", "Código de departamento"]], on="cueanexo", how="left")
    sin = E.p_prim.isna()
    print("escuelas con coordenadas sin dato en el padron:", int(sin.sum()), "| en el padron sin coordenadas:",
          int((~P.cueanexo.isin(E.cueanexo)).sum()), list(P.loc[~P.cueanexo.isin(E.cueanexo), "Nombre"])[:10])
    # escuelas del padron sin coordenadas en Georef: se ubican con OpenStreetMap por numero o nombre
    osm = [(e["tags"].get("name", "").upper(), e.get("center", e)) for e in json.load(open(OSMESC))["elements"]] if os.path.exists(OSMESC) else []
    nuevas = []
    for _, f in P[~P.cueanexo.isin(E.cueanexo)].iterrows():
        nom = f.Nombre.upper()
        num = re.search(r"N[º°]\s*(\d+)", nom)
        pal = [w for w in re.findall(r"[A-ZÁÉÍÓÚÑ]{6,}", nom) if w not in ("ESCUELA", "EXTENSION", "AULICA", "PRIMARIA", "CENTRO", "EDUCACION", "AGROTECNICA", "PARAJE")]
        hit = None
        for n, c in osm:
            if num and re.search(rf"\b{num.group(1)}\b", n) and (not pal or any(w in n for w in pal)):
                hit = c; break
        if hit is None and pal:
            hit = next((c for n, c in osm if all(w in n for w in pal[:2])), None)
        if hit is not None and "lat" in hit:
            nuevas.append({"nombre": f.Nombre, "cueanexo": f.cueanexo, "cue": f.cueanexo[:7], "lat": hit["lat"], "lon": hit["lon"],
                           "p_prim": f.p_prim, "p_sec": f.p_sec, "p_adult": f.p_adult, "Sector": f.Sector, "Ámbito": f["Ámbito"], "Localidad": f.Localidad})
    print("ubicadas con OSM:", [x["nombre"] for x in nuevas])
    E = pd.concat([E, pd.DataFrame(nuevas)], ignore_index=True)
    if os.environ.get("TODA_PROVINCIA"):
        # Georef a veces ubica la escuela en otra localidad (ej.: el colegio de Paso de la Patria aparece en San Cosme).
        # Si queda a mas de 4 km del centro de la localidad que dice el padron (censo 2022, mismo departamento y mismo
        # nombre; los codigos de localidad del padron no son los del censo), se la mueve ahi.
        import unicodedata
        llano = lambda t: unicodedata.normalize("NFKD", str(t)).encode("ascii", "ignore").decode().upper().strip()
        # Si la escuela cae a mas de 1 km del area de los radios de su localidad, se la mueve al centro de la localidad.
        LG = gpd.read_file(f"data/provincias/{str(M['dpto'])[:2]}/localidades_2022.gpkg").to_crs(EPSG)
        LOC = {(int(r.dpto), llano(r.localidad)): (r.lon, r.lat, r.geometry.buffer(1000)) for r in LG.itertuples()}
        movidas = []
        for i, f in E.iterrows():
            try:
                dp = int(str(f.get("Código de departamento")).strip())
            except ValueError:
                continue
            q = LOC.get((dp, llano(f.get("Localidad", ""))))
            if q is None or pd.isna(f.lat):
                continue
            pt = gpd.GeoSeries(gpd.points_from_xy([f.lon], [f.lat]), crs=4326).to_crs(EPSG).iloc[0]
            if not q[2].contains(pt):
                movidas.append((f.nombre, f.Localidad, round(q[2].distance(pt) / 1000 + 1, 1)))
                E.loc[i, ["lon", "lat"]] = (q[0], q[1])
        print("escuelas movidas a su localidad (Georef las ubicaba lejos):", len(movidas), movidas[:8])
    E["niveles"] = [({"primario"} if a else set()) | ({"secundario"} if b else set()) if isinstance(a, (bool, np.bool_)) else nivel_por_nombre(n)
                    for a, b, n in zip(E.p_prim, E.p_sec, E.nombre)]
    FUENTE = "padron oficial 2026"
else:
    E["niveles"] = E.nombre.map(nivel_por_nombre)
    FUENTE = "nombre del establecimiento (provisorio)"
E["primario"] = E.niveles.map(lambda s: "primario" in s)
E["secundario"] = E.niveles.map(lambda s: "secundario" in s)
Eg = gpd.GeoDataFrame(E, geometry=gpd.points_from_xy(E.lon, E.lat), crs=4326).to_crs(EPSG)
d_snap, i_snap = arbol.query(np.c_[Eg.geometry.x, Eg.geometry.y])
Eg["nodo"], Eg["dist_a_red"] = ids[i_snap], d_snap
print("escuelas:", len(Eg), "| primarias:", Eg.primario.sum(), "| secundarias:", Eg.secundario.sum(), "| nivel segun", FUENTE)

# ---------------------------------------------------------------- distancia por red a la escuela mas cercana de cada nivel
dist = {}
for niv in ["primario", "secundario"]:
    fuentes = set(Eg.loc[Eg[niv], "nodo"])
    dist[niv] = nx.multi_source_dijkstra_path_length(G, fuentes, weight="w")

# ---------------------------------------------------------------- radios y demanda
R = gpd.read_file(SHP22)
R = R[R.LINK.astype(str).str.startswith(str(M["dpto"]))].to_crs(EPSG)
R["radio"] = pd.to_numeric(R.LINK)
R = R.dissolve("radio", aggfunc="first").reset_index()[["radio", "TIPO", "geometry"]]
Pp = pd.read_parquet(PERSONAS); Pp = Pp[Pp.radio // 10000 == M["dpto"]]
dem = pd.DataFrame({
    "p6_12": Pp[Pp.edad.between(6, 12)].groupby("radio").size(),
    "noasis6_12": Pp[Pp.edad.between(6, 12) & (Pp.conasi != 1)].groupby("radio").size(),
    "p13_17": Pp[Pp.edad.between(13, 17)].groupby("radio").size(),
    "noasis13_17": Pp[Pp.edad.between(13, 17) & (Pp.conasi != 1)].groupby("radio").size(),
}).fillna(0)
R = R.merge(dem, left_on="radio", right_index=True, how="left").fillna({c: 0 for c in dem.columns})
nb = pd.read_csv(f"{NAC}/radios2022.csv")
nb = nb[nb.radio // 10000 == M["dpto"]][["radio", "hogares", "h_of_nbi_tot"]]
R = R.merge(nb, on="radio", how="left")
R["pct_nbi"] = 100 * R.h_of_nbi_tot / R.hogares.replace(0, np.nan)

# nodos de la red dentro de cada radio (respaldo para radios sin construcciones detectadas)
nodos = gpd.GeoDataFrame({"nodo": ids}, geometry=gpd.points_from_xy(XY[:, 0], XY[:, 1]), crs=EPSG)
sj = gpd.sjoin(nodos, R[["radio", "geometry"]], predicate="within")
for niv in ["primario", "secundario"]:
    sj["d_" + niv] = sj.nodo.map(dist[niv])
agg_red = sj.groupby("radio")[["d_primario", "d_secundario"]].mean()

# construcciones (techos de Microsoft Building Footprints): la distancia se mide desde cada casa
EDIF = sys.argv[3] if len(sys.argv) > 3 else os.environ.get("EDIF")
B = None
if EDIF and os.path.exists(EDIF):
    B = pd.read_csv(EDIF)
    n0 = len(B)
    B = B[B.m2.between(20, 600)]                       # viviendas: sin casillas minimas ni galpones grandes
    B = gpd.GeoDataFrame(B, geometry=gpd.points_from_xy(B.lon, B.lat), crs=4326).to_crs(EPSG)
    B = gpd.sjoin(B, R[["radio", "geometry"]], predicate="within").drop(columns="index_right")
    acc, ii = arbol.query(np.c_[B.geometry.x, B.geometry.y])
    B["acceso"] = acc                                  # tramo en linea recta de la casa al camino mas cercano
    for niv in ["primario", "secundario"]:
        B["d_" + niv] = [dist[niv].get(n, np.nan) for n in ids[ii]] + acc
    nb = B.groupby("radio").size()
    print(f"construcciones: {n0} detectadas, {len(B)} usadas como viviendas (20-600 m2); radios con casas: {len(nb)} de {len(R)}")
    agg = B.groupby("radio")[["d_primario", "d_secundario"]].mean()
    agg = agg.combine_first(agg_red)
    METODO = "desde cada construccion (techos detectados por satelite)"
else:
    agg = agg_red
    METODO = "promedio de los puntos de la red vial de cada radio"
R = R.merge(agg, left_on="radio", right_index=True, how="left")
falta = R.d_primario.isna()
if falta.any():
    rp = R.loc[falta].geometry.representative_point()
    _, ii = arbol.query(np.c_[rp.x, rp.y])
    for niv in ["primario", "secundario"]:
        R.loc[falta, "d_" + niv] = [dist[niv].get(n, np.nan) for n in ids[ii]]
R["km_prim"], R["km_sec"] = R.d_primario / 1000, R.d_secundario / 1000
R["urbano"] = R.TIPO.eq("U")

# ---------------------------------------------------------------- resumen
def tramo(km, cortes=(0.5, 1, 2, 5, 10)):
    et = [f"hasta {cortes[0]} km"] + [f"{a}-{b} km" for a, b in zip(cortes[:-1], cortes[1:])] + [f"mas de {cortes[-1]} km"]
    return pd.cut(km, [-1, *cortes, 1e9], labels=et)

filas = []
for niv, pob, no in [("primario", "p6_12", "noasis6_12"), ("secundario", "p13_17", "noasis13_17")]:
    col = "d_" + niv
    if B is not None:
        # los chicos de cada radio se reparten en partes iguales entre sus casas
        Bb = B.merge(R[["radio", pob, no]], on="radio")
        n = Bb.groupby("radio").radio.transform("size")
        base = pd.DataFrame({"km": Bb[col] / 1000, "chicos": Bb[pob] / n, "no": Bb[no] / n})
        sinc = R[~R.radio.isin(B.radio)]               # radios sin casas detectadas: valor del radio
        base = pd.concat([base, pd.DataFrame({"km": sinc[col] / 1000, "chicos": sinc[pob], "no": sinc[no]})])
    else:
        base = pd.DataFrame({"km": R[col] / 1000, "chicos": R[pob], "no": R[no]})
    t = base.assign(tr=tramo(base.km)).groupby("tr", observed=False).agg(chicos=("chicos", "sum"), no_asisten=("no", "sum"))
    t["% de los chicos"] = 100 * t.chicos / t.chicos.sum()
    t["% no asiste"] = 100 * t.no_asisten / t.chicos.replace(0, np.nan)
    t.insert(0, "nivel", niv)
    filas.append(t.reset_index())
res = pd.concat(filas).round(1)
print(f"\nDistancia por calles/caminos a la escuela mas cercana (chicos del dpto {M['nombre']}, censo 2022) -", METODO)
print(res.to_string(index=False))
for zona, m in [("urbano", R.urbano), ("rural/mixto", ~R.urbano)]:
    print(f"{zona}: km promedio ponderado a primaria {np.average(R.km_prim[m], weights=R.p6_12[m] + 1e-9):.2f}, "
          f"a secundaria {np.average(R.km_sec[m], weights=R.p13_17[m] + 1e-9):.2f}")
cor = R[R.p13_17 > 0]
print("correlacion (radios) distancia a secundaria vs % 13-17 que no asiste:",
      round(np.corrcoef(cor.km_sec, cor.noasis13_17 / cor.p13_17)[0, 1], 2))
R.drop(columns="geometry").to_csv(f"{OUT}/accesibilidad_escolar_radios2022.csv", index=False)
res.to_csv(f"{OUT}/accesibilidad_escolar_resumen.csv", index=False)
Eg.drop(columns=["geometry", "centroide", "departamento", "provincia"], errors="ignore").assign(
    niveles=lambda d: d.niveles.map(lambda s: ", ".join(sorted(s)))).to_csv(f"{OUT}/escuelas_{SLUG}.csv", index=False)
R.to_file(f"{OUT}/accesibilidad_escolar.gpkg", driver="GPKG")
if B is not None:
    B[["radio", "m2", "acceso", "d_primario", "d_secundario", "geometry"]].to_file(f"{OUT}/accesibilidad_escolar.gpkg", layer="casas", driver="GPKG")
Eg[["nombre", "cueanexo", "primario", "secundario", "geometry"]].to_file(f"{OUT}/accesibilidad_escolar.gpkg", layer="escuelas", driver="GPKG")
