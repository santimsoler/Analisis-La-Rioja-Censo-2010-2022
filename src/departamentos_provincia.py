# -*- coding: utf-8 -*-
"""Arma la tabla de departamentos de una provincia: cabecera (localidad mas poblada en 2022), radios de la cabecera,
recuadros del departamento y de la ciudad (para bajar OpenStreetMap) y centro de la ciudad.

Salida: data/provincias/<prov>/departamentos.csv y radios_cabecera_2022.csv. La usa config.py para cargar
automaticamente todos los municipios (departamentos) de la provincia.
Uso: PROV=18 python src/departamentos_provincia.py
"""
import sys as _s, os as _o; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__)))
from provincia import PROV, EPSG, CRS, NOMBRE_PROV
import os, zipfile
import numpy as np, pandas as pd, geopandas as gpd

# PROV viene de provincia.py
RAW = os.environ.get("RAW", "data/censo_raw")
SHP = os.environ.get("SHP2022", "data/cartografia/radios2022_v1.0.shp")
OUT = os.path.join("data", "provincias", str(PROV)); os.makedirs(OUT, exist_ok=True)

z = zipfile.ZipFile(os.path.join(RAW, "ARG2022.zip"))
ra = pd.read_csv(z.open("radio.csv"), usecols=["radio_ref_id", "redcoden"])
ra = ra[ra.redcoden // 10_000_000 == PROV]
ids = set(ra.radio_ref_id)
v = pd.concat(ch[ch.radio_ref_id.isin(ids)] for ch in
              pd.read_csv(z.open("vivienda.csv"), usecols=["radio_ref_id", "codloc", "totpobv"], chunksize=3_000_000))
v = v.merge(ra, on="radio_ref_id"); v["dpto"] = v.redcoden // 10000
lab = pd.read_csv(z.open("vivienda_labels_codloc.csv")); lab.columns = ["codloc", "localidad"]
dl = pd.read_csv(z.open("dpto_labels_dpto.csv")); dl.columns = ["dpto", "departamento"]

lp = v.groupby(["dpto", "codloc"]).totpobv.sum().reset_index()
pob_dpto = lp.groupby("dpto").totpobv.sum().rename("pob_dpto_2022")
lp = lp[lp.codloc % 1000 != 0]                       # sin la zona rural dispersa (codigo terminado en 000)
cab = lp.sort_values("totpobv").groupby("dpto").tail(1).rename(columns={"totpobv": "pob_cabecera_2022"})
cab = cab.merge(lab, on="codloc", how="left").merge(dl, on="dpto").merge(pob_dpto, on="dpto")

# radios de la cabecera: los que tienen la mayoria de su poblacion en esa localidad
rl = v.groupby(["redcoden", "codloc"]).totpobv.sum().reset_index()
rl["sh"] = rl.totpobv / rl.groupby("redcoden").totpobv.transform("sum")
rc = rl.merge(cab[["dpto", "codloc"]], on="codloc")
rc = rc[rc.sh >= 0.5][["redcoden", "codloc", "sh"]]
rc.to_csv(os.path.join(OUT, "radios_cabecera_2022.csv"), index=False)

g = gpd.read_file(SHP); g["redcoden"] = pd.to_numeric(g.LINK, errors="coerce")
g = g[g.redcoden // 10_000_000 == PROV].to_crs(4326); g["dpto"] = g.redcoden // 10000
filas = []
for _, c in cab.iterrows():
    gd = g[g.dpto == c.dpto]; gc = gd[gd.redcoden.isin(rc.redcoden)]
    gc = gc[gc.redcoden.isin(rl[(rl.codloc == c.codloc) & (rl.sh >= .5)].redcoden)]
    W, S, E, N = gd.total_bounds; w, s, e, n = gc.total_bounds
    ctr = gc.to_crs(22185).union_all().centroid
    ctr = gpd.GeoSeries([ctr], crs=22185).to_crs(4326).iloc[0]
    filas.append({"dpto": c.dpto, "departamento": c.departamento, "codloc_cabecera": c.codloc, "cabecera": c.localidad,
                  "pob_cabecera_2022": c.pob_cabecera_2022, "pob_dpto_2022": c.pob_dpto_2022,
                  "lon_centro": round(ctr.x, 4), "lat_centro": round(ctr.y, 4),
                  "dpto_W": round(W, 4), "dpto_S": round(S, 4), "dpto_E": round(E, 4), "dpto_N": round(N, 4),
                  "ciudad_W": round(w - .01, 4), "ciudad_S": round(s - .01, 4), "ciudad_E": round(e + .01, 4), "ciudad_N": round(n + .01, 4)})
D = pd.DataFrame(filas).sort_values("dpto")
D.to_csv(os.path.join(OUT, "departamentos.csv"), index=False)
print(D[["dpto", "departamento", "cabecera", "pob_cabecera_2022", "pob_dpto_2022"]].to_string(index=False))
