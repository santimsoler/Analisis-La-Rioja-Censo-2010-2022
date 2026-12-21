# ===== CELDA 4 - ESCUELAS CON COORDENADAS (Georef) - LOS 18 DEPARTAMENTOS DE LA RIOJA =====
# Usa la misma consulta que funciono con Goya (api v2.0, provincia + departamento). Tarda 2 a 5 minutos.
# Al final baja larioja_escuelas.zip (menos de 1 MB).
import os, time, json, zipfile, requests
OUT = "larioja_escuelas"; os.makedirs(OUT, exist_ok=True)
H = {"User-Agent": "Mozilla/5.0 (investigacion censo La Rioja)"}
DPTOS = ['Arauco', 'Capital', 'Castro Barros', 'General Felipe Varela', 'Chamical', 'Chilecito', 'Famatina', 'Ángel Vicente Peñaloza', 'General Belgrano', 'General Juan Facundo Quiroga', 'General Lamadrid', 'General Ortiz de Ocampo', 'General San Martín', 'Vinchina', 'Independencia', 'Rosario Vera Peñaloza', 'San Blas de Los Sauces', 'Sanagasta']
URLS = ["https://apis.datos.gob.ar/georef/api/v2.0/establecimientos-educativos",
        "https://apis.datos.gob.ar/georef/api/establecimientos-educativos"]
total = 0
for d in DPTOS:
    f = f"{OUT}/georef_{d.replace(' ', '_')}.json"
    if os.path.exists(f):
        print("ya estaba", d); continue
    ok = False
    for url in URLS:
        for i in range(3):
            try:
                r = requests.get(url, params={"provincia": "La Rioja", "departamento": d, "max": 5000}, headers=H, timeout=120)
                if r.status_code == 200:
                    js = r.json(); n = len(js.get("establecimientos_educativos", js.get("establecimientos", [])))
                    open(f, "w").write(r.text); print(f"{d:22s} {n} escuelas"); total += n; ok = True
                    break
                print("   ", r.status_code, url.split("/api/")[1], d)
            except Exception as e:
                print("   ", type(e).__name__, d)
            time.sleep(3 * (i + 1))
        if ok:
            break
    if not ok:
        print(d, "FALLO (volver a ejecutar la celda)")
print("escuelas bajadas en esta corrida:", total)
with zipfile.ZipFile("larioja_escuelas.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for f in os.listdir(OUT):
        z.write(os.path.join(OUT, f), f)
from google.colab import files
try:
    files.download("larioja_escuelas.zip")
except Exception as e:
    print("No se pudo bajar automaticamente:", e)
print("Si no se descarga: icono de carpeta a la izquierda -> larioja_escuelas.zip -> tres puntitos -> Descargar")
