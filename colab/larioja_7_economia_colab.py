# ===== CELDA 7 - LA RIOJA: DATOS ECONOMICOS =====
# Pegar en UNA celda de Colab y ejecutar. Tarda 15 a 40 minutos. Si se corta, volver a ejecutar: saltea lo que ya bajo.
# Al final baja larioja_economia.zip. Baja:
#  1) CEP XXI: establecimientos productivos formales con coordenadas (La Rioja) y empleo por departamento y actividad.
#  3) BCRA: depositos y prestamos por localidad (series trimestrales), los anos 2010, 2022 y el ultimo.
#  4) Overture Maps: comercios y servicios (places) de la provincia.
import subprocess, sys, os, io, re, time, json, zipfile, requests, urllib3
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "overturemaps", "geopandas", "pyarrow", "openpyxl", "xlrd"], check=False)
import pandas as pd
urllib3.disable_warnings()

OUT = "larioja_economia"; os.makedirs(OUT, exist_ok=True)
H = {"User-Agent": "Mozilla/5.0 (investigacion censo La Rioja)"}
W, S, E, N = -69.76, -32.10, -65.31, -27.65          # provincia de La Rioja con margen
PROV = 46
def log(m): print(m, flush=True)
def bajar(url, intentos=3, **kw):
    for i in range(intentos):
        try:
            r = requests.get(url, headers=H, timeout=900, verify=False, **kw)
            if r.status_code == 200 and len(r.content) > 500: return r
            log(f"  {r.status_code} {url[:110]}")
        except Exception as e:
            log(f"  error {type(e).__name__} {url[:110]}")
        time.sleep(5 * (i + 1))
    return None

# ---------- 1) CEP XXI: establecimientos productivos
log("1) CEP XXI establecimientos")
CEP = "https://cdn.produccion.gob.ar/cdn-cep/establecimientos-productivos/"
for nom in ["distribucion_establecimientos_productivos_sexo.csv", "actividades_establecimientos.csv",
            "Datos_por_departamento_y_actividad.csv", "codigo_departamento_provincia.csv",
            "Metodologia_establecimiento_productivos.pdf"]:
    f = f"{OUT}/cep_{nom}"
    if os.path.exists(f): continue
    r = bajar(CEP + nom)
    if r is None: continue
    if nom.startswith("distribucion"):          # el archivo nacional es grande: se guarda solo La Rioja
        d = pd.read_csv(io.BytesIO(r.content), low_memory=False)
        col = next((c for c in d.columns if "provincia" in c.lower() and "id" in c.lower()), None) or \
              next((c for c in d.columns if "provincia" in c.lower()), None)
        if col is not None and pd.api.types.is_numeric_dtype(d[col]):
            d = d[d[col] == PROV]
        elif col is not None:
            d = d[d[col].astype(str).str.upper().str.contains("LA RIOJA")]
        else:
            lat = next(c for c in d.columns if c.lower().startswith("lat")); lon = next(c for c in d.columns if c.lower().startswith("lon"))
            d = d[d[lat].between(S, N) & d[lon].between(W, E)]
        d.to_csv(f, index=False); log(f"  {nom}: {len(d)} establecimientos de La Rioja; columnas: {list(d.columns)}")
    elif nom.startswith("Datos_por_departamento"):
        d = pd.read_csv(io.BytesIO(r.content), low_memory=False)
        col = next((c for c in d.columns if "depto" in c.lower() or "departamento" in c.lower()), None)
        if col is not None:
            d = d[d[col].astype(str).str.zfill(5).str.startswith(f"{PROV:02d}")]
        d.to_csv(f, index=False); log(f"  {nom}: {len(d)} filas; columnas: {list(d.columns)}")
    else:
        open(f, "wb").write(r.content); log(f"  {nom}")

# ---------- 3) BCRA: depositos y prestamos por localidad
log("3) BCRA por localidad")
PAG = "https://www.bcra.gob.ar/depositos-y-otros-pasivos-de-las-entidades-financieras/"
if not os.path.exists(f"{OUT}/bcra_links.json"):
    links = []
    r = bajar(PAG)
    if r is not None:
        for u in re.findall(r'(?:href|value|data-url)="([^"]+)"', r.text):
            if re.search(r"loc", u, re.I) and re.search(r"\.(xls|xlsx|xlsm|zip|txt)$", u, re.I):
                links.append(u if u.startswith("http") else "https://www.bcra.gob.ar" + ("" if u.startswith("/") else "/") + u)
    json.dump(sorted(set(links)), open(f"{OUT}/bcra_links.json", "w"), indent=1)
    log(f"  {len(set(links))} archivos por localidad en la pagina")
links = json.load(open(f"{OUT}/bcra_links.json"))
anios = sorted({int(a) for u in links for a in re.findall(r"(19\d\d|20\d\d)", u)})
quiero = {2010, 2022, max(anios)} if anios else set()
for u in links:
    a = re.findall(r"(19\d\d|20\d\d)", u)
    if a and int(a[-1]) not in quiero: continue
    f = f"{OUT}/bcra_" + u.split("/")[-1]
    if os.path.exists(f): continue
    r = bajar(u)
    if r is not None: open(f, "wb").write(r.content); log(f"  {u.split('/')[-1]}")
if not links:
    log("  No se encontraron los archivos por localidad en la pagina del BCRA: anotar el link del boton 'Descargar' de 'Por localidad' y pasarmelo.")

# ---------- 4) Overture: comercios y servicios
log("4) Overture places")
if not os.path.exists(f"{OUT}/places_larioja.csv.gz"):
    try:
        subprocess.run(["overturemaps", "download", f"--bbox={W},{S},{E},{N}", "-f", "geoparquet", "--type=place",
                        "-o", "lrj_places.parquet"], check=True, timeout=5400)
        import geopandas as gpd
        g = gpd.read_parquet("lrj_places.parquet")
        def prim(c):                     # struct de Overture: dict, o lista de pares (clave, valor)
            if c is None: return None
            if isinstance(c, dict): return c.get("primary")
            try: return dict(c).get("primary")
            except Exception: return None
        cat = None
        for c_ in ["basic_category", "taxonomy", "categories"]:   # el nombre del campo cambio entre versiones
            if c_ in g:
                cat = g[c_] if c_ == "basic_category" else g[c_].apply(prim)
                if cat.notna().any(): break
        nom = g["names"].apply(prim) if "names" in g else None
        d = pd.DataFrame({"nombre": nom, "categoria": cat, "confianza": g.get("confidence"),
                          "lon": g.geometry.x.round(6), "lat": g.geometry.y.round(6)})
        d.to_csv(f"{OUT}/places_larioja.csv.gz", index=False, compression="gzip"); log(f"  {len(d)} lugares")
    except Exception as e:
        log(f"  Overture places fallo: {type(e).__name__} {str(e)[:150]}")

# ---------- zip
zf = "larioja_economia.zip"
with zipfile.ZipFile(zf, "w", zipfile.ZIP_DEFLATED) as z:
    for a in os.listdir(OUT): z.write(os.path.join(OUT, a))
log(f"\nLISTO -> {zf} {os.path.getsize(zf) / 1e6:.1f} MB")
for a in sorted(os.listdir(OUT)): log(f"  {a}  {os.path.getsize(os.path.join(OUT, a)) / 1e6:.2f} MB")
try:
    from google.colab import files; files.download(zf)
except Exception:
    pass
print("Si no se descarga: icono de carpeta a la izquierda -> larioja_economia.zip -> tres puntitos -> Descargar")
