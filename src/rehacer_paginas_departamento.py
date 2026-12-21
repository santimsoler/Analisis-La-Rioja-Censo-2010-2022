# -*- coding: utf-8 -*-
"""Rehace solo las paginas del departamento entero de los atlas ya armados (despues de cambiar como se mapea la zona
rural) y conserva las paginas de las areas urbanas. Busca la primera pagina de ciudad ("area urbana" en el titulo) y
reemplaza todo lo anterior por las paginas nuevas.

Uso: MUNICIPIO=<departamento> python src/rehacer_paginas_departamento.py [atlas ...]
     atlas: mejorado2010 nuevo2022 comparable2022 comparados (por defecto, los cuatro)
"""
import os, sys, subprocess, tempfile
import pikepdf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import atlas_departamento as AD   # reutiliza la definicion de los atlas (no corre nada al importarse)

k = os.environ["MUNICIPIO"]
TMP = tempfile.mkdtemp()
for a in sys.argv[1:] or ["mejorado2010", "nuevo2022", "comparable2022", "comparados"]:
    args, extra, nombre = AD.ATLAS[a]
    viejo = os.path.join("atlas", k, nombre)
    if not os.path.exists(viejo):
        print("  falta", viejo); continue
    pv = pikepdf.open(viejo)
    corte = None
    for i in range(len(pv.pages)):
        t = subprocess.run(["pdftotext", "-f", str(i + 1), "-l", str(i + 1), viejo, "-"], capture_output=True, text=True).stdout
        if "area urbana" in t.lower():
            corte = i; break
    if corte is None:
        corte = len(pv.pages)          # sin areas urbanas (Beron de Astrada): todo es departamento
    pdf = os.path.join(TMP, f"{a}_dpto.pdf")
    env = dict(os.environ, RASTER_DPTO="1", SIMPLIFICAR="10", **extra, ESCALAS="departamento")
    env.pop("AREA", None)
    r = subprocess.run([sys.executable] + [x.replace("{pdf}", pdf) for x in args], env=env, capture_output=True, text=True)
    if r.returncode != 0 or not os.path.exists(pdf):
        print(f"  {a}: ERROR\n", r.stderr[-800:]); continue
    comp = os.path.join(TMP, f"{a}_dpto_c.pdf")
    subprocess.run([sys.executable, "src/comprimir_pdf.py", pdf, comp, "65"], capture_output=True)
    nuevo = pikepdf.new()
    nuevo.pages.extend(pikepdf.open(comp if os.path.exists(comp) else pdf).pages)
    nd = len(nuevo.pages)
    nuevo.pages.extend(pv.pages[corte:])
    salida = os.path.join(TMP, nombre)
    nuevo.save(salida)
    pv.close()
    os.replace(salida, viejo)
    print(f"  {nombre}: departamento {corte} -> {nd} paginas; total {len(pikepdf.open(viejo).pages)}, "
          f"{os.path.getsize(viejo) / 1e6:.1f} MB", flush=True)
