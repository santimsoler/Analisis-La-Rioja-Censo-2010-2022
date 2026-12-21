# -*- coding: utf-8 -*-
"""Carencias y oferta publica cercana en cada area urbana (2022).

Cruza, radio por radio, los hogares con NBI (INDEC 2022) con la distancia a la oferta publica mas cercana:
- escuela primaria y secundaria: distancia por calles desde cada construccion (accesibilidad_escolar.py);
- centro de salud publico (hospital, CAPS, SAPS, centro de salud, sala, puesto): distancia en linea recta desde
  cada construccion. El REFES no trae coordenadas; dentro de las ciudades se usan los puntos de OpenStreetMap con
  nombre de establecimiento publico (sin clinicas, sanatorios ni consultorios). La tabla compara cuantos hay en el
  REFES para la localidad con cuantos se ubicaron, porque OSM puede no tener todos.
Un radio "con NBI alto" tiene al menos 1,5 veces el NBI de su ciudad y 10% o mas. "Lejos": mas de 1 km de un centro
de salud publico o mas de 1,5 km de una secundaria.

Uso: python src/carencia_oferta.py
Salidas: atlas/<departamento>/Carencias_y_oferta_<Departamento>.pdf
         salidas/provincias/<prov>/Carencias_y_oferta_radios_2022.csv y Carencias_y_oferta_areas_2022.csv
"""
import sys as _s, os as _o; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__)))
from provincia import PROV, EPSG, CRS, NOMBRE_PROV
import os, sys, json, re, unicodedata, warnings
import numpy as np
import pandas as pd
import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from matplotlib.lines import Line2D
from matplotlib.backends.backend_pdf import PdfPages
from shapely.geometry import Point
from scipy.spatial import cKDTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import areas
from config import MUNICIPIOS
warnings.filterwarnings("ignore")

CRS = CRS
norm = lambda s: re.sub(r"[^a-z0-9 ]", "", unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()).strip()

# ---------------------------------------------------------------- centros de salud publicos con coordenadas (OSM)
el = json.load(open(f"data/provincias/{PROV}/osm/osm_salud_provincia.json"))["elements"]
PUB = re.compile(r"\b(caps|saps|hospital|centro de salud|centro de atencion primaria|sala|puesto|unidad sanitaria|cic)\b")
PRIV = re.compile(r"sanatorio|clinica|consultorio|instituto|farmacia|laboratorio|odontolog|privad|medicom|galeno|swiss|osde|iosc|pami|ioscor")
filas = []
for e in el:
    t = e.get("tags", {}); n = norm(t.get("name", ""))
    tipo = t.get("amenity") or t.get("healthcare") or ""
    if tipo in ("pharmacy", "dentist", "laboratory") or not n or PRIV.search(n) or not PUB.search(n):
        continue
    if "lat" in e:
        lon, lat = e["lon"], e["lat"]
    elif "center" in e:
        lon, lat = e["center"]["lon"], e["center"]["lat"]
    elif e.get("geometry"):
        lon = np.mean([c["lon"] for c in e["geometry"]]); lat = np.mean([c["lat"] for c in e["geometry"]])
    else:
        continue
    filas.append((t.get("name"), lon, lat))
SAL = gpd.GeoDataFrame(filas, columns=["nombre", "lon", "lat"], geometry=[Point(x, y) for _, x, y in filas], crs=4326).to_crs(CRS)
SAL = SAL.drop_duplicates("nombre")   # nodo y edificio del mismo establecimiento
# si esta la capa armada por salud_ubicada.py (REFES ubicado por direccion y validado, mas OSM sin repetidos), se usa esa
F_REFES = f"data/provincias/{PROV}/salud/refes_publicos_ubicados.csv"
FUENTE = "OpenStreetMap"
if os.path.exists(F_REFES):
    rf = pd.read_csv(F_REFES).dropna(subset=["lon", "lat"])
    SAL = gpd.GeoDataFrame({"nombre": rf.ESTABLECIMIENTO_NOMBRE}, geometry=gpd.points_from_xy(rf.lon, rf.lat), crs=4326).to_crs(CRS)
    FUENTE = "REFES por direccion y OpenStreetMap"
REFES = pd.read_csv(f"salidas/provincias/{PROV}/salud_establecimientos_ubicados.csv")
print("centros de salud publicos ubicados con OSM:", len(SAL), "| publicos en REFES:", len(REFES))

G22 = gpd.read_file(f"data/provincias/{PROV}/cartografia/radios2022_prov.shp").to_crs(CRS)
G22["radio"] = pd.to_numeric(G22.LINK, errors="coerce")
AU = areas.tabla()
AU = AU[AU.mapa]
NOMDPTO = {v["dpto"]: (k, v["nombre"]) for k, v in MUNICIPIOS.items() if not v.get("provincia_entera") and v.get("prov") == PROV}
COL = {"NBI alto, lejos de salud y de secundaria": "#67000d", "NBI alto, lejos de salud": "#cb181d",
       "NBI alto, lejos de secundaria": "#fb6a4a", "NBI alto, con oferta cerca": "#fcbba1", "resto": "#f0f0f0"}
todos, resumen = [], []
for d, grupo in AU.groupby("dpto"):
    slug, nom = NOMDPTO[d]
    gp = f"salidas/{slug}/accesibilidad_escolar.gpkg"
    if not os.path.exists(gp):
        continue
    R = gpd.read_file(gp, layer="accesibilidad_escolar").to_crs(CRS)
    C = gpd.read_file(gp, layer="casas").to_crs(CRS)
    E = gpd.read_file(gp, layer="escuelas").to_crs(CRS)
    # distancia de cada construccion al centro de salud publico mas cercano (linea recta)
    arbol = cKDTree(np.c_[SAL.geometry.x, SAL.geometry.y])
    C["d_salud"], _ = arbol.query(np.c_[C.geometry.x, C.geometry.y])
    peso = C.m2.clip(lower=20)
    ds = (C.d_salud * peso).groupby(C.radio).sum() / peso.groupby(C.radio).sum()
    R["km_salud"] = R.radio.map(ds) / 1000
    paginas = []
    for _, a in grupo.sort_values("pob", ascending=False).iterrows():
        areas.AREA = int(a.codloc); areas.radios_2022.cache_clear(); areas.poligono.cache_clear()
        g = R[R.radio.isin(areas.radios_2022())].copy()
        if g.empty:
            continue
        nbi_c = 100 * g.h_of_nbi_tot.sum() / g.hogares.sum()
        alto = (g.pct_nbi >= max(1.5 * nbi_c, 10)) & (g.hogares >= 20)
        pol = areas.poligono(CRS).buffer(500)
        n_osm = int(SAL.within(pol).sum())
        n_refes = int(REFES[(REFES.DEPARTAMENTO_NOMBRE.map(norm) == norm(nom)) & (REFES.LOCALIDAD_NOMBRE.map(norm) == norm(a.localidad))].shape[0])
        salud_ok = n_osm >= 0.7 * n_refes and n_osm > 0
        ls, lq = (g.km_salud > 1) if salud_ok else pd.Series(False, index=g.index), g.km_sec > 1.5
        g["categoria"] = np.select([alto & ls & lq, alto & ls, alto & lq, alto],
                                   list(COL)[:4], "resto")
        g["localidad"] = a.localidad; g["dpto"] = d
        todos.append(g.drop(columns="geometry"))
        r = dict(dpto=d, localidad=a.localidad, nbi_ciudad=nbi_c, salud_refes=n_refes, salud_ubicados=n_osm, salud_evaluada=salud_ok)
        for k in COL:
            m = g.categoria == k
            r[f"radios: {k}"] = int(m.sum()); r[f"hogares NBI: {k}"] = float(g.h_of_nbi_tot[m].sum())
        resumen.append(r)
        paginas.append((a, g, nbi_c, n_osm, n_refes, pol, salud_ok))
    if not paginas:
        continue
    with PdfPages(f"atlas/{slug}/Carencias_y_oferta_{nom.replace(' ', '_')}.pdf") as pdf:
        for a, g, nbi_c, n_osm, n_refes, pol, salud_ok in paginas:
            fig = plt.figure(figsize=(8.27, 11.69))
            ax = fig.add_axes([0.04, 0.14, 0.92, 0.76])
            g.plot(ax=ax, color=g.categoria.map(COL), edgecolor="#888", linewidth=0.25, zorder=2)
            x0, y0, x1, y1 = g[g.geometry.area < 3e6].total_bounds if (g.geometry.area < 3e6).any() else g.total_bounds
            pad = 400
            s = SAL[SAL.within(pol)]
            s.plot(ax=ax, marker="P", color="#08519c", markersize=40, edgecolor="white", linewidth=0.5, zorder=5)
            e = E.cx[x0 - pad:x1 + pad, y0 - pad:y1 + pad]
            e[e.secundario == 1].plot(ax=ax, marker="^", color="#238b45", markersize=26, edgecolor="white", linewidth=0.4, zorder=4)
            ax.set_xlim(x0 - pad, x1 + pad); ax.set_ylim(y0 - pad, y1 + pad); ax.set_aspect("equal"); ax.set_axis_off()
            fig.text(0.05, 0.955, f"{a.localidad}: hogares con NBI y oferta publica cercana (2022)", fontsize=13.5, weight="bold")
            fig.text(0.05, 0.933, f"NBI de la ciudad: {nbi_c:.1f}%. NBI alto: 1,5 veces el de la ciudad y 10% o mas. Lejos: mas de 1 km "
                     f"de un centro de salud publico o mas de 1,5 km de una secundaria.".replace(".", ",", 1), fontsize=8, color="#444")
            hand = [Patch(color=c, label=k) for k, c in COL.items()] + [
                Line2D([], [], marker="P", ls="", color="#08519c", label=f"centro de salud publico ({FUENTE})"),
                Line2D([], [], marker="^", ls="", color="#238b45", label="escuela secundaria")]
            fig.legend(handles=hand, loc="lower left", bbox_to_anchor=(0.05, 0.065), ncol=2, fontsize=7.5, frameon=False)
            aviso = (f"Centros de salud publicos: {n_refes} en el REFES para la localidad, {n_osm} ubicados ({FUENTE})."
                     + ("" if salud_ok else " Son menos del 70%: la distancia a la salud no se evalua en esta ciudad (solo la secundaria)."))
            fig.text(0.05, 0.045, aviso, fontsize=7, color="#444" if salud_ok else "#b2182b")
            fig.text(0.05, 0.025, "Distancia a escuelas por calles; a centros de salud en linea recta; promedio de las construcciones "
                     "del radio. Fuente: censo 2022 (INDEC), Georef, padron de escuelas, REFES, OpenStreetMap.", fontsize=6.3, color="#666")
            pdf.savefig(fig); plt.close(fig)
    print(nom, "listo", flush=True)
pd.concat(todos).round(3).to_csv(f"salidas/provincias/{PROV}/Carencias_y_oferta_radios_2022.csv", index=False)
T = pd.DataFrame(resumen)
T.round(1).to_csv(f"salidas/provincias/{PROV}/Carencias_y_oferta_areas_2022.csv", index=False)
k = "hogares NBI: NBI alto, lejos de salud y de secundaria"
print(T[["localidad", "nbi_ciudad", "salud_refes", "salud_ubicados", "salud_evaluada", k, "hogares NBI: NBI alto, lejos de salud"]]
      .sort_values(k, ascending=False).head(15).round(1).to_string(index=False))
