# -*- coding: utf-8 -*-
"""Atlas provincial por departamento: indicadores del estudio de Wisconsin en 2010 y 2022 y su cambio, e indicadores
sociales del censo 2022. Una pagina por indicador.

Insumos: salidas/provincias/<prov>/Wisconsin_departamentos_{2010,2022}.csv (resumen_provincia.py),
Social_departamentos_2022.csv (social_provincia.py) y data/provincias/<prov>/cartografia/radios2022_*.shp.
Uso: PROV=18 python src/atlas_provincial.py
Salida: atlas/provincias/<prov>/Atlas_<provincia>_por_departamento.pdf y Indicadores_<provincia>_por_departamento.xlsx
"""
import sys as _s, os as _o; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__)))
from provincia import PROV, EPSG, CRS, NOMBRE_PROV
import os, glob, textwrap
import numpy as np, pandas as pd, geopandas as gpd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patheffects as pe
from matplotlib.backends.backend_pdf import PdfPages


NOMPROV = NOMBRE_PROV
S = os.path.join("salidas", "provincias", str(PROV))
A = os.path.join("atlas", "provincias", str(PROV)); os.makedirs(A, exist_ok=True)
dep = pd.read_csv(f"data/provincias/{PROV}/departamentos.csv")
W = {a: pd.read_csv(f"{S}/Wisconsin_departamentos_{a}.csv", index_col=0).T for a in (2010, 2022)}
SO = pd.read_csv(f"{S}/Social_departamentos_2022.csv", index_col=0)

rad = gpd.read_file(glob.glob(f"data/provincias/{PROV}/cartografia/radios2022_*.shp")[0])
rad["dpto"] = pd.to_numeric(rad.LINK, errors="coerce") // 10000
G = rad.dissolve("dpto").reset_index()[["dpto", "geometry"]].to_crs(EPSG).merge(dep[["dpto", "departamento", "cabecera"]], on="dpto")
G["geometry"] = G.geometry.simplify(150)

COMP = ["% poblacion 0 a 14 anos", "% poblacion 65 anos y mas", "Hogares con NBI", "  hacinamiento critico",
        "  vivienda inadecuada", "  condiciones sanitarias inadecuadas", "  capacidad de subsistencia",
        "% 20-29 con secundario completo o mas", "Tasa de desocupacion", "Tasa de empleo",
        "% inactivos 18 a 64", "% inactivos mujeres 18 a 64", "% inactivos 25 a 54 (Wisconsin)",
        "Agua de red publica", "Desague a red publica (cloaca) [hogares con inodoro]", "Hogares con computadora",
        "Conexiones: insuficiente", "Personas por vivienda"]
COMP = [c for c in COMP if c in W[2010] and c in W[2022]]
fmt = lambda x: "" if pd.isna(x) else f"{x:,.1f}".replace(",", "X").replace(".", ",").replace("X", ".")
FUENTE = ("Elaboracion propia con microdatos INDEC: censo 2010 (cuestionario ampliado; muestra expandida en Capital y Goya) "
          "y censo 2022 (completo). Cartografia: INDEC/CONICET.")


def panel(ax, v, cmap, vmin, vmax, tit):
    g = G.assign(_v=G.departamento.map(v))
    g.plot(column="_v", cmap=cmap, vmin=vmin, vmax=vmax, edgecolor="black", linewidth=0.5, ax=ax,
           missing_kwds={"color": "#dddddd"})
    for _, r in g.iterrows():
        q = r.geometry.representative_point()
        ax.text(q.x, q.y, fmt(r._v), fontsize=6.5, ha="center", va="center",
                path_effects=[pe.withStroke(linewidth=2, foreground="white")])
    ax.set_title(tit, fontsize=11, fontweight="bold"); ax.set_axis_off()
    sm = plt.cm.ScalarMappable(cmap=cmap, norm=plt.Normalize(vmin, vmax))
    plt.colorbar(sm, ax=ax, shrink=0.45, pad=0.01)


with PdfPages(os.path.join(A, f"Atlas_{NOMPROV}_por_departamento.pdf")) as pdf:
    # portada: mapa de referencia con nombres
    fig, ax = plt.subplots(figsize=(11.7, 8.3))
    G.plot(ax=ax, color="#f2efe6", edgecolor="black", linewidth=0.6)
    for _, r in G.iterrows():
        q = r.geometry.representative_point()
        ax.text(q.x, q.y, f"{r.departamento}\n({r.cabecera})", fontsize=6.5, ha="center", va="center")
    ax.set_axis_off(); ax.set_title(f"{NOMPROV}: departamentos y su cabecera", fontsize=14, fontweight="bold")
    pdf.savefig(fig); plt.close(fig)
    for ind in COMP:
        v10, v22 = W[2010][ind], W[2022][ind]
        lo, hi = np.nanpercentile(pd.concat([v10, v22]).drop("Provincia", errors="ignore"), [2, 98])
        d = (v22 - v10).drop("Provincia", errors="ignore"); m = np.nanmax(np.abs(d)) or 1
        fig, ax = plt.subplots(1, 3, figsize=(16.5, 6.6))
        panel(ax[0], v10, "YlOrRd", lo, hi, f"2010 (provincia: {fmt(v10.get('Provincia'))})")
        panel(ax[1], v22, "YlOrRd", lo, hi, f"2022 (provincia: {fmt(v22.get('Provincia'))})")
        panel(ax[2], d, "RdBu_r", -m, m, "Cambio 2010-2022 (puntos)")
        fig.suptitle(textwrap.fill(f"{NOMPROV} por departamento: {ind.strip()}" + (" (hogares con NBI por este motivo, %)" if ind.startswith("  ") else ""), 110), fontsize=13, fontweight="bold")
        fig.text(0.01, 0.01, FUENTE, fontsize=6.5, color="#444")
        fig.tight_layout(rect=(0, 0.03, 1, 0.94)); pdf.savefig(fig); plt.close(fig)
    for ind in [c for c in SO.columns if c != "Poblacion"]:
        v = SO[ind]
        lo, hi = np.nanpercentile(v.drop("Provincia", errors="ignore"), [2, 98])
        fig, ax = plt.subplots(figsize=(11.7, 8.3))
        panel(ax, v, "YlOrRd", lo, hi, f"Censo 2022 (provincia: {fmt(v.get('Provincia'))})")
        fig.suptitle(textwrap.fill(f"{NOMPROV} por departamento: {ind}", 100), fontsize=13, fontweight="bold")
        fig.text(0.01, 0.01, FUENTE, fontsize=6.5, color="#444")
        pdf.savefig(fig); plt.close(fig)
    MI = os.path.join(S, "Migracion_departamentos_2010_2022.csv")
    if os.path.exists(MI):
        MI = pd.read_csv(MI, index_col=0)
        for ind, cm in [("2010: saldo cada 100 hab (sobre poblacion 2022)", "RdBu"), ("2010: salida cada 100 hab (5 anos, sobre poblacion 2022)", "YlOrRd"),
                        ("2022: llegada cada 100 hab (5 anos)", "YlGnBu")]:
            v = MI[ind]; m = np.nanmax(np.abs(v)) if cm == "RdBu" else None
            fig, ax = plt.subplots(figsize=(11.7, 8.3))
            panel(ax, v, cm, -m if m else np.nanmin(v), m if m else np.nanmax(v), "Migracion (personas cada 100 habitantes)")
            fig.suptitle(f"{NOMPROV} por departamento: {ind}", fontsize=13, fontweight="bold")
            fig.text(0.01, 0.01, "2010: donde vivia hace 5 anos (cuestionario ampliado). 2022: donde vivia hace 5 anos (solo provincia de origen).",
                     fontsize=6.5, color="#444")
            pdf.savefig(fig); plt.close(fig)
    ES = os.path.join(S, "Escuelas_acceso_departamentos.csv")
    if os.path.exists(ES):
        ES = pd.read_csv(ES, index_col=0)
        for ind in ["% 13-17 a mas de 5 km de una secundaria", "% 13-17 a mas de 10 km de una secundaria",
                    "% 6-12 a mas de 2 km de una primaria", "% 13-17 que no asiste"]:
            v = ES[ind]
            fig, ax = plt.subplots(figsize=(11.7, 8.3))
            panel(ax, v, "Purples", 0, np.nanmax(v.drop("Provincia", errors="ignore")), f"Escuelas (provincia: {fmt(v.get('Provincia'))})")
            fig.suptitle(f"{NOMPROV} por departamento: {ind}", fontsize=13, fontweight="bold")
            fig.text(0.01, 0.01, "Escuelas: Georef y padron oficial 2026 (educacion comun). Distancia por calles y caminos (OpenStreetMap) "
                     "desde cada construccion (Overture). Chicos: censo 2022.", fontsize=6.5, color="#444")
            pdf.savefig(fig); plt.close(fig)
    SA = os.path.join(S, "Salud_acceso_departamentos.csv")
    if os.path.exists(SA):
        SA = pd.read_csv(SA, index_col=0)
        for ind in ["% a mas de 10 km de hospital", "% a mas de 20 km de hospital", "% a mas de 10 km de atencion diaria",
                    "% a mas de 5 km de sala"]:
            v = SA[ind]
            fig, ax = plt.subplots(figsize=(11.7, 8.3))
            panel(ax, v, "Reds", 0, np.nanmax(v.drop("Provincia", errors="ignore")), f"Salud publica (provincia: {fmt(v.get('Provincia'))})")
            fig.suptitle(f"{NOMPROV} por departamento: poblacion {ind[2:]} publico", fontsize=13, fontweight="bold")
            fig.text(0.01, 0.01, "REFES (solo establecimientos publicos), ubicados en su localidad; poblacion 2022 repartida en las construcciones "
                     "de Overture; distancia en linea recta.", fontsize=6.5, color="#444")
            pdf.savefig(fig); plt.close(fig)

with pd.ExcelWriter(os.path.join(A, f"Indicadores_{NOMPROV}_por_departamento.xlsx")) as x:
    W[2010].T.to_excel(x, sheet_name="Wisconsin 2010"); W[2022].T.to_excel(x, sheet_name="Wisconsin 2022")
    (W[2022] - W[2010]).T.round(2).to_excel(x, sheet_name="Cambio 2010-2022")
    SO.to_excel(x, sheet_name="Social 2022")
    if os.path.exists(os.path.join(S, "Escuelas_acceso_departamentos.csv")):
        pd.read_csv(os.path.join(S, "Escuelas_acceso_departamentos.csv"), index_col=0).to_excel(x, sheet_name="Escuelas")
        pd.read_csv(os.path.join(S, "Escuelas_distancia_asistencia_provincia.csv")).to_excel(x, sheet_name="Escuelas por distancia", index=False)
    if os.path.exists(os.path.join(S, "Salud_acceso_departamentos.csv")):
        pd.read_csv(os.path.join(S, "Salud_acceso_departamentos.csv"), index_col=0).to_excel(x, sheet_name="Salud publica")
    if os.path.exists(os.path.join(S, "Migracion_departamentos_2010_2022.csv")):
        pd.read_csv(os.path.join(S, "Migracion_departamentos_2010_2022.csv"), index_col=0).to_excel(x, sheet_name="Migracion")
    p = os.path.join(S, "Social_departamentos_cabecera_resto_2022.csv")
    if os.path.exists(p):
        pd.read_csv(p).to_excel(x, sheet_name="Social 2022 cabecera y resto", index=False)
print("atlas provincial:", len(COMP), "indicadores comparados +", SO.shape[1] - 1, "sociales")
