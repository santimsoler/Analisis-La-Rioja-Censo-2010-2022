# -*- coding: utf-8 -*-
"""Centros de salud publicos de Corrientes con coordenadas: REFES ubicado por direccion (colab/corrientes_6) mas los
de OpenStreetMap, sin duplicados.

Controles:
- un establecimiento del REFES ubicado fuera de su departamento (Georef u OSM lo pusieron en otro lugar) se descarta;
- si su localidad es un area urbana y quedo a mas de 1,5 km de ella, tambien;
- los puntos de OSM a menos de 150 m de uno del REFES se toman como el mismo establecimiento.

Uso: python src/salud_ubicada.py
Entrada: data/provincias/<prov>/salud/refes_publicos_geocod_raw.csv (de la celda 6) y osm_salud_provincia.json
Salida: data/provincias/<prov>/salud/refes_publicos_ubicados.csv (la usa carencia_oferta.py)
"""
import sys as _s, os as _o; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__)))
from provincia import PROV, EPSG, CRS, NOMBRE_PROV
import os, sys, re, json, unicodedata
import numpy as np
import pandas as pd
import geopandas as gpd
from scipy.spatial import cKDTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import areas

CRS = CRS
norm = lambda s: re.sub(r"[^a-z0-9 ]", "", unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()).strip()

R = pd.read_csv(f"data/provincias/{PROV}/salud/refes_publicos_geocod_raw.csv")
R = R.dropna(subset=["lon", "lat"])
R = gpd.GeoDataFrame(R, geometry=gpd.points_from_xy(R.lon, R.lat), crs=4326).to_crs(CRS)
G = gpd.read_file(f"data/provincias/{PROV}/cartografia/radios2022_prov.shp").to_crs(CRS)
G["dpto"] = pd.to_numeric(G.LINK, errors="coerce") // 10000
DEP = pd.read_csv(f"data/provincias/{PROV}/departamentos.csv")
dep_pol = G.dissolve("dpto").geometry.buffer(1000)
nom2dpto = {norm(n): d for d, n in zip(DEP.dpto, DEP.departamento)}
R["dpto"] = R.DEPARTAMENTO_NOMBRE.map(lambda x: nom2dpto.get(norm(x)))
ok_dep = [d in dep_pol.index and dep_pol[d].contains(p) for d, p in zip(R.dpto, R.geometry)]
R["ok"] = ok_dep
# localidades que son areas urbanas: a menos de 1,5 km de su mancha
AU = areas.tabla()
AU = AU[AU.radios >= 1]
for _, a in AU.iterrows():
    m = (R.dpto == a.dpto) & (R.LOCALIDAD_NOMBRE.map(norm) == norm(a.localidad))
    if not m.any():
        continue
    areas.AREA = int(a.codloc); areas.radios_2022.cache_clear(); areas.poligono.cache_clear()
    pol = areas.poligono(CRS).buffer(1500)
    R.loc[m, "ok"] = R.loc[m, "ok"] & R.loc[m].geometry.within(pol)
print("REFES con coordenadas:", len(R), "| validos:", int(R.ok.sum()), "| descartados:", int((~R.ok).sum()))
R = R[R.ok]
R["fuente"] = "REFES " + R.metodo.astype(str)

# OSM (mismo filtro que carencia_oferta.py)
el = json.load(open(f"data/provincias/{PROV}/osm/osm_salud_provincia.json"))["elements"]
PUB = re.compile(r"\b(caps|saps|hospital|centro de salud|centro de atencion primaria|sala|puesto|unidad sanitaria|cic)\b")
PRIV = re.compile(r"sanatorio|clinica|consultorio|instituto|farmacia|laboratorio|odontolog|privad|medicom|galeno|swiss|osde|iosc|pami|ioscor")
f = []
for e in el:
    t = e.get("tags", {}); n = norm(t.get("name", ""))
    if (t.get("amenity") or "") in ("pharmacy", "dentist", "laboratory") or not n or PRIV.search(n) or not PUB.search(n):
        continue
    if "lat" in e:
        x, y = e["lon"], e["lat"]
    elif "center" in e:
        x, y = e["center"]["lon"], e["center"]["lat"]
    elif e.get("geometry"):
        x, y = np.mean([c["lon"] for c in e["geometry"]]), np.mean([c["lat"] for c in e["geometry"]])
    else:
        continue
    f.append((t.get("name"), x, y))
O = gpd.GeoDataFrame(pd.DataFrame(f, columns=["ESTABLECIMIENTO_NOMBRE", "lon", "lat"]),
                     geometry=gpd.points_from_xy([a[1] for a in f], [a[2] for a in f]), crs=4326).to_crs(CRS)
O = O.drop_duplicates("ESTABLECIMIENTO_NOMBRE")
d, _ = cKDTree(np.c_[R.geometry.x, R.geometry.y]).query(np.c_[O.geometry.x, O.geometry.y])
O = O[d > 150].copy()
O["fuente"] = "OpenStreetMap"
T = pd.concat([R[["ESTABLECIMIENTO_NOMBRE", "LOCALIDAD_NOMBRE", "DEPARTAMENTO_NOMBRE", "TIPOLOGIA_SIGLA", "fuente", "geometry"]],
               O[["ESTABLECIMIENTO_NOMBRE", "fuente", "geometry"]]], ignore_index=True)
T = gpd.GeoDataFrame(T, geometry="geometry", crs=CRS).to_crs(4326)
T["lon"], T["lat"] = T.geometry.x.round(6), T.geometry.y.round(6)
T.drop(columns="geometry").to_csv(f"data/provincias/{PROV}/salud/refes_publicos_ubicados.csv", index=False)
print("centros publicos con coordenadas:", len(T), T.fuente.value_counts().to_dict())
