# -*- coding: utf-8 -*-
"""Indicadores del estudio de Wisconsin para cada departamento de una provincia y el total provincial, 2010 y 2022.

Insumos: salidas/<municipio>/radios2010.csv y radios2022.csv (replica_wisconsin.py; cubren todo el pais).
2010 es el cuestionario ampliado: completo en localidades de menos de 50.000 habitantes y muestra expandida en las
mayores (en Corrientes, Capital y Goya). 2022 es el censo completo.
Uso: PROV=18 python src/resumen_provincia.py
Salida: salidas/provincias/<prov>/Wisconsin_departamentos_2010_2022.xlsx (una hoja por ano y una de cambios)
"""
import sys as _s, os as _o; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__)))
from provincia import PROV, EPSG, CRS, NOMBRE_PROV
import os
import pandas as pd
import indicadores_wisconsin as iw
from config import SAL, NAC

# PROV viene de provincia.py
OUT = os.path.join("salidas", "provincias", str(PROV)); os.makedirs(OUT, exist_ok=True)
nom = pd.read_csv(f"data/provincias/{PROV}/departamentos.csv").set_index("dpto").departamento
H = {}
for anio in (2010, 2022):
    iw.ANIO = anio
    R = pd.read_csv(f"{NAC}/radios{anio}.csv"); R = R[R.prov == PROV]
    cols = [c for c in R.columns if c not in ("radio", "dpto", "prov")]
    T = pd.DataFrame({nom.get(d, d): iw.tabla(g[cols].sum()) for d, g in R.groupby("dpto")})
    T["Provincia"] = iw.tabla(R[cols].sum())
    H[anio] = T.round(2)
C = (H[2022] - H[2010]).round(2)
with pd.ExcelWriter(os.path.join(OUT, "Wisconsin_departamentos_2010_2022.xlsx")) as x:
    H[2010].to_excel(x, sheet_name="2010"); H[2022].to_excel(x, sheet_name="2022"); C.to_excel(x, sheet_name="cambio 2010-2022 (puntos)")
for a in H:
    H[a].to_csv(os.path.join(OUT, f"Wisconsin_departamentos_{a}.csv"))
pd.set_option("display.width", 250)
print(H[2022].loc[["Poblacion total" if "Poblacion total" in H[2022].index else H[2022].index[0], "% hogares con NBI" if "% hogares con NBI" in H[2022].index else H[2022].index[1]]].T.to_string())
