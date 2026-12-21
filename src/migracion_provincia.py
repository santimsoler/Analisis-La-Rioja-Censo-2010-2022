# -*- coding: utf-8 -*-
"""Resumen provincial de migracion: junta la hoja Resumen de Migracion_<departamento>_2010_2022.xlsx de cada departamento
(migracion.py corrido con MUNICIPIO=<departamento>) y calcula tasas sobre la poblacion.
Uso: PROV=18 python src/migracion_provincia.py
Salida: salidas/provincias/<prov>/Migracion_departamentos_2010_2022.csv y atlas/provincias/<prov>/ (en el Excel de indicadores)
"""
import sys as _s, os as _o; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__)))
from provincia import PROV, EPSG, CRS, NOMBRE_PROV
import os, glob
import pandas as pd
from config import MUNICIPIOS

# PROV viene de provincia.py
OUT = os.path.join("salidas", "provincias", str(PROV))
filas = {}
for k, m in MUNICIPIOS.items():
    if m.get("provincia_entera"):
        continue
    if m.get("prov") != PROV:
        continue
    f = glob.glob(os.path.join("salidas", k, f"Migracion_{m['nombre']}_2010_2022.xlsx"))
    if not f:
        print("falta", k); continue
    r = pd.read_excel(f[0], sheet_name="Resumen", index_col=0).iloc[:, 0]
    n = m["nombre"]
    g = lambda pat: next((v for i, v in r.items() if pat in str(i)), float("nan"))
    filas[n] = {"dpto": m["dpto"],
                "2010: se fueron (vivian en el dpto en 2005)": g("2010: vivian en"),
                "2010: se fueron a otro dpto de Corrientes": g("2010 - en otro dpto de Corrientes"),
                "2010: se fueron a otra provincia": g("2010 - en otra provincia"),
                "2010: llegaron": g("2010: viven en dpto"),
                "2010: saldo (sin exterior)": g("2010: saldo migratorio"),
                "2022: llegaron (hace 5 anos vivian en otro lugar)": g("2022: viven en dpto"),
                "2022: llegaron de otra provincia": g("2022 - de otra provincia"),
                "2022: llegaron del exterior": g("2022 - de otro pais"),
                "2022: ESTIMADO se fueron a otra provincia": g("2022: ESTIMADO")}
T = pd.DataFrame(filas).T
pob = pd.read_csv(f"data/provincias/{PROV}/departamentos.csv").set_index("dpto").pob_dpto_2022
T["poblacion 2022"] = T.dpto.map(pob)
T["2010: salida cada 100 hab (5 anos, sobre poblacion 2022)"] = 100 * T["2010: se fueron (vivian en el dpto en 2005)"] / T["poblacion 2022"]
T["2010: saldo cada 100 hab (sobre poblacion 2022)"] = 100 * T["2010: saldo (sin exterior)"] / T["poblacion 2022"]
T["2022: llegada cada 100 hab (5 anos)"] = 100 * T["2022: llegaron (hace 5 anos vivian en otro lugar)"] / T["poblacion 2022"]
T = T.drop(columns="dpto").round(1).sort_index()
T.to_csv(os.path.join(OUT, "Migracion_departamentos_2010_2022.csv"))
pd.set_option("display.width", 250)
print(T.to_string())
