# ===== LA RIOJA - TODAS LAS CELDAS EN UNA (lanzador) =====
# Pegar en UNA celda de Colab y ejecutar. Baja del repositorio de GitHub las celdas 1 a 7 y las corre una tras otra.
# Tarda varias horas (lo mas largo es el REDATAM 2010). Dejar la pestana de Colab abierta.
# Cada zip se baja al celular apenas su celda termina. Si se corta, volver a ejecutar: saltea las celdas que ya terminaron.
import os, requests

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

ip = get_ipython()
estado = {}
for archivo, zf in CELDAS:
    if os.path.exists(zf):
        print(f"\n===== {archivo}: ya estaba ({zf}), se saltea =====")
        estado[archivo] = "ya estaba"
        continue
    print(f"\n===== {archivo} =====", flush=True)
    try:
        r = requests.get(REPO + archivo, timeout=120)
        r.raise_for_status()
        codigo = r.text
        res = await ip.run_cell_async(codigo, transformed_cell=ip.transform_cell(codigo))   # admite celdas con await (REDATAM)
        ok = res.success and os.path.exists(zf)
    except Exception as e:
        print("  no se pudo correr:", type(e).__name__, str(e)[:200])
        ok = False
    estado[archivo] = "listo" if ok else "FALLO"

print("\n===== RESUMEN =====")
for a, e in estado.items():
    print(f"  {e:10s} {a}")
print("Si algun zip no se descargo: icono de carpeta a la izquierda -> el zip -> tres puntitos -> Descargar")
print("Si alguna celda dice FALLO, volver a ejecutar esta celda: repite solo las que faltan.")
