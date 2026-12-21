# -*- coding: utf-8 -*-
"""Segregacion residencial de la pobreza estructural en cada area urbana, 2010 y 2022.

Para cada area urbana (areas.py) y censo:
- Indice de disimilitud de Duncan entre hogares con NBI y sin NBI: que porcentaje de los hogares con NBI tendria
  que mudarse de radio para que todos los radios tuvieran la misma proporcion. 0 = mezcla perfecta, 100 = separacion total.
- I de Moran global del % de hogares con NBI (vecindad por contigüidad tipo reina): cuanto se agrupan los radios
  parecidos. Positivo y significativo = la pobreza forma manchas, no puntos sueltos.
- LISA (Moran local): radios "alto-alto" (bolsones: radio con NBI alto rodeado de radios con NBI alto) y "bajo-bajo",
  con p < 0,05 (999 permutaciones), y que parte de los hogares con NBI de la ciudad vive en los bolsones.
Los radios 2010 del area son los que caen dentro de la mancha de los radios 2022 (areas.mascara).

Uso: python src/segregacion.py
Salidas: salidas/provincias/<prov>/Segregacion_areas_urbanas_2010_2022.csv
         atlas/provincias/<prov>/Segregacion_areas_urbanas_{NOMBRE_PROV.replace(' ', '_')}.pdf (tabla y mapas de bolsones 2010 y 2022)
         atlas/<departamento>/Segregacion_<Departamento>.pdf
"""
import sys as _s, os as _o; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__)))
from provincia import PROV, EPSG, CRS, NOMBRE_PROV
import os, sys, textwrap, warnings
import numpy as np
import pandas as pd
import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from matplotlib.backends.backend_pdf import PdfPages
from libpysal.weights import Queen
from esda.moran import Moran, Moran_Local
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import areas
from config import MUNICIPIOS
warnings.filterwarnings("ignore")

CRS = CRS
CART = f"data/provincias/{PROV}/cartografia"
R10 = pd.read_csv(f"salidas/provincias/{PROV}/radios2010_completo.csv")[["radio", "hogares", "h_nbi"]]
R22 = pd.read_csv("salidas/nacional/radios2022.csv")
R22 = R22[R22.prov == PROV][["radio", "hogares", "h_nbi"]]
G10 = gpd.read_file(f"{CART}/radios2010_prov.shp").to_crs(CRS)
G10["radio"] = pd.to_numeric(G10.COD_2010, errors="coerce")
G22 = gpd.read_file(f"{CART}/radios2022_prov.shp").to_crs(CRS)
G22["radio"] = pd.to_numeric(G22.LINK, errors="coerce")
G10 = G10.merge(R10, on="radio")
G22 = G22.merge(R22, on="radio")
AU = areas.tabla()
AU = AU[AU.mapa].sort_values(["dpto", "pob"], ascending=[True, False])
NOMDPTO = {v["dpto"]: (k, v["nombre"]) for k, v in MUNICIPIOS.items() if not v.get("provincia_entera") and v.get("prov") == PROV}
np.random.seed(12345)


def medir(g):
    g = g[g.hogares > 0].copy()
    g["nbi"] = 100 * g.h_nbi / g.hogares
    out = dict(radios=len(g), hogares=g.hogares.sum(), pct_nbi=100 * g.h_nbi.sum() / g.hogares.sum())
    a, b = g.h_nbi, g.hogares - g.h_nbi
    out["disimilitud"] = 50 * np.abs(a / a.sum() - b / b.sum()).sum() if a.sum() > 0 else np.nan
    g["lisa"] = "sin dato"
    if len(g) >= 8:
        w = Queen.from_dataframe(g.reset_index(drop=True), use_index=False, silence_warnings=True)
        w.transform = "r"
        y = g.nbi.to_numpy()
        mi = Moran(y, w, permutations=999)
        out["moran_I"], out["moran_p"] = mi.I, mi.p_sim
        ml = Moran_Local(y, w, permutations=999, seed=12345)
        sig = ml.p_sim < 0.05
        lab = np.where(~sig, "no significativo", np.select([ml.q == 1, ml.q == 3, ml.q == 2, ml.q == 4],
                       ["alto-alto (bolson)", "bajo-bajo", "bajo rodeado de alto", "alto rodeado de bajo"], "no significativo"))
        g["lisa"] = lab
        hh = g.lisa == "alto-alto (bolson)"
        out["radios_bolson"] = int(hh.sum())
        out["pct_nbi_en_bolsones"] = 100 * g.h_nbi[hh].sum() / g.h_nbi.sum() if g.h_nbi.sum() else np.nan
        out["nbi_en_bolsones"] = 100 * g.h_nbi[hh].sum() / g.hogares[hh].sum() if hh.any() else np.nan
    return out, g


COL = {"alto-alto (bolson)": "#b2182b", "bajo-bajo": "#2166ac", "bajo rodeado de alto": "#92c5de",
       "alto rodeado de bajo": "#f4a582", "no significativo": "#eeeeee", "sin dato": "#ffffff"}
filas, mapas = [], {}
for _, a in AU.iterrows():
    areas.AREA = int(a.codloc)
    areas.radios_2022.cache_clear(); areas.poligono.cache_clear()
    for anio, G in [(2010, G10), (2022, G22)]:
        g = G[areas.mascara(G, anio)]
        if g.empty:
            continue
        r, gg = medir(g)
        filas.append(dict(dpto=a.dpto, municipio=a.municipio, localidad=a.localidad, codloc=a.codloc, anio=anio, **r))
        mapas[(a.codloc, anio)] = gg
T = pd.DataFrame(filas)
T.round(3).to_csv(f"salidas/provincias/{PROV}/Segregacion_areas_urbanas_2010_2022.csv", index=False)
W = T.pivot_table(index=["dpto", "localidad"], columns="anio",
                  values=["pct_nbi", "disimilitud", "moran_I", "pct_nbi_en_bolsones"], sort=False)
print(W.round(1).to_string())


def tabla_pagina(pdf, t, titulo):
    fig = plt.figure(figsize=(8.27, 11.69))
    fig.text(0.05, 0.955, titulo, fontsize=14, weight="bold")
    expl = ("Disimilitud: % de los hogares con NBI que tendria que cambiar de radio para que todos los radios de la ciudad "
            "tuvieran la misma proporcion (0 = mezcla total, 100 = separacion total). Moran: agrupamiento espacial del % de "
            "hogares con NBI (0 = al azar; * = significativo al 5%). Bolsones: radios con NBI alto rodeados de radios con NBI "
            "alto (LISA, p < 0,05); columna: % de los hogares con NBI de la ciudad que vive en ellos.")
    fig.text(0.05, 0.935, "\n".join(textwrap.wrap(expl, 140)), fontsize=7, color="#444", va="top")
    cols = ["Area urbana", "NBI %\n2010", "NBI %\n2022", "Disimil.\n2010", "Disimil.\n2022", "Moran\n2010", "Moran\n2022",
            "NBI en\nbolsones %\n2010", "NBI en\nbolsones %\n2022"]
    f = lambda v: "-" if pd.isna(v) else f"{v:.1f}".replace(".", ",")
    fm = lambda v, p: "-" if pd.isna(v) else f"{v:.2f}".replace(".", ",") + ("*" if p < 0.05 else "")
    celdas = []
    for loc, s in t.groupby("localidad", sort=False):
        x = {r.anio: r for r in s.itertuples()}
        g = lambda an, c: getattr(x[an], c) if an in x else np.nan
        celdas.append([loc, f(g(2010, "pct_nbi")), f(g(2022, "pct_nbi")), f(g(2010, "disimilitud")), f(g(2022, "disimilitud")),
                       fm(g(2010, "moran_I"), g(2010, "moran_p")), fm(g(2022, "moran_I"), g(2022, "moran_p")),
                       f(g(2010, "pct_nbi_en_bolsones")), f(g(2022, "pct_nbi_en_bolsones"))])
    ax = fig.add_axes([0.04, 0.04, 0.92, 0.84]); ax.set_axis_off()
    tb = ax.table(cellText=celdas, colLabels=cols, loc="upper center", cellLoc="center", colWidths=[0.24] + [0.095] * 8)
    tb.auto_set_font_size(False); tb.set_fontsize(7); tb.scale(1, 1.2)
    for (i, j), c in tb.get_celld().items():
        c.set_linewidth(0.3)
        if i == 0:
            c.set_height(c.get_height() * 2.6); c.set_facecolor("#e8eef5"); c.set_text_props(weight="bold")
        if j == 0 and i > 0:
            c.get_text().set_ha("left")
    pdf.savefig(fig); plt.close(fig)


def mapas_pagina(pdf, a):
    fig, axs = plt.subplots(1, 2, figsize=(11.69, 8.27))
    caja = None
    for ax, anio in zip(axs, [2010, 2022]):
        g = mapas.get((a.codloc, anio))
        ax.set_axis_off()
        if g is None:
            continue
        g.plot(ax=ax, color=g.lisa.map(COL), edgecolor="#777", linewidth=0.25)
        r = T[(T.codloc == a.codloc) & (T.anio == anio)].iloc[0]
        ax.set_title(f"{anio}: NBI {r.pct_nbi:.1f}% - disimilitud {r.disimilitud:.1f} - Moran "
                     f"{r.get('moran_I', np.nan):.2f}".replace(".", ","), fontsize=9.5)
        caja = caja if caja is not None else g.total_bounds
        if anio == 2022:
            x0, y0, x1, y1 = g[g.geometry.area < 3e6].total_bounds if (g.geometry.area < 3e6).any() else g.total_bounds
            caja = (x0, y0, x1, y1)
    for ax in axs:
        if caja is not None:
            pad = 300
            ax.set_xlim(caja[0] - pad, caja[2] + pad); ax.set_ylim(caja[1] - pad, caja[3] + pad); ax.set_aspect("equal")
    fig.suptitle(f"{a.localidad}: bolsones de hogares con NBI (Moran local)", fontsize=14, weight="bold", x=0.05, ha="left")
    fig.legend(handles=[Patch(color=c, label=l) for l, c in COL.items() if l != "sin dato"], loc="lower center", ncol=5, bbox_to_anchor=(0.5, 0.05),
               fontsize=8, frameon=False)
    fig.text(0.05, 0.02, "Radios 2010 y 2022 (los limites cambian entre censos). Significativo con p < 0,05, 999 permutaciones. "
             "Fuente: elaboracion propia con los censos 2010 y 2022 (INDEC).", fontsize=6.5, color="#555")
    pdf.savefig(fig); plt.close(fig)


with PdfPages(f"atlas/provincias/{PROV}/Segregacion_areas_urbanas_{NOMBRE_PROV.replace(' ', '_')}.pdf") as todo:
    for i in range(0, T.localidad.nunique(), 40):
        locs = list(dict.fromkeys(T.localidad))[i:i + 40]
        tabla_pagina(todo, T[T.localidad.isin(locs)], f"Segregacion de la pobreza estructural en las areas urbanas de {NOMBRE_PROV}")
    for _, a in AU.iterrows():
        mapas_pagina(todo, a)
for d, grupo in AU.groupby("dpto"):
    slug, nom = NOMDPTO[d]
    with PdfPages(f"atlas/{slug}/Segregacion_{nom.replace(' ', '_')}.pdf") as pdf:
        tabla_pagina(pdf, T[T.dpto == d], f"Segregacion de la pobreza estructural - Departamento {nom}")
        for _, a in grupo.iterrows():
            mapas_pagina(pdf, a)
print("listo")
