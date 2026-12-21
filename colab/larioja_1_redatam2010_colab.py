# ===== CELDA 1 - CENSO 2010 COMPLETO (REDATAM INDEC, CPV2010B) - TODA LA RIOJA POR RADIO =====
# Pegar todo en UNA celda de Colab y ejecutar. Tarda 1 a 2 horas (unas 50 consultas). Si se corta,
# volver a ejecutar la celda: saltea lo que ya bajo. Al final baja larioja_redatam2010.zip (pocos MB).
# Incluye la inactividad de 18 a 64 (total, varones y mujeres), para los dos criterios de inactividad.
!pip -q install playwright pandas lxml html5lib
!playwright install --with-deps chromium > /dev/null

import pandas as pd, io, os, re, json, zipfile
from playwright.async_api import async_playwright
CARPETA = "redatam2010_lrj"; os.makedirs(CARPETA, exist_ok=True)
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
    "algunbi": ("HOGAR.ALGUNBI", None), "nbi1_vivienda": ("HOGAR.NBI1", None), "nbi2_sanitarias": ("HOGAR.NBI2", None),
    "nbi3_hacinamiento": ("HOGAR.NBI3", None), "nbi4_escolar": ("HOGAR.NBI4", None), "nbi5_subsistencia": ("HOGAR.NBI5", None),
    "conexiones": ("HOGAR.HINCALSERV", None), "hacinamiento_agrupado": ("HOGAR.INDHAC", None),
    "agua_tenencia": ("HOGAR.H1308", None), "agua_procedencia": ("HOGAR.H1409", None), "bano": ("HOGAR.H1510", None),
    "desague": ("HOGAR.H1712", None), "heladera": ("HOGAR.H2819A", None), "computadora": ("HOGAR.H2819B", None),
    "celular": ("HOGAR.H2819C", None), "personas_hogar": ("HOGAR.TOTPERS", None), "tipo_vivienda": ("HOGAR.HV01", None),
    "hogares_por_vivienda": ("VIVIENDA.TOTHOG", None), "recoleccion": ("VIVIENDA.CC7", None), "transporte": ("VIVIENDA.CC8", None),
    "pavimento": ("VIVIENDA.CC13", None), "boca_tormenta": ("VIVIENDA.CC14", None), "alumbrado": ("VIVIENDA.CC15", None),
    "sexo": ("PERSONA.P02", None), "edad_quinquenal": ("PERSONA.EDADQUI", None),
    "edad_quinq_varones": ("PERSONA.EDADQUI", "PERSONA.P02 = 1"),
    "condact": ("PERSONA.CONDACT", "PERSONA.P03 >= 14"),
    "condact_varones": ("PERSONA.CONDACT", "PERSONA.P03 >= 14 AND PERSONA.P02 = 1"),
    "condact_mujeres": ("PERSONA.CONDACT", "PERSONA.P03 >= 14 AND PERSONA.P02 = 2"),
    "condact_20a24": ("PERSONA.CONDACT", "PERSONA.P03 >= 20 AND PERSONA.P03 <= 24"),
    "condact_25a29": ("PERSONA.CONDACT", "PERSONA.P03 >= 25 AND PERSONA.P03 <= 29"),
    "condact_30a34": ("PERSONA.CONDACT", "PERSONA.P03 >= 30 AND PERSONA.P03 <= 34"),
    "condact_25a54": ("PERSONA.CONDACT", "PERSONA.P03 >= 25 AND PERSONA.P03 <= 54"),
    "condact_25a54_varones": ("PERSONA.CONDACT", "PERSONA.P03 >= 25 AND PERSONA.P03 <= 54 AND PERSONA.P02 = 1"),
    "condact_25a54_mujeres": ("PERSONA.CONDACT", "PERSONA.P03 >= 25 AND PERSONA.P03 <= 54 AND PERSONA.P02 = 2"),
    "condact_18a64": ("PERSONA.CONDACT", "PERSONA.P03 >= 18 AND PERSONA.P03 <= 64"),
    "condact_18a64_varones": ("PERSONA.CONDACT", "PERSONA.P03 >= 18 AND PERSONA.P03 <= 64 AND PERSONA.P02 = 1"),
    "condact_18a64_mujeres": ("PERSONA.CONDACT", "PERSONA.P03 >= 18 AND PERSONA.P03 <= 64 AND PERSONA.P02 = 2"),
    "alfabetismo_10mas": ("PERSONA.P1707", "PERSONA.P03 >= 10"),
    "asistencia_5a9": ("PERSONA.P1808", "PERSONA.P03 >= 5 AND PERSONA.P03 <= 9"),
    "asistencia_6a12": ("PERSONA.P1808", "PERSONA.P03 >= 6 AND PERSONA.P03 <= 12"),
    "asistencia_10a14": ("PERSONA.P1808", "PERSONA.P03 >= 10 AND PERSONA.P03 <= 14"),
    "nivel_20a29": ("PERSONA.P1909", "PERSONA.P03 >= 20 AND PERSONA.P03 <= 29"),
    "completo_20a29": ("PERSONA.P2010", "PERSONA.P03 >= 20 AND PERSONA.P03 <= 29"),
    "computadora_3mas": ("PERSONA.P2212", "PERSONA.P03 >= 3"),
    "pob_0a14": ("PERSONA.P02", "PERSONA.P03 <= 14"),
    "pob_60mas": ("PERSONA.P02", "PERSONA.P03 >= 60"),
    "mni_20a29": ("PERSONA.MNI", "PERSONA.P03 >= 20 AND PERSONA.P03 <= 29"),
    "pob_en_hogares": ("PERSONA.P02", "HOGAR.TOTPERS >= 1"),
    "pob_nbi": ("PERSONA.P02", "HOGAR.ALGUNBI = 1"),
    "pob_0a14_nbi": ("PERSONA.P02", "HOGAR.ALGUNBI = 1 AND PERSONA.P03 <= 14"),
}

# 1) prueba: toda la provincia de una vez (si ya estaba de una corrida anterior, no se repite). Si la pagina no acepta la provincia entera, se va departamento por departamento
SEL_PROV = "PROV 46"
if os.path.exists(f"{CARPETA}/prueba_nbi1.csv"):
    MODO = "provincia"
elif any("__" in f for f in os.listdir(CARPETA)):
    MODO = "departamentos"
else:
  try:
    t = await correr(programa("HOGAR.NBI1", None, SEL_PROV), "prueba_nbi1")
    print("PRUEBA OK con la provincia entera:", t.shape)
    MODO = "provincia"
  except Exception as e:
    print("La provincia entera no anduvo (", str(e)[:150], ")")
    # la misma consulta solo para Goya, que es la que funciono antes: si esto tambien falla, el problema es la pagina
    t = await correr(programa("HOGAR.NBI1", None, "DPTO 46014"), "prueba_capital")
    print("Con un departamento si anda:", t.shape, "-> voy departamento por departamento (tarda mas)")
    MODO = "departamentos"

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

with zipfile.ZipFile("larioja_redatam2010.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for f in os.listdir(CARPETA):
        z.write(os.path.join(CARPETA, f), f)
print("LISTO -> larioja_redatam2010.zip", round(os.path.getsize("larioja_redatam2010.zip") / 1e6, 1), "MB")
from google.colab import files
try:
    files.download("larioja_redatam2010.zip")
except Exception as e:
    print("No se pudo bajar automaticamente:", e)
print("Si no se descarga: icono de carpeta a la izquierda -> larioja_redatam2010.zip -> tres puntitos -> Descargar")
