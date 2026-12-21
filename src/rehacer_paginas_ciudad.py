# -*- coding: utf-8 -*-
"""Rehace solo las paginas de las areas urbanas de los atlas ya armados (por ejemplo, despues de cambiar las calles y
referencias del fondo) y conserva las paginas del departamento entero.
Uso: MUNICIPIO=<departamento> python src/rehacer_paginas_ciudad.py [atlas ...]
     atlas: mejorado2010 nuevo2022 comparable2022 comparados social escolar (por defecto, todos)
"""
import os, sys, subprocess, tempfile
import pikepdf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import atlas_departamento as AD
import areas

k = os.environ["MUNICIPIO"]
TMP = tempfile.mkdtemp()
lista = areas.areas_del_departamento(AD.M["dpto"])
for a in sys.argv[1:] or list(AD.ATLAS):
    args, extra, nombre = AD.ATLAS[a]
    viejo = os.path.join("atlas", k, nombre)
    if not os.path.exists(viejo) or lista.empty:
        continue
    pv = pikepdf.open(viejo)
    corte = len(pv.pages)
    for i in range(len(pv.pages)):
        t = subprocess.run(["pdftotext", "-f", str(i + 1), "-l", str(i + 1), viejo, "-"], capture_output=True, text=True).stdout
        if "area urbana" in t.lower():
            corte = i; break
    nuevo = pikepdf.new()
    nuevo.pages.extend(pv.pages[:corte])
    for cod in lista.codloc:
        pdf = os.path.join(TMP, f"{a}_{cod}.pdf")
        env = dict(os.environ, RASTER_DPTO="1", SIMPLIFICAR="10", **extra, ESCALAS="ciudad", AREA=str(int(cod)))
        r = subprocess.run([sys.executable] + [x.replace("{pdf}", pdf) for x in args], env=env, capture_output=True, text=True)
        hecho = AD.SALIDA_FIJA.get(a, pdf)
        if r.returncode != 0 or not os.path.exists(hecho):
            print(f"  {a} {cod}: ERROR\n", r.stderr[-600:]); continue
        if a in AD.SALIDA_FIJA:
            os.replace(hecho, pdf)
        nuevo.pages.extend(pikepdf.open(pdf).pages)
    salida = os.path.join(TMP, nombre); nuevo.save(salida); pv.close()
    os.replace(salida, viejo)
    print(f"  {nombre}: {corte} paginas del departamento + {len(nuevo.pages) - corte} de ciudad", flush=True)
