# ===== CELDA 3 - LA RIOJA: elecciones 2023 por mesa, salud (REFES), escuelas (Georef) y construcciones (Overture) =====
# Pegar en UNA celda de Colab y ejecutar. Tarda 30 a 60 minutos (lo mas lento son las construcciones).
# Si se corta, volver a ejecutar: saltea lo que ya bajo. Al final baja larioja_datos.zip (alrededor de 30 MB).
import subprocess, sys, io, os, time, zipfile, requests, urllib3
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "overturemaps", "geopandas", "pyarrow"], check=False)
import pandas as pd
urllib3.disable_warnings()

OUT = "larioja_datos"; os.makedirs(OUT, exist_ok=True)
H = {"User-Agent": "Mozilla/5.0 (investigacion censo La Rioja)"}
W, S, E, N = -69.76, -32.1, -65.31, -27.65          # provincia de La Rioja con margen
LOG = []
def log(m): print(m, flush=True); LOG.append(str(m))

def bajar(url, intentos=3, **kw):
    for u in [url, url.replace("http://", "https://")]:
        for i in range(intentos):
            try:
                # datos.salud.gob.ar tiene el certificado vencido: se baja sin verificarlo (son datos publicos)
                r = requests.get(u, headers=H, timeout=900, verify=("salud.gob.ar" not in u), **kw)
                if r.status_code == 200 and len(r.content) > 1000: return r
                log(f"  {r.status_code} {u[:100]}")
            except Exception as e:
                log(f"  error {type(e).__name__} {u[:100]}")
            time.sleep(5 * (i + 1))
    return None

def es_prov(df):
    txt = df.astype(str).apply(lambda c: c.str.upper())
    return txt.apply(lambda c: c.str.contains("LA RIOJA", na=False)).any(axis=1)

# ---------- 1) Resultados 2023 por mesa, cargo presidente: generales y balotaje (toda la provincia)
log("1) Resultados electorales 2023")
ZIPS = {"generales": "https://www.argentina.gob.ar/sites/default/files/2023_generales_1.zip",
        "segundavuelta": "https://www.argentina.gob.ar/sites/default/files/2023_segundavuelta.zip"}
for nom, url in ZIPS.items():
    destino = f"{OUT}/presidente2023_{nom}_larioja.csv"
    if os.path.exists(destino): log(f"  ya estaba {nom}"); continue
    r = bajar(url)
    if r is None: continue
    z = zipfile.ZipFile(io.BytesIO(r.content))
    for n in z.namelist():
        if n.lower().endswith(".csv") and "resultado" in n.lower():
            partes = []
            for ch in pd.read_csv(z.open(n), dtype=str, chunksize=1_000_000):
                m = ch.distrito_nombre.str.upper().str.contains("LA RIOJA", na=False) & \
                    ch.cargo_nombre.str.upper().str.contains("PRESIDENTE", na=False)
                partes.append(ch[m])
            g = pd.concat(partes); g.to_csv(destino, index=False)
            log(f"  {nom}: {len(g)} filas | mesas {g.mesa_id.nunique()} | secciones {g.seccion_nombre.nunique()} | circuitos {g.circuito_id.nunique()}")

# ---------- 2) REFES (establecimientos de salud) de La Rioja
log("2) REFES")
REFES = ["http://datos.salud.gob.ar/dataset/336cf4d9-447a-44c4-8e34-0ba1fc293d55/resource/5d5710df-cf3f-4d91-b9c5-aecab1e06018/download/establecimientos-asistenciales-asentados-registro-federal-refes-20241227.xlsx",
         "http://datos.salud.gob.ar/dataset/336cf4d9-447a-44c4-8e34-0ba1fc293d55/resource/5421da9d-007b-46e6-8a24-02e08ce5c8b0/download/establecimientos-asistenciales-asentados-registro-federal-refes-20220404.xlsx"]
if not os.path.exists(f"{OUT}/refes_larioja.csv"):
    for url in REFES:
        r = bajar(url)
        if r is None: continue
        d = max(pd.read_excel(io.BytesIO(r.content), sheet_name=None, dtype=str).values(), key=len)
        d[es_prov(d)].to_csv(f"{OUT}/refes_larioja.csv", index=False)
        log(f"  {url.split('/')[-1]}: La Rioja {int(es_prov(d).sum())} establecimientos")
        break

# ---------- 3) Escuelas con coordenadas (Georef) de La Rioja
log("3) Escuelas Georef")
if not os.path.exists(f"{OUT}/georef_escuelas_larioja.csv"):
    filas, inicio = [], 0
    while True:
        r = bajar("https://apis.datos.gob.ar/georef/api/establecimientos-educativos",
                  params={"provincia": "la rioja", "max": 5000, "inicio": inicio})
        if r is None: break
        js = r.json(); lote = js.get("establecimientos_educativos", js.get("establecimientos", []))
        filas += lote; inicio += len(lote)
        if not lote or inicio >= js.get("total", 0): break
    if filas:
        pd.json_normalize(filas).to_csv(f"{OUT}/georef_escuelas_larioja.csv", index=False)
    log(f"  {len(filas)} escuelas")

# ---------- 4) Construcciones (Overture Maps: Google + Microsoft + OpenStreetMap), solo centroide y superficie
log("4) Construcciones")
if not os.path.exists(f"{OUT}/construcciones_larioja.csv.gz"):
    import geopandas as gpd
    try:
        subprocess.run(["overturemaps", "download", f"--bbox={W},{S},{E},{N}", "-f", "geoparquet",
                        "--type=building", "-o", "lrj_overture.parquet"], check=True, timeout=7200)
        g = gpd.read_parquet("lrj_overture.parquet").set_crs(4326, allow_override=True)
        gm = g.to_crs(22185); c = gm.geometry.centroid.to_crs(4326)
        d = pd.DataFrame({"lon": c.x.round(6), "lat": c.y.round(6), "m2": gm.geometry.area.round(0).astype("int32")})
        d.to_csv(f"{OUT}/construcciones_larioja.csv.gz", index=False, compression="gzip")
        log(f"  {len(d)} construcciones")
    except Exception as e:
        log(f"  Overture fallo: {type(e).__name__} {e}")

open(f"{OUT}/log.txt", "w").write("\n".join(LOG))
with zipfile.ZipFile("larioja_datos.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for f in os.listdir(OUT): z.write(os.path.join(OUT, f), f)
print("\nLISTO -> larioja_datos.zip", round(os.path.getsize("larioja_datos.zip") / 1e6, 1), "MB")
from google.colab import files
try:
    files.download("larioja_datos.zip")
except Exception as e:
    print("No se pudo bajar automaticamente:", e)
print("Si no se descarga: icono de carpeta a la izquierda -> larioja_datos.zip -> tres puntitos -> Descargar")
