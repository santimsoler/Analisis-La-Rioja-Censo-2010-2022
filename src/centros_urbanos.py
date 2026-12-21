# -*- coding: utf-8 -*-
"""Centro de referencia de cada area urbana: la plaza principal (donde suele estar la municipalidad y la iglesia).

Criterio, en orden:
1. Correcciones manuales (CORRECCIONES abajo): Goya, Plaza Mitre; Corrientes, peatonal Junin.
2. La plaza de OpenStreetMap ("Plaza ...") mas cercana a la municipalidad de la localidad, si esta a menos de 500 m.
3. La municipalidad.
4. La plaza mas cercana al casco (centro de los radios mas chicos, que es donde la ciudad es mas densa).
5. El centro del casco.
La tabla queda en data/provincias/<prov>/centros_urbanos.csv, con la columna "metodo" para revisar y corregir a mano.

Uso: python src/centros_urbanos.py
"""
import sys as _s, os as _o; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__)))
from provincia import PROV, EPSG, CRS, NOMBRE_PROV
import os, sys, json, re, glob, unicodedata
import numpy as np
import pandas as pd
import geopandas as gpd
from shapely.geometry import Point, LineString
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import areas

CRS = CRS
norm = lambda s: re.sub(r"[^a-z0-9 ]", "", unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()).strip()
CORRECCIONES = {   # codloc: (nombre del lugar en OSM, tipo)
    18070020: ("Plaza Mitre", "plaza"),
    18021020: ("Junin", "peatonal"),
}


def punto(e):
    if "lat" in e:
        return Point(e["lon"], e["lat"])
    if "center" in e:
        return Point(e["center"]["lon"], e["center"]["lat"])
    g = e.get("geometry")
    if g:
        return LineString([(c["lon"], c["lat"]) for c in g]).centroid if len(g) > 1 else Point(g[0]["lon"], g[0]["lat"])
    return None


filas = []
for f in glob.glob("data/*/osm/osm_referencias_ciudad.json") + glob.glob("data/*/osm/osm_calles_ciudad.json"):
    for e in json.load(open(f))["elements"]:
        t = e.get("tags", {}); p = punto(e)
        if p is None:
            continue
        n = t.get("name", "")
        tipo = ("muni" if t.get("amenity") == "townhall" else
                "plaza" if norm(n).startswith("plaza") else
                "peatonal" if t.get("highway") == "pedestrian" else None)
        if tipo:
            filas.append((n, tipo, p))
O = gpd.GeoDataFrame(filas, columns=["nombre", "tipo", "geometry"], crs=4326).to_crs(CRS)
O = O[~O.assign(_x=O.geometry.x.round(-1), _y=O.geometry.y.round(-1)).duplicated(["nombre", "tipo", "_x", "_y"])]   # el mismo lugar bajado dos veces
G = gpd.read_file(f"data/provincias/{PROV}/cartografia/radios2022_prov.shp").to_crs(CRS)
G["radio"] = pd.to_numeric(G.LINK, errors="coerce")
AU = areas.tabla()
AU = AU[AU.radios >= 1]
res = []
for _, a in AU.iterrows():
    areas.AREA = int(a.codloc); areas.radios_2022.cache_clear(); areas.poligono.cache_clear()
    g = G[G.radio.isin(areas.radios_2022())]
    if g.empty:
        continue
    pol = g.union_all().buffer(300)
    chicos = g[g.area < np.quantile(g.area, 0.5)] if len(g) >= 4 else g
    casco = chicos.union_all().centroid
    o = O[O.within(pol)]
    plazas, munis, peat = o[o.tipo == "plaza"], o[o.tipo == "muni"], o[o.tipo == "peatonal"]
    metodo, p, nom = None, None, ""
    if a.codloc in CORRECCIONES:
        n_, t_ = CORRECCIONES[a.codloc]
        m = o[(o.tipo == t_) & o.nombre.map(norm).str.contains(norm(n_))]
        if len(m):
            p = m.geometry.union_all().centroid if t_ == "peatonal" else m.geometry.iloc[0]
            metodo, nom = "correccion manual", f"{t_} {n_}"
    if p is None and len(munis):
        mm = munis[munis.nombre.map(norm).str.contains(norm(a.municipio)[:8])]
        mu = (mm if len(mm) else munis).geometry
        mu = mu.iloc[np.argmin(mu.distance(casco))]
        if len(plazas):
            d = plazas.distance(mu)
            if d.min() < 500:
                p, nom, metodo = plazas.geometry.iloc[int(np.argmin(d))], plazas.nombre.iloc[int(np.argmin(d))], "plaza junto a la municipalidad"
        if p is None:
            p, nom, metodo = mu, "Municipalidad", "municipalidad"
    if p is None and len(plazas):
        d = plazas.distance(casco)
        if d.min() < 1000:
            p, nom, metodo = plazas.geometry.iloc[int(np.argmin(d))], plazas.nombre.iloc[int(np.argmin(d))], "plaza mas cercana al casco"
    if p is None:
        p, nom, metodo = casco, "centro del casco", "centro del casco (sin plaza en OSM)"
    ll = gpd.GeoSeries([p], crs=CRS).to_crs(4326).iloc[0]
    res.append(dict(dpto=a.dpto, codloc=a.codloc, localidad=a.localidad, lugar=nom, metodo=metodo,
                    lon=round(ll.x, 6), lat=round(ll.y, 6), dist_al_casco_m=round(p.distance(casco))))
T = pd.DataFrame(res)
T.to_csv(f"data/provincias/{PROV}/centros_urbanos.csv", index=False)
print(T.metodo.value_counts().to_string())
print(T[T.localidad.isin(list(T.localidad.head(8)))].to_string(index=False))
