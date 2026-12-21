# -*- coding: utf-8 -*-
"""Acceso a la salud publica en toda la provincia: distancia de cada construccion habitada al establecimiento publico
mas cercano de cada nivel, y poblacion a mas de 5, 10 y 20 km por departamento.

- Establecimientos: REFES (Registro Federal de Establecimientos de Salud), solo los publicos (provinciales, municipales,
  nacionales y universitarios publicos), en tres niveles como en Goya:
    hospital: con internacion (ESCIG y especializados);  atencion diaria: ESSDIT;  sala: ESSIDT (3 dias o menos).
  Cada nivel incluye a los de arriba (un hospital tambien atiende como sala).
- Ubicacion: el REFES no trae coordenadas. Cada establecimiento se ubica en el centro poblado de su localidad (promedio
  de los radios de la localidad ponderado por poblacion). Sirve para medir la distancia desde el campo y los pueblos;
  dentro de una ciudad no distingue barrios (para eso esta el analisis de Goya con ubicaciones exactas).
- Poblacion: las construcciones de Overture (20 a 600 m2) dentro de cada radio se reparten la poblacion 2022 del radio.
- Distancia en linea recta.
Uso: PROV=18 python src/salud_provincia.py <refes_corrientes.csv> <construcciones_corrientes.csv.gz>
Salidas: salidas/provincias/<prov>/Salud_acceso_departamentos.csv, salud_establecimientos_ubicados.csv
"""
import sys as _s, os as _o; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__)))
from provincia import PROV, EPSG, CRS, NOMBRE_PROV
import os, sys, glob
import numpy as np, pandas as pd, geopandas as gpd
from scipy.spatial import cKDTree

# PROV viene de provincia.py
REFES, CONS = sys.argv[1], sys.argv[2]
OUT = os.path.join("salidas", "provincias", str(PROV)); os.makedirs(OUT, exist_ok=True)
dep = pd.read_csv(f"data/provincias/{PROV}/departamentos.csv").set_index("dpto")

# radios 2022 con poblacion y localidad mayoritaria
rad = gpd.read_file(glob.glob(f"data/provincias/{PROV}/cartografia/radios2022_*.shp")[0]).to_crs(22185)
rad["radio"] = pd.to_numeric(rad.LINK, errors="coerce"); rad = rad.dissolve("radio").reset_index()[["radio", "geometry"]]
v = pd.read_parquet(os.environ.get("VIV", "salidas/provincias/18/viviendas_localidad_2022.parquet"))
pl = v.groupby(["redcoden", "codloc"]).totpobv.sum().reset_index()
pob = pl.groupby("redcoden").totpobv.sum()
loc_rad = pl.sort_values("totpobv").groupby("redcoden").tail(1).set_index("redcoden").codloc
rad["pob"] = rad.radio.map(pob).fillna(0); rad["codloc"] = rad.radio.map(loc_rad)
pt = rad.geometry.representative_point()
rad["x"], rad["y"] = pt.x, pt.y
# centro poblado de cada localidad (en las rurales dispersas, codigo terminado en 000, el del departamento)
L = rad[rad.pob > 0].groupby("codloc").apply(lambda g: pd.Series({"x": np.average(g.x, weights=g.pob), "y": np.average(g.y, weights=g.pob)}))

# establecimientos publicos
r = pd.read_csv(REFES, dtype=str)
PUB = {"Provincial", "Municipal", "Nacional", "Universitario público"}
r = r[r.ORIGEN_FINANCIAMIENTO.isin(PUB)].copy()
r["nivel"] = np.select([r.TIPOLOGIA_SIGLA.str.startswith("ESCI"), r.TIPOLOGIA_SIGLA == "ESSDIT", r.TIPOLOGIA_SIGLA == "ESSIDT"],
                       ["hospital", "atencion diaria", "sala"], "otro")
r = r[r.nivel != "otro"]
r["codloc"] = pd.to_numeric(r.LOCALIDAD_ID.str[:8], errors="coerce")
r["dpto"] = PROV * 1000 + pd.to_numeric(r.DEPARTAMENTO_ID, errors="coerce")
r = r.join(L, on="codloc")
sin = r.x.isna()
# localidad que no esta en el censo como tal: centro de la cabecera del departamento
cab = dep.codloc_cabecera
r.loc[sin, "x"] = r.loc[sin, "dpto"].map(cab).map(L.x); r.loc[sin, "y"] = r.loc[sin, "dpto"].map(cab).map(L.y)
r[["ESTABLECIMIENTO_NOMBRE", "LOCALIDAD_NOMBRE", "DEPARTAMENTO_NOMBRE", "TIPOLOGIA_SIGLA", "ORIGEN_FINANCIAMIENTO", "nivel", "x", "y"]].to_csv(
    os.path.join(OUT, "salud_establecimientos_ubicados.csv"), index=False)
print("establecimientos publicos:", r.nivel.value_counts().to_dict(), "| ubicados en la cabecera por falta de localidad:", int(sin.sum()))

# poblacion en construcciones
c = pd.read_csv(CONS); c = c[c.m2.between(20, 600)]
c = gpd.GeoDataFrame(c, geometry=gpd.points_from_xy(c.lon, c.lat), crs=4326).to_crs(22185)
c = gpd.sjoin(c, rad[["radio", "pob", "geometry"]], predicate="within").drop(columns="index_right")
c["w"] = c.pob / c.groupby("radio").radio.transform("size")
c["dpto"] = c.radio // 10000
xy = np.c_[c.geometry.x, c.geometry.y]
NIV = {"hospital": ["hospital"], "atencion diaria": ["hospital", "atencion diaria"], "sala": ["hospital", "atencion diaria", "sala"]}
for k, niveles in NIV.items():
    e = r[r.nivel.isin(niveles) & r.x.notna()]
    c[f"km_{k}"] = cKDTree(e[["x", "y"]].to_numpy()).query(xy)[0] / 1000
filas = {}
for d, g in list(c.groupby("dpto")) + [(PROV, c)]:
    f = {"poblacion": g.w.sum()}
    for k in NIV:
        for km in (5, 10, 20):
            f[f"% a mas de {km} km de {k}"] = 100 * g.w[g[f"km_{k}"] > km].sum() / g.w.sum()
        f[f"distancia media a {k} (km)"] = np.average(g[f"km_{k}"], weights=g.w)
    filas["Provincia" if d == PROV else dep.departamento.get(d, d)] = f
T = pd.DataFrame(filas).T.round(1)
T.to_csv(os.path.join(OUT, "Salud_acceso_departamentos.csv"))
pd.set_option("display.width", 250)
print(T[["poblacion", "% a mas de 10 km de hospital", "% a mas de 20 km de hospital", "% a mas de 10 km de atencion diaria",
         "% a mas de 5 km de sala", "% a mas de 10 km de sala"]].to_string())
