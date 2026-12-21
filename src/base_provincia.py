# -*- coding: utf-8 -*-
"""Arma las bases de la provincia (PROV) a partir de los insumos nacionales:

- cartografia: radios 2010 y 2022 de la provincia, recortados de la cartografia nacional del CONICET
  (variables de entorno SHP2010 y SHP2022 con los shapefiles nacionales);
- salidas/provincias/<prov>/viviendas_municipio_2022.parquet: radio, gobierno local (codgl), localidad y personas de
  cada vivienda del censo 2022;
- data/provincias/<prov>/localidades_2022.csv y .gpkg: localidades del censo 2022 con su poblacion y su mancha
  (union de los radios donde es mayoria);
- data/provincias/<prov>/areas_urbanas.csv: gobiernos locales y localidades; "mapa" = localidad con 2.000 habitantes
  o mas y al menos 3 radios (las que tienen paginas propias en los atlas).

Uso: SHP2010=<radios 2010 nacional> SHP2022=<radios 2022 nacional> python src/base_provincia.py
Despues: SHP2022=... python src/departamentos_provincia.py
"""
import os, sys, zipfile
import numpy as np
import pandas as pd
import geopandas as gpd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from provincia import PROV, EPSG, NOMBRE_PROV

RAW = "data/censo_raw"
D = f"data/provincias/{PROV}"; S = f"salidas/provincias/{PROV}"
os.makedirs(f"{D}/cartografia", exist_ok=True); os.makedirs(S, exist_ok=True)
SUF = "prov"

# ---------------------------------------------------------------- cartografia
g10 = gpd.read_file(os.environ["SHP2010"])
c10 = next(c for c in ["COD_2010", "LINK", "link"] if c in g10.columns)
g10 = g10[g10[c10].astype(str).str.zfill(9).str.startswith(f"{PROV:02d}")].copy()
g10["COD_2010"] = g10[c10].astype(str).str.zfill(9)
g10.to_crs(4326).to_file(f"{D}/cartografia/radios2010_{SUF}.shp")
g22 = gpd.read_file(os.environ["SHP2022"])
g22 = g22[g22.LINK.astype(str).str.zfill(9).str.startswith(f"{PROV:02d}")].copy()
g22.to_crs(4326).to_file(f"{D}/cartografia/radios2022_{SUF}.shp")
print("radios 2010:", len(g10), "| 2022:", len(g22))

# ---------------------------------------------------------------- viviendas 2022
z = zipfile.ZipFile(f"{RAW}/ARG2022.zip")
ra = pd.read_csv(z.open("radio.csv"), usecols=["radio_ref_id", "redcoden"])
ra = ra[ra.redcoden // 10_000_000 == PROV]
ids = set(ra.radio_ref_id)
v = pd.concat(ch[ch.radio_ref_id.isin(ids)] for ch in
              pd.read_csv(z.open("vivienda.csv"), usecols=["radio_ref_id", "codgl", "codloc", "totpobv"], chunksize=3_000_000))
v = v.merge(ra, on="radio_ref_id")
v.to_parquet(f"{S}/viviendas_municipio_2022.parquet", index=False)

# ---------------------------------------------------------------- localidades y areas urbanas
lab = pd.read_csv(z.open("vivienda_labels_codloc.csv")); lab.columns = ["codloc", "localidad"]
lab = lab[pd.to_numeric(lab.codloc, errors="coerce").notna()]; lab["codloc"] = lab.codloc.astype(int)
gl = pd.read_csv(z.open("vivienda_labels_codgl.csv")); gl.columns = ["codgl", "municipio"]
gl = gl[pd.to_numeric(gl.codgl, errors="coerce").notna()]; gl["codgl"] = gl.codgl.astype(int)
may = lambda col: (v.groupby(["redcoden", col]).totpobv.sum().reset_index().sort_values("totpobv")
                   .groupby("redcoden").tail(1).set_index("redcoden")[col])
rloc = may("codloc")
loc = v.groupby("codloc").totpobv.sum().rename("pob").reset_index()
loc["dpto"] = loc.codloc // 1000
loc = loc.merge(lab, on="codloc", how="left")
loc.loc[loc.codloc % 1000 == 0, "localidad"] = "ZONA RURAL"
G = g22.to_crs(EPSG); G["radio"] = pd.to_numeric(G.LINK, errors="coerce"); G["codloc"] = G.radio.map(rloc)
man = G.dropna(subset=["codloc"]).dissolve("codloc").reset_index()[["codloc", "geometry"]]
man["codloc"] = man.codloc.astype(int)
L = gpd.GeoDataFrame(loc.merge(man, on="codloc", how="left"), geometry="geometry", crs=EPSG)
cen = L.geometry.representative_point().to_crs(4326)
L["lon"], L["lat"] = cen.x.round(5), cen.y.round(5)
L[["codloc", "dpto", "localidad", "pob", "lon", "lat"]].to_csv(f"{D}/localidades_2022.csv", index=False)
L[L.geometry.notna()].to_crs(4326).to_file(f"{D}/localidades_2022.gpkg")
# gobierno local de cada localidad: el que tiene mas personas en ella
lg = v.groupby(["codloc", "codgl"]).totpobv.sum().reset_index().sort_values("totpobv").groupby("codloc").tail(1)
AU = loc[loc.codloc % 1000 != 0].merge(lg[["codloc", "codgl"]], on="codloc").merge(gl, on="codgl", how="left")
nrad = rloc.reset_index().groupby("codloc").size()
AU["radios"] = AU.codloc.map(nrad).fillna(0).astype(int)
AU["mapa"] = (AU.pob >= 2000) & (AU.radios >= 3)
AU = AU[["dpto", "codgl", "municipio", "codloc", "localidad", "pob", "radios", "mapa"]].sort_values(["dpto", "pob"], ascending=[True, False])
AU.to_csv(f"{D}/areas_urbanas.csv", index=False)
print(f"{NOMBRE_PROV}: {len(AU)} localidades, {int(AU.mapa.sum())} areas urbanas con paginas propias")
print(AU[AU.mapa].to_string(index=False))
