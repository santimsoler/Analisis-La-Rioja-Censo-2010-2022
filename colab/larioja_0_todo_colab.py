# ===== LA RIOJA - TODAS LAS CELDAS EN UNA (lanzador) =====
# Pegar en UNA celda de Colab y ejecutar. Baja del repositorio de GitHub las celdas 1 a 7 y las corre una tras otra.
# Tarda varias horas (lo mas largo es el REDATAM 2010). Dejar la pestana de Colab abierta.
# Si se corta, volver a ejecutar: cada celda saltea lo que ya bajo y las que terminaron no se repiten.
# Cada zip se copia a Google Drive (carpeta MyDrive/larioja_colab) apenas esta listo, asi no se pierde si Colab se desconecta.
# Al final baja larioja_todo.zip con todos los zips adentro.
import os, shutil, zipfile, requests

CELDAS = [  # (archivo del repo, zip que deja). Para correr solo algunas, borrar las lineas que no hacen falta.
    ("larioja_3_elecciones_salud_escuelas_edificios_colab.py", "larioja_datos.zip"),
    ("larioja_4_escuelas_georef_colab.py", "larioja_escuelas.zip"),
    ("larioja_7_economia_colab.py", "larioja_economia.zip"),
    ("larioja_6_salud_relieve_agua_construido_colab.py", "larioja_salud_relieve.zip"),
    ("larioja_2_osm_colab.py", "larioja_osm.zip"),
    ("larioja_5_barrios_colab.py", "larioja_barrios.zip"),
    ("larioja_1b_redatam2010_educacion_colab.py", "larioja_redatam2010_educacion.zip"),
    ("larioja_1_redatam2010_colab.py", "larioja_redatam2010.zip"),
]
REPO = "https://raw.githubusercontent.com/santimsoler/Analisis-La-Rioja-Censo-2010-2022/main/colab/"
GUARDAR_EN_DRIVE = True

DRIVE = None
if GUARDAR_EN_DRIVE:
    try:
        from google.colab import drive
        drive.mount("/content/drive")
        DRIVE = "/content/drive/MyDrive/larioja_colab"; os.makedirs(DRIVE, exist_ok=True)
        print("Los zips se van a copiar a", DRIVE)
    except Exception as e:
        print("No se pudo conectar Google Drive (", type(e).__name__, "): los zips quedan solo en Colab")

ip = get_ipython()
estado = {}
for archivo, zf in CELDAS:
    if os.path.exists(zf) or (DRIVE and os.path.exists(f"{DRIVE}/{zf}")):
        if not os.path.exists(zf):
            shutil.copy(f"{DRIVE}/{zf}", zf)
        print(f"\n===== {archivo}: ya estaba ({zf}), se saltea =====")
        estado[archivo] = "ya estaba"
        continue
    print(f"\n===== {archivo} =====", flush=True)
    try:
        r = requests.get(REPO + archivo, timeout=120)
        r.raise_for_status()
        codigo = r.text.replace("files.download(", "(lambda *a, **k: None)(")   # sin una descarga por celda
        res = ip.run_cell(codigo)
        ok = res.success and os.path.exists(zf)
    except Exception as e:
        print("  no se pudo correr:", type(e).__name__, str(e)[:200])
        ok = False
    estado[archivo] = "listo" if ok else "FALLO"
    if ok and DRIVE:
        shutil.copy(zf, f"{DRIVE}/{zf}")
        print(f"  copiado a Drive: {zf}")

print("\n===== RESUMEN =====")
for a, e in estado.items():
    print(f"  {e:10s} {a}")
listos = [zf for _, zf in CELDAS if os.path.exists(zf)]
with zipfile.ZipFile("larioja_todo.zip", "w", zipfile.ZIP_STORED) as z:
    for zf in listos:
        z.write(zf)
print(f"\nLISTO -> larioja_todo.zip {os.path.getsize('larioja_todo.zip') / 1e6:.1f} MB con {len(listos)} zips")
if DRIVE:
    shutil.copy("larioja_todo.zip", f"{DRIVE}/larioja_todo.zip")
    print("Tambien quedo en Google Drive:", f"{DRIVE}/larioja_todo.zip")
try:
    from google.colab import files
    files.download("larioja_todo.zip")
except Exception:
    pass
print("Si no se descarga: icono de carpeta a la izquierda -> larioja_todo.zip -> tres puntitos -> Descargar")
print("Si alguna celda dice FALLO, volver a ejecutar esta celda: repite solo las que faltan.")
