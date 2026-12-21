# -*- coding: utf-8 -*-
"""Fichas municipales: una pagina por municipio de la provincia con sus indicadores 2010 y 2022, la variacion,
su area urbana principal y la comparacion con el departamento y la provincia (2022).

En Corrientes cada municipio es independiente. El municipio de cada radio 2022 sale del codigo de gobierno local
(codgl) de la mayoria de su poblacion (salidas/provincias/<prov>/viviendas_municipio_2022.parquet). Los radios 2010 se
asignan por su punto interior dentro de la mancha de los radios 2022 del municipio.
2010: censo completo (salidas/provincias/<prov>/radios2010_completo.csv). 2022: salidas/nacional/radios2022.csv y
salidas/provincias/<prov>/social_radios2022.csv (indicadores que solo tiene el censo 2022).

Uso: python src/fichas_municipales.py
Salidas: salidas/provincias/<prov>/Fichas_municipales_2010_2022.csv y .xlsx
         atlas/provincias/<prov>/Fichas_municipales_{NOMBRE_PROV.replace(' ', '_')}.pdf (todas, ordenadas por departamento)
         atlas/<departamento>/Fichas_municipales_<Departamento>.pdf
"""
import sys as _s, os as _o; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__)))
from provincia import PROV, EPSG, CRS, NOMBRE_PROV
import os, sys, unicodedata
import numpy as np
import pandas as pd
import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import MUNICIPIOS

S = f"salidas/provincias/{PROV}"
CART = f"data/provincias/{PROV}/cartografia"
CRS = CRS

# ---------------------------------------------------------------- datos
R10 = pd.read_csv(f"{S}/radios2010_completo.csv")
R22 = pd.read_csv("salidas/nacional/radios2022.csv")
R22 = R22[R22.prov == PROV].merge(pd.read_csv(f"{S}/social_radios2022.csv").drop(columns=["pob", "hogares", "p65m", "h_nbi"]),
                                on="radio", how="left")
V = pd.read_parquet(f"{S}/viviendas_municipio_2022.parquet")
may = lambda col: (V.groupby(["redcoden", col]).totpobv.sum().reset_index()
                   .sort_values("totpobv").groupby("redcoden").tail(1).set_index("redcoden")[col])
R22["codgl"] = R22.radio.map(may("codgl"))
R22["codloc"] = R22.radio.map(may("codloc"))
AU = pd.read_csv(f"data/provincias/{PROV}/areas_urbanas.csv")
MUN = AU.drop_duplicates("codgl")[["dpto", "codgl", "municipio"]]
MUN = MUN[MUN.codgl.isin(R22.codgl)]

G22 = gpd.read_file(f"{CART}/radios2022_prov.shp").to_crs(CRS)
G22["radio"] = pd.to_numeric(G22.LINK, errors="coerce")
G22 = G22.merge(R22[["radio", "codgl", "codloc"]], on="radio", how="left")
G10 = gpd.read_file(f"{CART}/radios2010_prov.shp").to_crs(CRS)
col10 = next(c for c in ["COD_2010", "LINK", "link", "radio"] if c in G10.columns)
G10["radio"] = pd.to_numeric(G10[col10], errors="coerce")
G10 = G10[G10.radio.isin(R10.radio)]
pt = G10.geometry.representative_point()
manchas = G22.dissolve("codgl").geometry
G10["codgl"] = np.nan
for cg, pol in manchas.items():
    G10.loc[pt.within(pol.buffer(50)).to_numpy(), "codgl"] = cg
R10 = R10.merge(G10[["radio", "codgl"]], on="radio", how="left")
print("radios 2010 sin municipio:", int(R10.codgl.isna().sum()), "de", len(R10),
      "| poblacion:", int(R10.pob[R10.codgl.isna()].sum()))

# ---------------------------------------------------------------- indicadores: (seccion, nombre, num, den, tipo)
# tipo: "n" cantidad, "%" porcentaje, "22" solo 2022; den None para cantidades
IND = [
    ("Poblacion", "Poblacion", "pob", None, "n"),
    ("Poblacion", "Hogares", "hogares", None, "n"),
    ("Poblacion", "Viviendas habitadas", "viviendas", None, "n"),
    ("Poblacion", "% de 0 a 14 anos", "p0_14", "pob", "%"),
    ("Poblacion", "% de 65 anos y mas", "p65m", "pob", "%"),
    ("Hogares", "Hogares con NBI", "h_nbi", "hogares", "%"),
    ("Hogares", "  hacinamiento critico", "h_hac", "hogares", "%"),
    ("Hogares", "  vivienda inconveniente", "h_viv_nbi", "hogares", "%"),
    ("Hogares", "  sin bano", "h_san", "hogares", "%"),
    ("Hogares", "Agua de red publica", "h_proc_red", "hogares", "%"),
    ("Hogares", "Desague a cloaca", "h_des_cloaca", "hogares", "%"),
    ("Hogares", "Con computadora", "h_compu", "hogares", "%"),
    ("Educacion", "5 a 14 anos que asiste a la escuela", "asis5_14", "p5_14", "%"),
    ("Educacion", "20 a 29 anos con secundario completo", "sec20_29", "p20_29", "%"),
    ("Trabajo", "Desocupacion (14 anos y mas)", "desoc14m", "pea14m", "%"),
    ("Trabajo", "Inactividad 18 a 64 anos", "inac18_64", "p18_64", "%"),
    ("Trabajo", "Inactividad 25 a 54 anos", "inac25_54", "p25_54", "%"),
    ("Solo censo 2022", "Sin obra social, prepaga ni plan estatal", "sin_cobertura", "pob", "22"),
    ("Solo censo 2022", "Asalariados sin descuento jubilatorio", "asal_informal", "asalariados", "22"),
    ("Solo censo 2022", "65 anos y mas que cobra jubilacion o pension", "p65m_jub", "p65m", "22"),
    ("Solo censo 2022", "Hogares sin internet", "h_sin_internet", "hogares", "22"),
    ("Solo censo 2022", "Madres de 15 a 19 anos (% de las mujeres)", "m15_19_madre", "m15_19", "22"),
]
for R in (R10, R22):
    R["pea14m"] = R.ocup14m + R.desoc14m


def valores(R):
    s = R.sum(numeric_only=True)
    out = {}
    for _, nom, num, den, tipo in IND:
        if num not in s:
            out[nom] = np.nan
        elif den is None:
            out[nom] = s[num]
        else:
            out[nom] = 100 * s[num] / s[den] if s.get(den, 0) else np.nan
    return out


filas = []
prov22 = valores(R22)
dep22 = {d: valores(R22[R22.dpto == d]) for d in R22.dpto.unique()}
for _, m in MUN.iterrows():
    a10 = valores(R10[R10.codgl == m.codgl])
    a22 = valores(R22[R22.codgl == m.codgl])
    au = AU[(AU.codgl == m.codgl)].sort_values("pob", ascending=False).iloc[0]
    u22 = valores(R22[R22.codloc == au.codloc]) if au.radios >= 1 else {k: np.nan for k in a22}
    for sec, nom, num, den, tipo in IND:
        filas.append(dict(dpto=m.dpto, codgl=m.codgl, municipio=m.municipio, seccion=sec, indicador=nom, tipo=tipo,
                          v2010=np.nan if tipo == "22" else a10[nom], v2022=a22[nom],
                          area_urbana=au.localidad, v2022_area=u22[nom], v2022_dpto=dep22[m.dpto][nom], v2022_prov=prov22[nom]))
F = pd.DataFrame(filas)
F["variacion"] = np.where(F.tipo == "n", 100 * (F.v2022 / F.v2010 - 1), F.v2022 - F.v2010)
F.to_csv(f"{S}/Fichas_municipales_2010_2022.csv", index=False)
with pd.ExcelWriter(f"{S}/Fichas_municipales_2010_2022.xlsx") as x:
    F.round(2).to_excel(x, sheet_name="Fichas", index=False)
    piv = F[F.tipo != "n"].pivot_table(index=["dpto", "municipio"], columns="indicador", values="v2022", sort=False)
    piv.round(1).to_excel(x, sheet_name="2022 por municipio")

# ---------------------------------------------------------------- paginas
NOMDPTO = {v["dpto"]: (k, v["nombre"]) for k, v in MUNICIPIOS.items() if not v.get("provincia_entera") and v.get("prov") == PROV}


def fmt(v, tipo):
    if pd.isna(v):
        return "-"
    return f"{v:,.0f}".replace(",", ".") if tipo == "n" else f"{v:.1f}".replace(".", ",")


def fvar(v, tipo):
    if pd.isna(v):
        return "-"
    s = f"{v:+.1f}".replace(".", ",")
    return s + (" %" if tipo == "n" else " pp")


def pagina(pdf, cg):
    f = F[F.codgl == cg]
    m = f.iloc[0]
    fig = plt.figure(figsize=(8.27, 11.69))
    fig.text(0.07, 0.955, f"Municipio de {m.municipio}", fontsize=17, weight="bold")
    fig.text(0.07, 0.932, f"Departamento {NOMDPTO.get(m.dpto, ('', str(m.dpto)))[1]} - Provincia de {NOMBRE_PROV} - "
             f"Censos 2010 y 2022", fontsize=9.5, color="#444")
    # mapa de ubicacion
    ax = fig.add_axes([0.66, 0.795, 0.27, 0.15])
    gd = G22[G22.radio // 10000 == m.dpto]
    gd.plot(ax=ax, color="#e6e6e6", edgecolor="none")
    gd[gd.codgl == cg].plot(ax=ax, color="#9ecae1", edgecolor="none")
    gd[gd.codloc.isin(AU[AU.localidad == m.area_urbana].codloc)].plot(ax=ax, color="#08519c", edgecolor="none")
    ax.set_axis_off(); ax.set_aspect("equal")
    fig.text(0.795, 0.785, "municipio (celeste) y area urbana principal (azul)", fontsize=6.3, color="#444", ha="center")
    cols = ["", "Municipio\n2010", "Municipio\n2022", "Variacion", f"Area urbana\n{m.area_urbana}\n2022",
            "Departamento\n2022", "Provincia\n2022"]
    xs = [0.07, 0.50, 0.59, 0.68, 0.78, 0.86, 0.94]
    y = 0.735
    for x, c in zip(xs, cols):
        fig.text(x, y, c, fontsize=7.2, weight="bold", ha="left" if x == xs[0] else "center", va="bottom")
    y -= 0.012
    fig.add_artist(plt.Line2D([0.07, 0.97], [y, y], color="#333", lw=0.8))
    sec_ant = None
    for _, r in f.iterrows():
        if r.seccion != sec_ant:
            y -= 0.026
            fig.text(0.07, y, r.seccion, fontsize=8.5, weight="bold", color="#08519c")
            sec_ant = r.seccion
        y -= 0.023
        vals = [r.indicador, fmt(r.v2010, r.tipo), fmt(r.v2022, r.tipo), fvar(r.variacion, r.tipo),
                fmt(r.v2022_area, r.tipo), fmt(r.v2022_dpto, r.tipo), fmt(r.v2022_prov, r.tipo)]
        for i, (x, v) in enumerate(zip(xs, vals)):
            fig.text(x, y, v, fontsize=7.8, ha="left" if i == 0 else "center", va="bottom",
                     color="#b2182b" if i == 3 and isinstance(v, str) and v.startswith("+") and r.indicador.strip().lower().startswith(("hogares con nbi", "hacinamiento", "vivienda inc", "sin ban", "desocup", "inactiv")) else "#111")
    y -= 0.012
    fig.add_artist(plt.Line2D([0.07, 0.97], [y, y], color="#333", lw=0.5))
    notas = ("Porcentajes salvo las cantidades; la variacion de las cantidades es % y la de los porcentajes, puntos "
             "porcentuales (pp). 2010: censo completo (cuestionario basico); 2022: censo completo. NBI con la "
             "definicion del INDEC aplicada igual en los dos censos. Radios 2010 asignados al municipio por su "
             "ubicacion dentro de los radios 2022 del municipio. Los municipios con poca poblacion en 2010 pueden "
             "tener diferencias de limites. Fuente: elaboracion propia con microdatos de los censos 2010 y 2022 (INDEC).")
    import textwrap
    fig.text(0.07, y - 0.012, "\n".join(textwrap.wrap(notas, 135)), fontsize=6.3, color="#555", va="top")
    pdf.savefig(fig); plt.close(fig)


os.makedirs(f"atlas/provincias/{PROV}", exist_ok=True)
orden = MUN.sort_values(["dpto", "municipio"])
with PdfPages(f"atlas/provincias/{PROV}/Fichas_municipales_{NOMBRE_PROV.replace(' ', '_')}.pdf") as todo:
    for d, grupo in orden.groupby("dpto"):
        slug, nom = NOMDPTO.get(d, (None, str(d)))
        destino = f"atlas/{slug}/Fichas_municipales_{nom.replace(' ', '_')}.pdf" if slug else None
        if destino:
            os.makedirs(os.path.dirname(destino), exist_ok=True)
            with PdfPages(destino) as uno:
                for cg in grupo.codgl:
                    pagina(uno, cg)
        for cg in grupo.codgl:
            pagina(todo, cg)
print("municipios:", len(orden))
print(F[F.municipio == "Goya"][["indicador", "v2010", "v2022", "variacion", "v2022_area"]].round(1).to_string(index=False))
