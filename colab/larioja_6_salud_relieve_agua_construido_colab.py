# ===== CELDA 6 - LA RIOJA: centros de salud del REFES con coordenadas, relieve, agua y superficie construida =====
# Pegar en UNA celda de Colab y ejecutar. Tarda 30 a 60 minutos. Si se corta, volver a ejecutar: saltea lo que ya bajo.
# Al final baja larioja_salud_relieve.zip (alrededor de 30 MB). Datos:
#  1) REFES: establecimientos de salud publicos de La Rioja ubicados por su direccion (Georef y, si no, OpenStreetMap).
#  2) Relieve: Copernicus DEM 30 m (Agencia Espacial Europea), recortado a cada area urbana.
#  3) Agua: frecuencia con que cada pixel estuvo bajo agua 1984-2021 (JRC Global Surface Water, 30 m).
#  4) Superficie construida 2010 y 2020 (JRC GHSL, 100 m), para medir la expansion urbana.
import subprocess, sys, os, io, time, math, zipfile, requests, urllib3
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "rasterio", "pyproj", "openpyxl"], check=False)
import numpy as np, pandas as pd, rasterio
from rasterio.windows import from_bounds
from rasterio.merge import merge
from pyproj import Transformer
urllib3.disable_warnings()

OUT = "larioja_salud_relieve"; os.makedirs(OUT, exist_ok=True)
for s in ["dem", "agua", "construido"]: os.makedirs(f"{OUT}/{s}", exist_ok=True)
H = {"User-Agent": "Mozilla/5.0 (investigacion censo La Rioja)"}
def log(m): print(m, flush=True)
def bajar(url, intentos=3, **kw):
    for u in [url, url.replace("http://", "https://")]:
        for i in range(intentos):
            try:
                r = requests.get(u, headers=H, timeout=900, verify=("salud.gob.ar" not in u), **kw)
                if r.status_code == 200 and len(r.content) > 1000: return r
                log(f"  {r.status_code} {u[:110]}")
            except Exception as e:
                log(f"  error {type(e).__name__} {u[:110]}")
            time.sleep(5 * (i + 1))
    return None

# recuadro (lon/lat) de cada area urbana, con 3 km de margen
AREAS = {
    46007010: (np.float64(-66.863), np.float64(-28.6068), np.float64(-66.758), np.float64(-28.5025)),  # Aimogasta
    46014010: (np.float64(-67.0035), np.float64(-29.5096), np.float64(-66.7439), np.float64(-29.3389)),  # La Rioja
    46021020: (np.float64(-66.9843), np.float64(-28.8411), np.float64(-66.8881), np.float64(-28.7657)),  # Anillaco
    46028050: (np.float64(-68.2654), np.float64(-29.3749), np.float64(-68.1716), np.float64(-29.269)),  # Villa Unión
    46028020: (np.float64(-68.614), np.float64(-29.5713), np.float64(-68.5261), np.float64(-29.4948)),  # Guandacol
    46035010: (np.float64(-66.3635), np.float64(-30.4257), np.float64(-66.2694), np.float64(-30.3137)),  # Chamical
    46042010: (np.float64(-67.5628), np.float64(-29.2371), np.float64(-67.427), np.float64(-29.1053)),  # Chilecito
    46042090: (np.float64(-67.5522), np.float64(-29.3417), np.float64(-67.4644), np.float64(-29.2628)),  # Nonogasta
    46042140: (np.float64(-67.5463), np.float64(-29.5399), np.float64(-67.4589), np.float64(-29.4443)),  # Vichigasta
    46049070: (np.float64(-67.5732), np.float64(-28.9841), np.float64(-67.4813), np.float64(-28.8593)),  # Famatina
    46063040: (np.float64(-66.3076), np.float64(-30.6739), np.float64(-66.209), np.float64(-30.5835)),  # Olta
    46084030: (np.float64(-66.0411), np.float64(-31.0502), np.float64(-65.946), np.float64(-30.9659)),  # Milagro
    46091010: (np.float64(-66.2784), np.float64(-31.6125), np.float64(-66.1931), np.float64(-31.5342)),  # Ulapes
    46098020: (np.float64(-68.2479), np.float64(-28.7923), np.float64(-68.1752), np.float64(-28.7173)),  # Villa San José de Vinchina
    46112010: (np.float64(-66.6351), np.float64(-31.391), np.float64(-66.5435), np.float64(-31.2936)),  # Chepes
    46119010: (np.float64(-67.1555), np.float64(-28.4898), np.float64(-67.0376), np.float64(-28.3382)),  # Salicas - San Blas
    46126010: (np.float64(-67.0628), np.float64(-29.3464), np.float64(-66.9852), np.float64(-29.2434)),  # Villa Sanagasta
}

# ---------- 1) REFES publico con coordenadas
log("1) REFES")
f_refes = f"{OUT}/refes_publicos_ubicados.csv"
if not os.path.exists(f_refes):
    URLS = ["http://datos.salud.gob.ar/dataset/336cf4d9-447a-44c4-8e34-0ba1fc293d55/resource/5d5710df-cf3f-4d91-b9c5-aecab1e06018/download/establecimientos-asistenciales-asentados-registro-federal-refes-20241227.xlsx",
            "http://datos.salud.gob.ar/dataset/336cf4d9-447a-44c4-8e34-0ba1fc293d55/resource/5421da9d-007b-46e6-8a24-02e08ce5c8b0/download/establecimientos-asistenciales-asentados-registro-federal-refes-20220404.xlsx"]
    d = None
    for u in URLS:
        r = bajar(u)
        if r is not None:
            d = pd.read_excel(io.BytesIO(r.content)); break
    d.columns = [c.upper() for c in d.columns]
    d = d[d.PROVINCIA_NOMBRE.astype(str).str.upper().str.contains("LA RIOJA")]
    d = d[~d.ORIGEN_FINANCIAMIENTO.astype(str).str.contains("rivad", case=False)].reset_index(drop=True)
    log(f"  {len(d)} establecimientos publicos")
    d["lon"] = np.nan; d["lat"] = np.nan; d["metodo"] = ""
    for i, f in d.iterrows():
        dom, loc, dep = str(f.DOMICILIO), str(f.LOCALIDAD_NOMBRE), str(f.DEPARTAMENTO_NOMBRE)
        # a) Georef: calle y altura
        if any(ch.isdigit() for ch in dom):
            try:
                r = requests.get("https://apis.datos.gob.ar/georef/api/direcciones", headers=H, timeout=60,
                                 params={"direccion": dom, "provincia": "46", "departamento": dep, "localidad": loc, "max": 1})
                x = r.json().get("direcciones", []) if r.status_code == 200 else []
                if x and x[0].get("ubicacion", {}).get("lat") is not None:
                    d.loc[i, ["lon", "lat", "metodo"]] = [x[0]["ubicacion"]["lon"], x[0]["ubicacion"]["lat"], "georef"]
                    continue
            except Exception:
                pass
        # b) OpenStreetMap (Nominatim): por nombre y por direccion; un pedido por segundo
        for q in [f"{f.ESTABLECIMIENTO_NOMBRE}, {loc}, La Rioja, Argentina", f"{dom}, {loc}, La Rioja, Argentina"]:
            try:
                time.sleep(1.1)
                r = requests.get("https://nominatim.openstreetmap.org/search", headers=H, timeout=60,
                                 params={"q": q, "format": "json", "limit": 1, "countrycodes": "ar"})
                x = r.json() if r.status_code == 200 else []
                if x:
                    d.loc[i, ["lon", "lat", "metodo"]] = [float(x[0]["lon"]), float(x[0]["lat"]), "osm " + ("nombre" if q.startswith(str(f.ESTABLECIMIENTO_NOMBRE)) else "direccion")]
                    break
            except Exception:
                pass
        if i % 25 == 0: log(f"  {i}/{len(d)}")
    d.to_csv(f_refes, index=False)
    log(f"  ubicados: {d.lon.notna().sum()} de {len(d)}; {d.metodo.value_counts().to_dict()}")

# ---------- 2) Relieve: Copernicus DEM 30 m (COG, se lee solo la ventana de cada area)
log("2) relieve")
def dem_tiles(b):
    for la in range(math.floor(b[1]), math.floor(b[3]) + 1):
        for lo in range(math.floor(b[0]), math.floor(b[2]) + 1):
            n = f"Copernicus_DSM_COG_10_{'S' if la < 0 else 'N'}{abs(la):02d}_00_{'W' if lo < 0 else 'E'}{abs(lo):03d}_00_DEM"
            yield f"/vsicurl/https://copernicus-dem-30m.s3.amazonaws.com/{n}/{n}.tif"
MEM = []   # archivos en memoria (tienen que seguir abiertos hasta el merge)
def recorte(fuentes, b, salida, nodata=None):
    partes = []
    for u in fuentes:
        try:
            src = rasterio.open(u)
            w = from_bounds(*b, transform=src.transform).round_offsets().round_lengths()
            a = src.read(1, window=w, boundless=True, fill_value=nodata if nodata is not None else 0)
            if a.size == 0: continue
            prof = src.profile.copy()
            prof.update(driver="GTiff", height=a.shape[0], width=a.shape[1], transform=src.window_transform(w), compress="deflate")
            for k in ["tiled", "blockxsize", "blockysize", "interleave"]: prof.pop(k, None)
            m = rasterio.MemoryFile(); MEM.append(m)
            with m.open(**prof) as dst: dst.write(a, 1)
            partes.append(m.open())
        except Exception as e:
            log(f"  sin {u[-60:]}: {type(e).__name__}")
    if not partes: return False
    a, t = merge(partes, bounds=b)
    prof = partes[0].profile.copy(); prof.update(height=a.shape[1], width=a.shape[2], transform=t, compress="deflate")
    with rasterio.open(salida, "w", **prof) as dst: dst.write(a)
    for p_ in partes: p_.close()
    return True
for cod, b in AREAS.items():
    f = f"{OUT}/dem/dem_{cod}.tif"
    if not os.path.exists(f) and recorte(list(dem_tiles(b)), b, f): log(f"  dem {cod}")

# ---------- 3) Agua: JRC Global Surface Water, ocurrencia 1984-2021 (mosaicos de 10 grados)
log("3) agua")
os.makedirs("gsw", exist_ok=True)
for t in ["70W_20S", "70W_30S"]:
    f = f"gsw/occurrence_{t}.tif"
    if not os.path.exists(f):
        r = bajar(f"https://storage.googleapis.com/global-surface-water/downloads2021/occurrence/occurrence_{t}v1_4_2021.tif")
        if r is not None: open(f, "wb").write(r.content); log(f"  {t} {len(r.content)/1e6:.0f} MB")
for cod, b in AREAS.items():
    f = f"{OUT}/agua/agua_{cod}.tif"
    if not os.path.exists(f):
        fu = [f"gsw/occurrence_{t}.tif" for t in ["70W_20S", "70W_30S"] if os.path.exists(f"gsw/occurrence_{t}.tif")]
        if recorte(fu, b, f, nodata=0): log(f"  agua {cod}")

# ---------- 4) Superficie construida 2010 y 2020: JRC GHSL GHS-BUILT-S R2023A, 100 m, Mollweide (mosaicos de 1.000 km)
log("4) superficie construida")
os.makedirs("ghsl", exist_ok=True)
moll = Transformer.from_crs(4326, "ESRI:54009", always_xy=True)
def tiles_moll(b):
    xs, ys = moll.transform([b[0], b[2], b[0], b[2]], [b[1], b[1], b[3], b[3]])
    cs = {int((x + 18041000) // 1000000) + 1 for x in xs}; rs = {int((9000000 - y) // 1000000) + 1 for y in ys}
    return {(r, c) for r in rs for c in cs}
necesarias = set().union(*[tiles_moll(b) for b in AREAS.values()])
log(f"  mosaicos: {sorted(necesarias)}")
for anio in [2010, 2020]:
    for r_, c_ in sorted(necesarias):
        n = f"GHS_BUILT_S_E{anio}_GLOBE_R2023A_54009_100_V1_0_R{r_}_C{c_}"
        f = f"ghsl/{n}.tif"
        if os.path.exists(f): continue
        u = (f"https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/GHSL/GHS_BUILT_S_GLOBE_R2023A/"
             f"GHS_BUILT_S_E{anio}_GLOBE_R2023A_54009_100/V1-0/tiles/{n}.zip")
        r = bajar(u)
        if r is None: continue
        z = zipfile.ZipFile(io.BytesIO(r.content))
        tif = [x for x in z.namelist() if x.endswith(".tif")][0]
        open(f, "wb").write(z.read(tif)); log(f"  {n}")
    for cod, b in AREAS.items():
        f = f"{OUT}/construido/construido{anio}_{cod}.tif"
        if os.path.exists(f): continue
        xs, ys = moll.transform([b[0], b[2], b[0], b[2]], [b[1], b[1], b[3], b[3]])
        bm = (min(xs), min(ys), max(xs), max(ys))
        fu = [f"ghsl/GHS_BUILT_S_E{anio}_GLOBE_R2023A_54009_100_V1_0_R{r_}_C{c_}.tif" for r_, c_ in sorted(tiles_moll(b))]
        fu = [x for x in fu if os.path.exists(x)]
        if fu and recorte(fu, bm, f): log(f"  construido {anio} {cod}")

# ---------- zip
zf = "larioja_salud_relieve.zip"
with zipfile.ZipFile(zf, "w", zipfile.ZIP_DEFLATED) as z:
    for raiz, _, archivos in os.walk(OUT):
        for a in archivos: z.write(os.path.join(raiz, a))
log(f"listo: {zf} {os.path.getsize(zf)/1e6:.1f} MB")
for s in ["dem", "agua", "construido"]: log(f"  {s}: {len(os.listdir(f'{OUT}/{s}'))} archivos (esperados {17 if s != 'construido' else 34})")
try:
    from google.colab import files; files.download(zf)
except Exception:
    pass
