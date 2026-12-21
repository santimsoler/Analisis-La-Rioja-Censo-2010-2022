# -*- coding: utf-8 -*-
"""Emigracion de cada municipio de Corrientes.

Ningun censo pregunta la localidad de nacimiento: solo la provincia (2010: p08m/p08n; 2022: p13/p14).
Lo que si identifica una localidad es la residencia cinco anos antes en el censo 2010 (p09m y p10 = municipio o
localidad donde vivia en 2005). Con eso, para cada municipio:
- 2010: personas que vivian en el municipio en 2005 y en 2010 vivian en otro lugar del pais (otro municipio de
  Corrientes u otra provincia), con sus destinos y su perfil (edad, educacion).
- 2022 (estimado): el censo 2022 solo dice la provincia donde se vivia en 2017. Se toma el total de personas que
  vivian en Corrientes en 2017 y en 2022 vivian en otra provincia, y se reparte entre los municipios con la parte de
  cada uno en esa misma salida en 2005-2010. Igual para los nacidos en Corrientes que viven en otra provincia (stock):
  se reparte con la parte de cada municipio en la poblacion provincial. Son aproximaciones y se marcan asi.
El microdato 2010 es el cuestionario ampliado: completo en las localidades de menos de 50.000 habitantes y muestra
expandida (exph) en Corrientes capital y Goya.

Uso: python src/migracion_localidades.py
Salidas: salidas/provincias/<prov>/Migracion_municipios_2010_2022.xlsx (resumen, destinos, perfil)
"""
import sys as _s, os as _o; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__)))
from provincia import PROV, EPSG, CRS, NOMBRE_PROV
import os, sys, zipfile
import numpy as np
import pandas as pd

RAW = "data/censo_raw"
CTES = PROV
PROVN = {2: "CABA", 6: "Buenos Aires", 10: "Catamarca", 14: "Cordoba", 18: "Corrientes", 22: "Chaco", 26: "Chubut",
        30: "Entre Rios", 34: "Formosa", 38: "Jujuy", 42: "La Pampa", 46: "La Rioja", 50: "Mendoza", 54: "Misiones",
        58: "Neuquen", 62: "Rio Negro", 66: "Salta", 70: "San Juan", 74: "San Luis", 78: "Santa Cruz", 82: "Santa Fe",
        86: "Santiago del Estero", 90: "Tucuman", 94: "Tierra del Fuego"}

# ---------------------------------------------------------------- nombres de municipios 2010 (codigo de p10)
z10 = zipfile.ZipFile(f"{RAW}/ARG2010.zip")
lab = pd.read_csv(z10.open("persona_labels_p12.csv"), sep=";", encoding="latin1", dtype=str)
lab.columns = ["c", "n"]
lab = lab[lab.c.str.len() >= 8]
# las etiquetas del archivo 2010 estan incompletas (faltan, por ejemplo, Corrientes y Bella Vista); el codigo coincide
# con el de gobierno local del censo 2022 (codgl), asi que los nombres y departamentos salen de esa tabla
AUc = pd.read_csv(f"data/provincias/{PROV}/areas_urbanas.csv").drop_duplicates("codgl")
MUN = dict(zip(AUc.codgl, AUc.municipio))
DPTO_MUN = dict(zip(AUc.codgl, AUc.dpto))
for c, n_ in zip(lab.c, lab.n):
    if c.startswith(str(PROV)):
        k_ = int(c[:-7] + c[-4:])
        MUN.setdefault(k_, n_.title()); DPTO_MUN.setdefault(k_, int(c[:5]))
dl = pd.read_csv(z10.open("dpto_labels_dpto.csv"), sep=";", encoding="latin1")
dl.columns = ["dpto", "nombre"]
dl = dl[pd.to_numeric(dl.dpto, errors="coerce").notna()]
NDPTO = dict(zip(dl.dpto.astype(int), dl.nombre.str.title()))
NDPTO.update(pd.read_csv(f"data/provincias/{PROV}/departamentos.csv").set_index("dpto").departamento.to_dict())

# ---------------------------------------------------------------- personas 2010
H = pd.read_parquet("salidas/nacional/nbi_hogar2010.parquet")
n = int(H.hogar_ref_id.max()) + 1
m_radio = np.full(n, -1, np.int64); m_radio[H.hogar_ref_id] = H.radio
m_w = np.ones(n)
ho = pd.read_csv(z10.open("hogar.csv"), sep=";", usecols=["hogar_ref_id", "exph"])
m_w[ho.hogar_ref_id] = ho.exph
cols = ["hogar_ref_id", "p03", "p02", "p08n", "p09m", "p09n", "p10", "mni"]
partes, pob = [], {}
for ch in pd.read_csv(z10.open("persona.csv"), sep=";", usecols=cols, chunksize=3_000_000,
                      dtype={c: "float64" for c in cols}, na_values=["NA", "", " "]):
    ch = ch.fillna(-1).astype(np.int64)
    h = ch.hogar_ref_id.to_numpy(); ok = (h >= 0) & (h < n)
    ch = ch[ok]; h = h[ok]
    ch["radio"] = m_radio[h]; ch["w"] = m_w[h]
    ch = ch[ch.radio > 0]
    ch["dpto"] = ch.radio // 10000; ch["prov"] = ch.dpto // 1000
    # emigrantes de municipios de Corrientes: vivian en el municipio en 2005 y ahora en otro municipio o provincia
    partes.append(ch[ch.p10.isin(list(MUN)) & ch.p09m.isin([2, 3, 4, 5])])
    # poblacion 2010 de 5 anos y mas por municipio de residencia en 2005 (no movidos), para tasas
    s = ch[(ch.prov == CTES)]
    for k_, v_ in s.groupby("dpto").w.sum().items():
        pob[k_] = pob.get(k_, 0) + v_
E = pd.concat(partes, ignore_index=True)
# los de p09m == 2 viven en otro municipio de la MISMA provincia en la que viven hoy: si hoy viven fuera de
# Corrientes, p10 no es un municipio correntino aunque coincida el numero
E = E[(E.p09m == 2) & (E.prov == CTES) | (E.p09m.isin([3, 4, 5])) & (E.p09n == CTES)]
E["municipio"] = E.p10.map(MUN)
E["destino_tipo"] = np.where(E.prov == CTES, f"otro municipio de {NOMBRE_PROV}", "otra provincia")
E["destino"] = np.where(E.prov == CTES, E.dpto.map(NDPTO).fillna("?") + f" ({NOMBRE_PROV})", E.prov.map(PROVN).fillna("?"))

# ---------------------------------------------------------------- 2022: salida provincial y stock de nacidos
z22 = zipfile.ZipFile(f"{RAW}/ARG2022.zip")
H22 = pd.read_parquet("salidas/nacional/nbi_hogar2022.parquet")
n2 = int(H22.hogar_ref_id.max()) + 1
m_r2 = np.full(n2, -1, np.int64); m_r2[H22.hogar_ref_id] = H22.radio
sal22 = nac22 = 0.0
dest22 = {}
for ch in pd.read_csv(z22.open("persona.csv"), usecols=["hogar_ref_id", "p14", "p17", "p18"], chunksize=4_000_000,
                      dtype="float64", na_values=["NA", "", " "]):
    ch = ch.fillna(-1).astype(np.int64)
    h = ch.hogar_ref_id.to_numpy(); ok = (h >= 0) & (h < n2)
    ch = ch[ok]; r = m_r2[h[ok]]; ch = ch[r > 0]; prov = (r[r > 0] // 10000000)
    fuera = prov != CTES
    s = (ch.p17.to_numpy() == 3) & (ch.p18.to_numpy() == CTES) & fuera
    sal22 += s.sum()
    for p_, c_ in pd.Series(prov[s]).value_counts().items():
        dest22[p_] = dest22.get(p_, 0) + c_
    nac22 += ((ch.p14.to_numpy() == CTES) & fuera).sum()
print(f"2022: vivian en {NOMBRE_PROV} en 2017 y viven en otra provincia: {sal22:,.0f}; nacidos en {NOMBRE_PROV} fuera: {nac22:,.0f}")

# ---------------------------------------------------------------- tablas
filas = []
sal_prov10 = E[E.destino_tipo == "otra provincia"].w.sum()
au = pd.read_csv(f"data/provincias/{PROV}/areas_urbanas.csv")
pob22_mun = au.groupby("municipio").pob.sum()
import unicodedata
nn = lambda s: unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower().strip()
pob22_n = {nn(k): v for k, v in pob22_mun.items()}
tot22 = au.pob.sum()
AU22 = au.groupby("codgl").pob.sum().to_dict()
for cod, nom in sorted(MUN.items(), key=lambda x: x[1]):
    e = E[E.p10 == cod]
    otra_prov = e[e.destino_tipo == "otra provincia"].w.sum()
    parte = otra_prov / sal_prov10 if sal_prov10 else np.nan
    p22 = AU22.get(cod, pob22_n.get(nn(nom), np.nan))
    filas.append({"departamento": NDPTO.get(DPTO_MUN[cod], ""), "municipio": nom,
                  "2010: vivian en el municipio en 2005 y en 2010 en otro lugar del pais": e.w.sum(),
                  f"   a otro municipio de {NOMBRE_PROV}": e[e.destino_tipo != "otra provincia"].w.sum(),
                  "   a otra provincia": otra_prov,
                  "   % de 15 a 34 anos": 100 * e.w[e.p03.between(15, 34)].sum() / e.w.sum() if len(e) else np.nan,
                  "   % con secundario completo o mas (25+)": 100 * e.w[(e.p03 >= 25) & e.mni.between(4, 9) & (e.mni != 5)].sum()
                  / max(e.w[e.p03 >= 25].sum(), 1) if len(e) else np.nan,
                  f"parte del municipio en la salida de {NOMBRE_PROV} a otras provincias 2005-2010 (%)": 100 * parte,
                  "2022 ESTIMADO: se fueron a otra provincia 2017-2022": sal22 * parte,
                  "poblacion 2022 del municipio (localidades)": p22,
                  "2022 ESTIMADO: nacidos en el municipio que viven en otra provincia": nac22 * p22 / tot22 if np.isfinite(p22) else np.nan})
T = pd.DataFrame(filas)
T = T[T.iloc[:, 2] > 0]
T["2010: se fueron cada 100 habitantes de 2022"] = 100 * T.iloc[:, 2] / T["poblacion 2022 del municipio (localidades)"]
top = (E.groupby(["municipio", "destino_tipo", "destino"]).w.sum().reset_index()
       .sort_values(["municipio", "w"], ascending=[True, False]).groupby("municipio").head(8))
top["%"] = 100 * top.w / top.municipio.map(E.groupby("municipio").w.sum())
d22 = pd.Series(dest22).rename(index=PROVN).sort_values(ascending=False).to_frame("personas")
d22["%"] = 100 * d22.personas / d22.personas.sum()
with pd.ExcelWriter(f"salidas/provincias/{PROV}/Migracion_municipios_2010_2022.xlsx") as x:
    T.round(1).to_excel(x, sheet_name="Resumen por municipio", index=False)
    top.rename(columns={"w": "personas"}).round(1).to_excel(x, sheet_name="Destinos 2010", index=False)
    d22.round(1).to_excel(x, sheet_name=f"Destinos 2022 ({NOMBRE_PROV})")
    pd.DataFrame({"nota": [
        "Ningun censo pregunta la localidad de nacimiento, solo la provincia.",
        "2010: se identifican por el municipio donde vivian en 2005 (residencia 5 anos antes).",
        "2022: solo se sabe la provincia de residencia en 2017 y la de nacimiento; los valores por municipio son estimados.",
        "Capital y Goya: muestra del cuestionario ampliado 2010 expandida; el resto, cuestionario ampliado completo."]}).to_excel(x, sheet_name="Notas", index=False)
pd.set_option("display.width", 250)
print(T.sort_values(T.columns[2], ascending=False).head(12).round(0).to_string(index=False))
print(top[top.municipio == "Esquina"].round(1).to_string(index=False))
