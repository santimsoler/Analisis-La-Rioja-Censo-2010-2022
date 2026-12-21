# Análisis de los censos 2010 y 2022 — Provincia de La Rioja

Réplica para La Rioja del trabajo hecho para Corrientes (repositorio `An-lisis-Censo-2010-2022`), que a su vez parte de la réplica de "Mapas y Estadísticas de Goya" (Municipalidad de Goya y Universidad de Wisconsin-Madison, 2015). Mismos indicadores, mismas metodologías y los mismos productos, por departamento, por área urbana y para el total provincial.

En La Rioja cada departamento es un municipio (el de Capital se llama La Rioja). Las páginas de ciudad de los atlas son las **17 áreas urbanas** que tienen 2.000 habitantes o más y al menos 3 radios censales: La Rioja, Chilecito, Chamical, Aimogasta, Chepes, Nonogasta, Villa Unión, Olta, Vichigasta, Salicas - San Blas, Milagro, Ulapes, Famatina, Guandacol, Villa Sanagasta, Villa San José de Vinchina y Anillaco (`data/provincias/46/areas_urbanas.csv`, columna `mapa`).

## Código: una sola base para cualquier provincia

La provincia se elige en el archivo `PROVINCIA` (46) o con la variable de entorno `PROV`. `src/provincia.py` define el código, el nombre y la proyección plana para medir distancias y superficies (POSGAR 94, faja Gauss-Krüger 2 para La Rioja, EPSG:22182). Los departamentos se cargan solos de `data/provincias/46/departamentos.csv` y se eligen con `MUNICIPIO=<nombre sin tildes ni espacios>` (por ejemplo `capital`, `chilecito`, `generalfelipevarela`); `MUNICIPIO=provincia` es toda la provincia.

## Orden de ejecución

```
# bases nacionales del censo (microdatos REDATAM convertidos a CSV, pachadotdev/redatam-microdata 2.0.2), en salidas/nacional
NBI_HOGAR=1 python src/replica_wisconsin.py 2010
NBI_HOGAR=1 python src/replica_wisconsin.py 2022
# bases de la provincia: cartografia (CONICET, radios 2010 y 2022), viviendas por gobierno local, localidades y areas urbanas
SHP2010=<radios 2010 nacional> SHP2022=<radios 2022 nacional> python src/base_provincia.py
SHP2022=<radios 2022 nacional> python src/departamentos_provincia.py
# tablas provinciales
python src/resumen_provincia.py          # indicadores de Wisconsin por departamento
python src/social_provincia.py           # informalidad, cobertura, jubilaciones, privacion, etc.
python src/fichas_municipales.py         # ficha de cada municipio 2010-2022
python src/segregacion.py                # disimilitud, Moran y bolsones por area urbana
python src/migracion_localidades.py      # emigracion de cada municipio
# atlas de cada departamento (necesitan los datos de las celdas de Colab)
MUNICIPIO=<departamento> python src/atlas_departamento.py
```

## Datos que se bajan desde Colab

Las celdas están en `colab/` y se pegan en Google Colab:

| Celda | Qué baja |
|---|---|
| `larioja_1_redatam2010_colab.py` y `larioja_1b_...` | Censo 2010 completo por radio (REDATAM INDEC): hace falta para la ciudad de La Rioja, donde el microdato 2010 es una muestra |
| `larioja_2_osm_colab.py` | OpenStreetMap: calles, rutas, ríos, localidades, plazas y referencias |
| `larioja_3_elecciones_salud_escuelas_edificios_colab.py` | Elecciones 2023 por mesa, REFES, escuelas y construcciones (Overture) |
| `larioja_4_escuelas_georef_colab.py` | Escuelas con coordenadas (Georef), por departamento |
| `larioja_5_barrios_colab.py` | Barrios de OpenStreetMap y barrios populares (RENABAP) |
| `larioja_6_salud_relieve_agua_construido_colab.py` | Centros de salud del REFES ubicados por dirección, relieve, agua y superficie construida 2010-2020 |

**Mientras no esté la celda 1**, el censo 2010 de la ciudad de La Rioja sale de la muestra del cuestionario ampliado expandida (`salidas/provincias/46/radios2010_completo.csv` es provisorio para Capital; en los demás departamentos el microdato 2010 ya es completo).

## Primeros resultados

| Área urbana | NBI 2010 | NBI 2022 | Disimilitud 2010 | Disimilitud 2022 | Hogares con NBI en bolsones 2010 | 2022 |
|---|---|---|---|---|---|---|
| La Rioja | 9,7% | 6,7% | 43,6 | 34,4 | 13,3% | 23,5% |
| Chilecito | 9,2% | 7,3% | 21,3 | 15,8 | 0% | 0% |
| Chamical | 12,4% | 10,9% | 25,1 | 18,7 | 0% | 4,3% |
| Aimogasta | 11,9% | 7,8% | 12,1 | 15,4 | 0% | 0% |

La ciudad de La Rioja es más segregada que Goya y Corrientes: el NBI bajó, pero los hogares con NBI se concentran cada vez más en bolsones contiguos. La disimilitud de los pueblos con pocos radios es poco estable.
