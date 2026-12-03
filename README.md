# Análisis de productos y precios de DIA

Proyecto de recopilación y preparación del catálogo online de DIA. Documentación revisada el 03/12/2026 para el código nuevo, con referencia a la captura `20261201T185146.054647Z`. Los datos históricos de noviembre no se usan como resultados de este proceso.

## Documentación

- [Recopilación y organización](docs/recopilacion.md).
- [Diseño, diagnóstico, transformación y guardado: tareas 3.1–3.4](docs/preparacion.md).

## Estado comprobado

| Elemento | Resultado |
|---|---|
| Captura actual | 01/12/2026; 265 archivos de subcategoría y metadatos `complete`. |
| Datos recopilados | 7.298 apariciones, 5.618 productos distintos por ID. |
| Productos preparados | 5.618 productos que reúnen 7.298 apariciones válidas. |
| Apartados | 0 apariciones; 1.680 apariciones adicionales agrupadas. |
| Formato de salida | Tres tablas Parquet: productos, apartados y procedencias. |

La transformación y el guardado comparten reglas; se verifican controles previos, error intencionado, repetición desde RAW y recuperación de Parquet. Hay 151 productos con contenido desconocido: se conservan con cantidad y unidad nulas. Las limitaciones de conservación de la ingesta permanecen documentadas.

## Organización y ejecución

```text
scripts/1_ingesta.py          Captura y adaptación de respuestas de DIA
scripts/2_diagnostico.py      Diagnóstico del formato nuevo con pandas
scripts/3_transformacion.py   Preparación del formato nuevo sin guardar
scripts/4_guardado.py         Preparación del formato nuevo y guardado Parquet
data/raw/<captura>/           Menú, metadatos y archivos por subcategoría
data/processed/parquet/dia/<captura>/
    productos.parquet
    apartados.parquet
    procedencias.parquet
```

Desde la raíz del proyecto:

```powershell
python -m pip install requests pandas pyarrow
python scripts/2_diagnostico.py
python scripts/3_transformacion.py 20261201T185146.054647Z
python scripts/4_guardado.py 20261201T185146.054647Z
```

El diagnóstico selecciona la captura más reciente compatible; fijar CAPTURA para una concreta. Transformación y guardado permiten indicar la captura como argumento. El guardado repite las comprobaciones y regenera los resultados; `--salida <carpeta>` permite un destino alternativo. La descarga `python scripts/1_ingesta.py` es independiente y consulta la web.

## Campos y preguntas

La salida actual contiene `producto_id`, `nombre`, `marca`, `categorias`, `imagen_url`, `precio_centimos`, `unidad_contenido` y `cantidad_contenido`. Las procedencias enlazan los productos con archivo y posición RAW. Productos conserva además fecha UTC, supermercado, moneda y origen de la cantidad (ingesta, nombre o desconocido).

El objetivo inmediato es preparar productos y precios comparables con otros supermercados. Para analizar cambios temporales hacen falta capturas compatibles adicionales; para cruzar supermercados se necesitan equivalencias, no igualdad de sus IDs. La ingesta actual no conserva promociones, precio tachado ni indicadores Club, por lo que esas preguntas quedan pendientes de recuperar los campos.

## Cobertura y conservación

Fuente: catálogo online español de [DIA](https://www.dia.es/). No se ha confirmado un código postal o surtido local. `complete` se limita al alcance que controla el script; no acredita el catálogo nacional ni disponibilidad real.

Los JSON en `raw` ya contienen una selección y adaptación de campos; no son las respuestas HTTP íntegras. Esta limitación de conservación debe corregirse en la ingesta. Las condiciones de extracción, reutilización y redistribución siguen pendientes de revisión. No se han realizado las tareas 4.1 ni 4.2.
