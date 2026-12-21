# -*- coding: utf-8 -*-
"""Reparte la descarga de OpenStreetMap de la provincia (colab/corrientes_2_osm_colab.py -> corrientes_osm.zip)
en las carpetas data/<departamento>/osm/ con los mismos archivos que usa capas_osm.py para Goya:
osm_calles_ciudad (red vial dentro del recuadro de la cabecera), osm_rutas_dpto (rutas principales del departamento),
osm_agua_dpto, osm_lugares_dpto, osm_referencias_ciudad y osm_red_vial (todo el departamento, para distancias).
Uso: PROV=18 python src/osm_provincia.py <corrientes_osm.zip o carpeta descomprimida>
"""
import sys as _s, os as _o; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__)))
from provincia import PROV, EPSG, CRS, NOMBRE_PROV
import os, sys, json, zipfile, io
import pandas as pd
from config import MUNICIPIOS

# PROV viene de provincia.py
ORIG = sys.argv[1]
dep = pd.read_csv(f"data/provincias/{PROV}/departamentos.csv").set_index("dpto")
RUTAS = {"motorway", "trunk", "primary", "secondary", "tertiary", "motorway_link", "trunk_link", "primary_link"}


def abrir(rel):
    if os.path.isdir(ORIG):
        p = os.path.join(ORIG, rel)
        return json.load(open(p)) if os.path.exists(p) else None
    z = zipfile.ZipFile(ORIG)
    return json.load(z.open(rel)) if rel in z.namelist() else None


def guardar(carpeta, nombre, elementos):
    json.dump({"elements": elementos}, open(os.path.join(carpeta, nombre + ".json"), "w"))


for k, m in MUNICIPIOS.items():
    if m.get("provincia_entera"):
        continue
    if m.get("prov") != PROV or k == "goya":          # Goya ya tiene sus capas
        continue
    d = m["dpto"]; r = dep.loc[d]
    out = os.path.join("data", k, "osm"); os.makedirs(out, exist_ok=True)
    red = abrir(f"{d}/osm_red_vial.json")
    if red is None:
        print("falta la red vial de", m["nombre"]); continue
    el = red["elements"]; guardar(out, "osm_red_vial", el)
    w, s, e, n = r.ciudad_W, r.ciudad_S, r.ciudad_E, r.ciudad_N
    dentro = lambda x: any(w <= c["lon"] <= e and s <= c["lat"] <= n for c in x.get("geometry", []))
    guardar(out, "osm_calles_ciudad", [x for x in el if dentro(x)])
    guardar(out, "osm_rutas_dpto", [x for x in el if x.get("tags", {}).get("highway") in RUTAS])
    for nom in ("osm_agua_dpto", "osm_lugares_dpto", "osm_referencias_ciudad"):
        j = abrir(f"{d}/{nom}.json")
        guardar(out, nom, j["elements"] if j else [])
    print(f"{m['nombre']:22s} red vial {len(el):6d} | ciudad {sum(dentro(x) for x in el):5d}")
for nom in ("osm_salud_provincia", "osm_escuelas_provincia"):
    j = abrir(f"{nom}.json")
    if j:
        os.makedirs(f"data/provincias/{PROV}/osm", exist_ok=True)
        json.dump(j, open(f"data/provincias/{PROV}/osm/{nom}.json", "w"))
