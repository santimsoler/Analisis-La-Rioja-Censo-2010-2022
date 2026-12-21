# -*- coding: utf-8 -*-
"""Departamento a procesar. Se elige con la variable de entorno MUNICIPIO (clave del departamento: su nombre sin
tildes ni espacios, por ejemplo "capital", "chilecito", "generalfelipevarela").

Los departamentos se cargan solos de data/provincias/<prov>/departamentos.csv (departamentos_provincia.py).
"provincia" es toda la provincia como un unico "departamento" (atlas provincial por radio).
Los microdatos de los censos (data/censo_raw/) son nacionales y sirven para todas las provincias.
"""
import os, sys, csv, glob, unicodedata
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from provincia import PROV, NOMBRE_PROV

_slug = lambda s: unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower().replace(" ", "")
_raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MUNICIPIOS = {}
_f = os.path.join(_raiz, "data", "provincias", str(PROV), "departamentos.csv")
if os.path.exists(_f):
    for _r in csv.DictReader(open(_f, encoding="utf-8")):
        MUNICIPIOS[_slug(_r["departamento"])] = {
            "nombre": _r["departamento"], "cabecera": _r["cabecera"], "provincia": NOMBRE_PROV,
            "prov": int(float(_r["dpto"])) // 1000, "dpto": int(float(_r["dpto"])),
            "localidad": int(float(_r["codloc_cabecera"])),
            "centro": (float(_r["lon_centro"]), float(_r["lat_centro"])),
            "municipios_2010": [int(x) for x in _r.get("municipios", "").split(";") if x]}
# toda la provincia como un "departamento" (solo paginas de escala departamento): atlas provincial por radio
MUNICIPIOS["provincia"] = {"nombre": f"Provincia de {NOMBRE_PROV}", "provincia": NOMBRE_PROV, "prov": PROV, "dpto": PROV,
                           "centro": (0.0, 0.0), "provincia_entera": True}
MUNICIPIO = os.environ.get("MUNICIPIO", "capital")
M = MUNICIPIOS.get(MUNICIPIO, {"nombre": MUNICIPIO, "prov": PROV, "dpto": PROV, "centro": (0.0, 0.0)})
DATA = os.path.join("data", MUNICIPIO)      # insumos propios del departamento
SAL = os.path.join("salidas", MUNICIPIO)    # resultados del departamento
os.makedirs(SAL, exist_ok=True)
# bases nacionales del censo (replica_wisconsin.py: radios{anio}.csv y nbi_hogar{anio}.parquet de todo el pais)
NAC = os.environ.get("NAC", os.path.join("salidas", "nacional"))
