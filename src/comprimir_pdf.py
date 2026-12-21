# -*- coding: utf-8 -*-
"""Achica un atlas: pasa a JPEG las imagenes de mapa que deja mapas_goya.py con RASTER=1 (los textos siguen como texto).
Uso: python src/comprimir_pdf.py entrada.pdf salida.pdf [calidad]"""
import sys, io, zlib
import pikepdf
from PIL import Image
ent, sal = sys.argv[1], sys.argv[2]
q = int(sys.argv[3]) if len(sys.argv) > 3 else 72
pdf = pikepdf.open(ent)
for pg in pdf.pages:
    for nombre, im in list(pg.images.items()):
        pi = pikepdf.PdfImage(im)
        if pi.width * pi.height < 200_000 or im.get("/SMask") is not None and False:
            continue
        try:
            img = pi.as_pil_image().convert("RGB")
        except Exception:
            continue
        b = io.BytesIO(); img.save(b, "JPEG", quality=q, optimize=True)
        im.write(b.getvalue(), filter=pikepdf.Name.DCTDecode)
        im.ColorSpace = pikepdf.Name.DeviceRGB; im.BitsPerComponent = 8
        for k in ("/DecodeParms", "/SMask"):
            if k in im:
                del im[k]
pdf.save(sal, compress_streams=True)
