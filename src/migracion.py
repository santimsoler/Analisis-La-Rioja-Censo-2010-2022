# -*- coding: utf-8 -*-
"""
Migracion desde y hacia Goya con los microdatos de los censos 2010 (cuestionario ampliado, muestra expandida)
y 2022 (censo completo).

2010: p09m = donde vivia hace 5 anos (1 este municipio, 2 otro municipio de la provincia, 3 CABA, 4 PBA,
      5 otra provincia, 6 otro pais, 7 no habia nacido); p09n = provincia; p10 = departamento (prov*1000+dpto).
      Permite ver quienes vivian en el DEPARTAMENTO Goya en 2005 y en 2010 vivian en otro lugar del pais.
2022: p17 = donde vivia hace 5 anos (1 esta localidad, 2 otra localidad de la provincia, 3 otra provincia,
      4 otro pais, 5 no habia nacido); p18 = provincia. No dice la localidad de origen, solo la provincia:
      los que salieron de Goya no se pueden identificar; se ve a los que salieron de Corrientes y se estima
      la parte de Goya con su peso en 2010.
Uso: python3 migracion.py   (necesita salida/nbi_hogar2010.parquet y nbi_hogar2022.parquet de replica_wisconsin.py
     corrido con NBI_HOGAR=1)
"""
import sys as _s, os as _o; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__)))
from provincia import PROV, EPSG, CRS, NOMBRE_PROV
import os, zipfile
import numpy as np
import pandas as pd
from config import M, SAL, DATA, NAC   # municipio elegido (variable de entorno MUNICIPIO)

RAW = os.environ.get("RAW", "data/censo_raw")
OUT = os.environ.get("OUT", SAL)
GOYA, CTES = M["dpto"], M["prov"]
GOYA_MUN = M["municipios_2010"]
N = M["nombre"]   # municipios de Goya y Carolina (codigo de p10 en 2010)


def municipios():
    """Nombres de municipios/localidades 2010: el codigo de p10 es provincia + ultimos 4 digitos del codigo de p12."""
    z = zipfile.ZipFile(f"{RAW}/ARG2010.zip")
    d = pd.read_csv(z.open("persona_labels_p12.csv"), sep=";", encoding="latin1", dtype=str)
    d.columns = ["c", "n"]
    d = d[d.c.str.len() >= 8]
    return {int(c[:-7] + c[-4:]): n.title() for c, n in zip(d.c, d.n)}


def nombres(anio):
    z = zipfile.ZipFile(f"{RAW}/ARG{anio}.zip")
    sep, enc = (";", "latin1") if anio == 2010 else (",", "utf-8")
    d = pd.read_csv(z.open("dpto_labels_dpto.csv"), sep=sep, encoding=enc)
    d.columns = ["dpto", "nombre"]
    d = d[pd.to_numeric(d.dpto, errors="coerce").notna()]
    return dict(zip(d.dpto.astype(int), d.nombre.str.replace("ï¿½", "?")))


PROVN = {2: "CABA", 6: "Buenos Aires", 10: "Catamarca", 14: "Cordoba", 18: "Corrientes", 22: "Chaco", 26: "Chubut",
        30: "Entre Rios", 34: "Formosa", 38: "Jujuy", 42: "La Pampa", 46: "La Rioja", 50: "Mendoza", 54: "Misiones",
        58: "Neuquen", 62: "Rio Negro", 66: "Salta", 70: "San Juan", 74: "San Luis", 78: "Santa Cruz", 82: "Santa Fe",
        86: "Santiago del Estero", 90: "Tucuman", 94: "Tierra del Fuego"}


def personas(anio, cols, filtro):
    """Lee persona.csv por partes y se queda con las filas que cumplen filtro(df)."""
    z = zipfile.ZipFile(f"{RAW}/ARG{anio}.zip")
    sep = ";" if anio == 2010 else ","
    H = pd.read_parquet(f"{NAC}/nbi_hogar{anio}.parquet")
    n = int(H.hogar_ref_id.max()) + 1
    m_radio = np.full(n, -1, np.int64); m_radio[H.hogar_ref_id] = H.radio
    m_nbi = np.zeros(n, np.int8); m_nbi[H.hogar_ref_id] = H.nbi
    m_city = np.zeros(n, np.int8); m_city[H.hogar_ref_id] = H.en_cab if "en_cab" in H else H.en_goya
    m_w = np.ones(n)
    if anio == 2010:
        ho = pd.read_csv(z.open("hogar.csv"), sep=sep, usecols=["hogar_ref_id", "exph"])
        m_w[ho.hogar_ref_id] = ho.exph
    partes = []
    for ch in pd.read_csv(z.open("persona.csv"), sep=sep, usecols=cols, chunksize=2_000_000,
                          dtype={c: "float64" for c in cols}, na_values=["NA", "", " "]):
        ch = ch.fillna(-1).astype(np.int64)
        h = ch.hogar_ref_id.to_numpy()
        ok = (h >= 0) & (h < n)
        ch = ch[ok]; h = h[ok]
        ch["radio"] = m_radio[h]; ch["nbi"] = m_nbi[h]; ch["ciudad"] = m_city[h]; ch["w"] = m_w[h]
        ch = ch[ch.radio > 0]
        ch["dpto"] = ch.radio // 10000
        ch["prov"] = ch.dpto // 1000
        partes.append(ch[filtro(ch)])
    return pd.concat(partes, ignore_index=True)


def perfil(d, anio):
    """Caracteristicas basicas de un grupo (ponderado)."""
    w = d.w
    tot = w.sum()
    pct = lambda m: 100 * w[m].sum() / tot if tot else np.nan
    edad = d.p03 if anio == 2010 else d.edad
    varon = d.p02 == (1 if anio == 2010 else 2)
    r = {"personas": tot, "% varones": pct(varon), "edad promedio": np.average(edad, weights=w)}
    for a, b, et in [(5, 14, "5-14"), (15, 29, "15-29"), (30, 44, "30-44"), (45, 64, "45-64"), (65, 200, "65+")]:
        r[f"% {et} anos"] = pct(edad.between(a, b))
    m25 = edad >= 25
    w25 = w[m25].sum()
    mni = d.mni
    if anio == 2022:   # mni 99 con nivel superior: el secundario esta completo
        mni = mni.where(~((mni == 99) & d.p10.isin([6, 7, 8])), 6)
    if anio == 2010:
        grupos = {"hasta primario": [1, 2, 3], "secundario incompleto": [5], "secundario completo": [4], "superior (completo o no)": [6, 7, 8, 9]}
    else:
        grupos = {"hasta primario": [1, 2, 3], "secundario incompleto": [4], "secundario completo": [5], "superior (completo o no)": list(range(6, 12))}
    for k, v in grupos.items():
        r[f"25+: {k} %"] = 100 * w[m25 & mni.isin(v)].sum() / w25 if w25 else np.nan
    if anio == 2010:
        ocup = (d.p2513 == 1) | (d.p2614 == 1) | (d.p2715 == 1)
        desoc = ~ocup & (d.p2816 == 1)
    else:
        ocup, desoc = d.condact == 1, d.condact == 2
    m14 = edad >= 14
    r["tasa de empleo 14+ %"] = 100 * w[m14 & ocup].sum() / w[m14].sum()
    r["tasa de desocupacion %"] = 100 * w[m14 & desoc].sum() / w[m14 & (ocup | desoc)].sum()
    r["en hogar con NBI %"] = pct(d.nbi == 1)
    return pd.Series(r)


def destinos(d, nom, por="dpto", n=15):
    t = d.groupby(por).w.sum().sort_values(ascending=False)
    t = t.to_frame("personas")
    t["%"] = 100 * t.personas / t.personas.sum()
    t.index = [f"{nom.get(i, i)} ({PROVN.get(i // 1000, '')})" if por == "dpto" else PROVN.get(i, "provincia no especificada" if i == 99 else f"codigo {i}") for i in t.index]
    return t.head(n).round(1)


# ===================================================================== 2010
c10 = ["hogar_ref_id", "p02", "p03", "p05", "p08n", "p09m", "p09n", "p10", "mni", "p2513", "p2614", "p2715", "p2816"]
P10 = personas(2010, c10, lambda d: (d.dpto == GOYA) | d.p10.isin(GOYA_MUN) | (d.p09n == CTES) | (d.p08n == CTES) | (d.prov == CTES))
n10 = nombres(2010)
mov = P10.p09m.isin([2, 3, 4, 5])
sal10 = P10[P10.p10.isin(GOYA_MUN) & (P10.dpto != GOYA) & mov]                     # vivian en Goya en 2005, en 2010 en otro lado
lle10 = P10[(P10.dpto == GOYA) & P10.p09m.isin([2, 3, 4, 5, 6]) & ~P10.p10.isin(GOYA_MUN)]              # viven en Goya, en 2005 vivian en otro lado
que10 = P10[(P10.dpto == GOYA) & (P10.p09m == 1)]                             # no se movieron (5 anos y mas)
salct10 = P10[(P10.p09n == CTES) & (P10.prov != CTES) & P10.p09m.isin([3, 4, 5])]  # salieron de Corrientes a otra provincia
share_goya = sal10[sal10.prov != CTES].w.sum() / salct10.w.sum()

# chequeo de la codificacion de mni: secundario completo como maximo, 20-29 anos, ciudad de Goya (REDATAM completo: 22,09)
g = P10[(P10.dpto == GOYA) & (P10.ciudad == 1) & P10.p03.between(20, 29)]
print("chequeo mni 2010 (sec. completo maximo, 20-29, ciudad):", round(100 * g.w[g.mni == 4].sum() / g.w.sum(), 2), "vs REDATAM 22,09")

# ===================================================================== 2022
c22 = ["hogar_ref_id", "p02", "edad", "p13", "p14", "p15", "p17", "p18", "mni", "condact", "p10"]
P22 = personas(2022, c22, lambda d: (d.dpto == GOYA) | (d.p17 == 3) | (d.p18 == CTES) | (d.p14 == CTES) | (d.prov == CTES))
n22 = nombres(2022)
lle22 = P22[(P22.dpto == GOYA) & P22.p17.isin([2, 3, 4])]
que22 = P22[(P22.dpto == GOYA) & (P22.p17 == 1)]
salct22 = P22[(P22.p17 == 3) & (P22.p18 == CTES) & (P22.prov != CTES)]
ign22 = P22[P22.p17 == 3]
ign22 = ign22.w[ign22.p18 == 99].sum() / ign22.w.sum()   # vino de otra provincia pero no dijo cual
lle_ciudad22 = P22[(P22.dpto == GOYA) & (P22.ciudad == 1) & P22.p17.isin([2, 3, 4])]

# ===================================================================== tablas
perf = pd.DataFrame({
    f"2010 se fueron de {N}": perfil(sal10, 2010),
    f"2010 llegaron a {N}": perfil(lle10, 2010),
    f"2010 no migrantes {N}": perfil(que10, 2010),
    f"2022 llegaron a {N}": perfil(lle22, 2022),
    f"2022 no migrantes {N}": perfil(que22, 2022),
    f"2022 se fueron de {NOMBRE_PROV}": perfil(salct22, 2022),
}).round(1)

res = pd.Series({
    f"2010: vivian en {N} en 2005 y viven en otro dpto": sal10.w.sum(),
    f"   2010 - en otro dpto de {NOMBRE_PROV}": sal10[sal10.prov == CTES].w.sum(),
    "   2010 - en otra provincia": sal10[sal10.prov != CTES].w.sum(),
    f"2010: viven en dpto {N} y en 2005 vivian en otro lugar": lle10.w.sum(),
    f"   2010 - de otro dpto de {NOMBRE_PROV}": lle10[lle10.p09m == 2].w.sum(),
    "   2010 - de otra provincia": lle10[lle10.p09m.isin([3, 4, 5])].w.sum(),
    "   2010 - de otro pais": lle10[lle10.p09m == 6].w.sum(),
    f"2010: saldo migratorio dpto {N} (llegaron - se fueron, sin exterior)": lle10[lle10.p09m != 6].w.sum() - sal10.w.sum(),
    f"2010: salieron de {NOMBRE_PROV} a otra provincia": salct10.w.sum(),
    f"2010: parte de {N} en esa salida (%)": 100 * share_goya,
    f"2022: viven en dpto {N} y hace 5 anos vivian en otro lugar": lle22.w.sum(),
    f"   2022 - de otra localidad de {NOMBRE_PROV} (incluye otras del propio dpto)": lle22[lle22.p17 == 2].w.sum(),
    "   2022 - de otra provincia": lle22[lle22.p17 == 3].w.sum(),
    "   2022 - de otro pais": lle22[lle22.p17 == 4].w.sum(),
    f"2022: de ellos, viven en la ciudad de {M['cabecera']}": lle_ciudad22.w.sum(),
    f"2022: salieron de {NOMBRE_PROV} a otra provincia": salct22.w.sum(),
    "2022: % de los que vinieron de otra provincia sin provincia declarada (pais)": 100 * ign22,
    f"2022: salieron de {NOMBRE_PROV} a otra provincia, corregido por no declarados": salct22.w.sum() / (1 - ign22),
    f"2022: ESTIMADO salidos de {N} a otra provincia (parte de {N} de 2010, corregido)": salct22.w.sum() / (1 - ign22) * share_goya,
    f"Nacidos en {NOMBRE_PROV} que viven en otra provincia 2010": P10[(P10.p08n == CTES) & (P10.prov != CTES)].w.sum(),
    f"Nacidos en {NOMBRE_PROV} que viven en otra provincia 2022": P22[(P22.p14 == CTES) & (P22.prov != CTES)].w.sum(),
}).round(0)

dest10 = destinos(sal10, n10)
dest10p = destinos(sal10, n10, "prov")
mun = municipios()
o = lle10[lle10.p09m == 2]                       # de otro municipio de Corrientes (p10 = municipio)
orig10 = o.groupby("p10").w.sum().sort_values(ascending=False).to_frame("personas")
orig10["%"] = 100 * orig10.personas / orig10.personas.sum()
# en Corrientes p10 es el municipio; en el resto del pais, provincia*10000 + departamento
orig10.index = [mun.get(i) or n10.get(18000 + i % 1000, f"codigo {i}") for i in orig10.index]
orig10 = orig10.head(15).round(1)
op = lle10[lle10.p09m.isin([2, 3, 4, 5, 6])].assign(pv=lambda d: np.where(d.p09m == 2, CTES, np.where(d.p09m == 6, 999, d.p09n)))
orig10p = op.groupby("pv").w.sum().sort_values(ascending=False).to_frame("personas")
orig10p["%"] = 100 * orig10p.personas / orig10p.personas.sum()
orig10p.index = [PROVN.get(i, "otro pais" if i == 999 else f"codigo {i}") for i in orig10p.index]
orig10p = orig10p.round(1)
orig22 = lle22[lle22.p17 == 3].assign(prov2=lambda d: d.p18)
orig22 = destinos(orig22.rename(columns={"prov": "_p", "prov2": "prov"}), n22, "prov")
dest22 = destinos(salct22, n22)
dest22p = destinos(salct22, n22, "prov")

pd.set_option("display.width", 220); pd.set_option("display.max_columns", 20)
with open(f"{OUT}/migracion_resumen.txt", "w") as f:
    for tit, t in [("RESUMEN", res.to_frame("personas")), ("PERFILES", perf),
                   (f"2010 - A donde se fueron los que vivian en {N} en 2005 (departamentos)", dest10),
                   ("2010 - A donde se fueron (provincias)", dest10p),
                   (f"2010 - De donde vinieron los que llegaron a {N} (provincias)", orig10p),
                   (f"2010 - Los que vinieron de otro municipio de {NOMBRE_PROV}", orig10),
                   (f"2022 - De que provincia vinieron los que llegaron a {N}", orig22),
                   (f"2022 - A donde se fueron los que vivian en {NOMBRE_PROV} en 2017 (departamentos)", dest22),
                   (f"2022 - A donde se fueron los que vivian en {NOMBRE_PROV} en 2017 (provincias)", dest22p)]:
        f.write(f"\n=== {tit}\n{t.to_string()}\n")
print(open(f"{OUT}/migracion_resumen.txt").read())
with pd.ExcelWriter(f"{OUT}/Migracion_{N}_2010_2022.xlsx") as xw:
    res.to_frame("personas").to_excel(xw, "Resumen")
    perf.to_excel(xw, "Perfiles")
    dest10.to_excel(xw, "2010 destinos dpto"); dest10p.to_excel(xw, "2010 destinos prov")
    orig10p.to_excel(xw, "2010 origenes prov"); orig10.to_excel(xw, "2010 origenes Ctes"); orig22.to_excel(xw, "2022 origenes prov")
    dest22.to_excel(xw, "2022 Ctes destinos dpto"); dest22p.to_excel(xw, "2022 Ctes destinos prov")
# migrantes recientes por radio 2022 (para mapas)
t = P22[P22.dpto == GOYA].assign(m=lambda d: d.p17.isin([2, 3, 4]), mp=lambda d: d.p17 == 3, mx=lambda d: d.p17 == 4,
                                  p5=lambda d: d.edad >= 5, nac_otra=lambda d: d.p13.isin([2, 3]))
t.groupby("radio")[["m", "mp", "mx", "p5", "nac_otra"]].sum().rename(columns={
    "m": "migr5", "mp": "migr5_otraprov", "mx": "migr5_exterior", "p5": "pob5m", "nac_otra": "nac_fuera_ctes"}).to_csv(f"{OUT}/migracion_radios2022.csv")
