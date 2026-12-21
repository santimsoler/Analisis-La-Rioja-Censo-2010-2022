# ===== CELDA 1b - REDATAM 2010: LAS 7 TABLAS DE EDUCACION QUE FALTAN (toda La Rioja por radio) =====
# Pegar todo en UNA celda de Colab y ejecutar. Tarda unos 15 minutos (7 consultas). Si se corta, volver a ejecutarla.
# En el cuestionario basico estas variables se llaman P1707, P1808, P1909, P2010 y P2212 (no P07 a P12).
# Al final baja larioja_redatam2010_educacion.zip (pocos KB).
!pip -q install playwright pandas lxml html5lib
!playwright install --with-deps chromium > /dev/null

import pandas as pd, io, os, re, json, zipfile
from playwright.async_api import async_playwright
CARPETA = "redatam2010_lrj_educ"; os.makedirs(CARPETA, exist_ok=True)
for f in os.listdir(CARPETA):            # capturas de errores y tablas mal bajadas de una corrida anterior
    p_ = os.path.join(CARPETA, f)
    if f.endswith("_error.png") or f == "fallas.json" or (f.endswith(".csv") and sum(1 for _ in open(p_, encoding="utf-8", errors="ignore")) < 200):
        os.remove(p_)
URL_PROG = "https://redatam.indec.gob.ar/argbin/RpWebStats.exe/CmdSet?BASE=CPV2010B&ITEM=PROGRED&lang=ESP"
DPTOS = [46007, 46014, 46021, 46028, 46035, 46042, 46049, 46056, 46063, 46070, 46077, 46084, 46091, 46098, 46105, 46112, 46119, 46126]


def programa(variable, universo, seleccion):
    l = ["RUNDEF Job", "    SELECTION INLINE,", "     " + seleccion]
    if universo:
        l.append("    UNIVERSE " + universo)
    l += ["", "TABLE TABLE1", "    AS AREALIST", "    OF RADIO, " + variable]
    return "\n".join(l)


async def ejecutar(fr):
    # El formulario tiene un boton oculto "Regresar" antes del de ejecutar: hay que apretar el "Ejecutar"
    # (input id="Submit", el que se uso con Goya). Si no aparece, se busca un boton visible y, si no, se envia el form.
    b = fr.locator("#Submit")
    if await b.count() and await b.first.is_visible():
        await b.first.click(); return
    for sel in ["input[type=submit]", "input[type=button]", "button"]:
        loc = fr.locator(sel)
        for i in range(await loc.count()):
            x = loc.nth(i)
            txt = ((await x.get_attribute("value")) or (await x.inner_text()) or "").lower()
            if await x.is_visible() and re.search(r"ejecut|proces|enviar|submit|aceptar", txt):
                await x.click(); return
    await fr.evaluate("() => document.querySelector('form[name=RpCmdSet], form').submit()")


async def correr(prog, nombre, esperar=420):
    async with async_playwright() as p:
        nav = await p.chromium.launch()
        pag = await nav.new_page()
        await pag.goto(URL_PROG, timeout=180000)
        await pag.wait_for_timeout(4000)
        caja = None
        for fr in pag.frames:
            if await fr.locator("textarea").count():
                caja = fr
                break
        if caja is None:
            await nav.close()
            raise RuntimeError("No encontre la caja del programa")
        await caja.locator("textarea").first.fill(prog)
        await ejecutar(caja)
        tablas = []
        for _ in range(esperar // 5):
            await pag.wait_for_timeout(5000)
            for fr in pag.frames:
                try:
                    h = await fr.content()
                except Exception:
                    continue
                # solo sirve la tabla de resultados (con la columna Codigo y cientos de radios); la pagina tambien
                # muestra el diccionario de variables (unas 80 filas), que no hay que confundir con el resultado
                if "digo" in h and h.count("<tr") > 200:
                    try:
                        tablas += [t for t in pd.read_html(io.StringIO(h)) if len(t) > 200]
                    except ValueError:
                        pass
            if tablas:
                break
        if not tablas:
            await pag.screenshot(path=f"{CARPETA}/{nombre}_error.png", full_page=True)
        await nav.close()
    if not tablas:
        raise RuntimeError("Sin tabla de resultado")
    t = max(tablas, key=len)
    t.to_csv(f"{CARPETA}/{nombre}.csv", index=False)
    return t


consultas = {
    "alfabetismo_10mas": ("PERSONA.P1707", "PERSONA.P03 >= 10"),
    "asistencia_5a9": ("PERSONA.P1808", "PERSONA.P03 >= 5 AND PERSONA.P03 <= 9"),
    "asistencia_6a12": ("PERSONA.P1808", "PERSONA.P03 >= 6 AND PERSONA.P03 <= 12"),
    "asistencia_10a14": ("PERSONA.P1808", "PERSONA.P03 >= 10 AND PERSONA.P03 <= 14"),
    "nivel_20a29": ("PERSONA.P1909", "PERSONA.P03 >= 20 AND PERSONA.P03 <= 29"),
    "completo_20a29": ("PERSONA.P2010", "PERSONA.P03 >= 20 AND PERSONA.P03 <= 29"),
    "computadora_3mas": ("PERSONA.P2212", "PERSONA.P03 >= 3"),
}

MODO = "provincia"; SEL_PROV = "PROV 46"

# 2) todas las consultas
fallas = {}
for nombre, (var, univ) in consultas.items():
    if MODO == "provincia":
        if os.path.exists(f"{CARPETA}/{nombre}.csv"):
            print("ya estaba", nombre); continue
        try:
            t = await correr(programa(var, univ, SEL_PROV), nombre); print("OK ", nombre, t.shape)
        except Exception as e:
            fallas[nombre] = str(e)[:200]; print("ERR", nombre, fallas[nombre])
    else:
        for d in DPTOS:
            n = f"{nombre}__{d}"
            if os.path.exists(f"{CARPETA}/{n}.csv"):
                continue
            try:
                t = await correr(programa(var, univ, f"DPTO {d}"), n); print("OK ", n, t.shape)
            except Exception as e:
                fallas[n] = str(e)[:200]; print("ERR", n, fallas[n])
json.dump(fallas, open(f"{CARPETA}/fallas.json", "w"), indent=1)
print("consultas con error:", len(fallas), "(si hay, volver a ejecutar la celda)")

with zipfile.ZipFile("larioja_redatam2010_educacion.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for f in os.listdir(CARPETA):
        z.write(os.path.join(CARPETA, f), f)
print("LISTO -> larioja_redatam2010_educacion.zip", round(os.path.getsize("larioja_redatam2010_educacion.zip") / 1e6, 1), "MB")
from google.colab import files
try:
    files.download("larioja_redatam2010_educacion.zip")
except Exception as e:
    print("No se pudo bajar automaticamente:", e)
print("Si no se descarga: icono de carpeta a la izquierda -> larioja_redatam2010_educacion.zip -> tres puntitos -> Descargar")
