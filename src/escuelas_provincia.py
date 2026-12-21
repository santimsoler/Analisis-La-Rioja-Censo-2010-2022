# -*- coding: utf-8 -*-
"""Resumen provincial de la distancia a la escuela: junta accesibilidad_escolar_resumen.csv de cada departamento
(accesibilidad_escolar.py corrido con MUNICIPIO=<departamento>).
Uso: PROV=18 python src/escuelas_provincia.py
Salidas: salidas/provincias/<prov>/Escuelas_acceso_departamentos.csv y Escuelas_distancia_asistencia_provincia.csv
"""
import sys as _s, os as _o; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__)))
from provincia import PROV, EPSG, CRS, NOMBRE_PROV
import os
import numpy as np, pandas as pd
from config import MUNICIPIOS

# PROV viene de provincia.py
OUT = os.path.join("salidas", "provincias", str(PROV))
filas, todos = {}, []
for k, m in MUNICIPIOS.items():
    if m.get("provincia_entera"):
        continue
    f = os.path.join("salidas", k, "accesibilidad_escolar_resumen.csv")
    if m.get("prov") != PROV or not os.path.exists(f):
        continue
    r = pd.read_csv(f); todos.append(r)
    g = {n: d.set_index("tr") for n, d in r.groupby("nivel")}
    lejos = lambda n, tr: g[n].loc[[t for t in g[n].index if t in tr], "chicos"].sum() / g[n].chicos.sum() * 100
    filas[m["nombre"]] = {
        "chicos 6-12": g["primario"].chicos.sum(), "chicos 13-17": g["secundario"].chicos.sum(),
        "% 6-12 a mas de 2 km de una primaria": lejos("primario", ["2-5 km", "5-10 km", "mas de 10 km"]),
        "% 13-17 a mas de 5 km de una secundaria": lejos("secundario", ["5-10 km", "mas de 10 km"]),
        "% 13-17 a mas de 10 km de una secundaria": lejos("secundario", ["mas de 10 km"]),
        "% 13-17 que no asiste": 100 * g["secundario"].no_asisten.sum() / g["secundario"].chicos.sum(),
    }
T = pd.DataFrame(filas).T
A = pd.concat(todos)
P = A.groupby(["nivel", "tr"], sort=False)[["chicos", "no_asisten"]].sum()
P["% de los chicos"] = 100 * P.chicos / P.groupby(level=0).chicos.transform("sum")
P["% no asiste"] = 100 * P.no_asisten / P.chicos
s = P.loc["secundario"]
T.loc["Provincia"] = {"chicos 6-12": P.loc["primario"].chicos.sum(), "chicos 13-17": s.chicos.sum(),
                      "% 6-12 a mas de 2 km de una primaria": P.loc["primario"].loc[["2-5 km", "5-10 km", "mas de 10 km"], "% de los chicos"].sum(),
                      "% 13-17 a mas de 5 km de una secundaria": s.loc[["5-10 km", "mas de 10 km"], "% de los chicos"].sum(),
                      "% 13-17 a mas de 10 km de una secundaria": s.loc["mas de 10 km", "% de los chicos"],
                      "% 13-17 que no asiste": 100 * s.no_asisten.sum() / s.chicos.sum()}
T = T.round(1).sort_index()
T.to_csv(os.path.join(OUT, "Escuelas_acceso_departamentos.csv"))
P.round(1).to_csv(os.path.join(OUT, "Escuelas_distancia_asistencia_provincia.csv"))
pd.set_option("display.width", 250)
print(T.to_string()); print("\nProvincia, por distancia:\n", P.round(1).to_string())
