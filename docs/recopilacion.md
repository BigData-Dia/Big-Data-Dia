# Recopilación y organización del dataset

Revisión del 03/12/2026. Este documento describe exclusivamente la captura del formato nuevo `20261201T185146.054647Z`. Los archivos antiguos de noviembre se mantienen como históricos y no se mezclan con esta evidencia.

## Obtención

`scripts/1_ingesta.py` consulta el menú de DIA en `/api/v1/common-aggregator/menu-data` y los productos en `/api/v1/plp-back/l1/all/{category_id}/reduced`, recorriendo subcategorías y páginas. La captura comenzó el 01/12/2026 a las 18:51:46 UTC y finalizó a las 19:00:38 UTC. No se ha confirmado un código postal concreto.

Los metadatos indican `status: complete`, 265 subcategorías previstas y obtenidas, 486 peticiones con HTTP 200 y ningún error general. Los 265 archivos contienen 7.298 apariciones y 5.618 productos distintos por `id`. El estado indica que terminó el alcance controlado por el script; no garantiza todo el surtido nacional ni una instantánea simultánea.

## Archivos y repetición

En `data/raw/20261201T185146.054647Z/` se conservan `categories.json`, `metadata.json` y `categories/<id>-<nombre>.json`. El conjunto JSON ocupa 4.833.639 bytes. JSON conserva listas y objetos y resulta adecuado para este volumen; un histórico con consultas frecuentes puede requerir otro almacenamiento.

**Limitación de conservación:** la ingesta actual adapta el menú y selecciona campos de productos antes de guardarlos. Estos archivos son los resultados de esa adaptación, no copias íntegras de las respuestas HTTP. No conservan promociones, indicadores Club, precio tachado ni stock. Para recuperar esa información y cumplir la conservación íntegra de originales debe revisarse la ingesta; los archivos existentes no permiten reconstruir campos omitidos.

Desde la raíz, con Python y requests: `python -m pip install requests` y `python scripts/1_ingesta.py`. El script consulta la web y crea una captura nueva. Su configuración incluye `TIMEOUT = (10, 30)`, `PAUSE = 1` y `MAX_PAGES = 100`. La evidencia de ejecución disponible son los archivos y metadatos; no se atribuye a esta revisión una descarga nueva.

## Estructura

Cada elemento de `products` representa una aparición del producto en una subcategoría. `id` identifica el producto; la pareja archivo y posición identifica la aparición. Son datos semiestructurados con categorías anidadas.

| Campo dentro de `products[]` | Significado | Tipo y unidad |
|---|---|---|
| `id` | Identificador del producto. | Texto, incluidos sufijos de pack. |
| `display_name` | Nombre comercial. | Texto. |
| `price` | Precio publicado del producto completo. | Decimal, euros según `currency`. |
| `price_per_unit` | Precio por unidad de referencia. | Decimal, euros por `measure_unit`. |
| `measure_unit` | Unidad del precio de referencia. | Texto: KILO, LITRO, UNIDAD y otras. |

La categoría se conserva en `categories` de cada producto. `cantidad_contenido` puede ser nula y `unidad_contenido` reproduce la medida de referencia: hay que comprobar su compatibilidad con la cantidad. La fecha de obtención está en `metadata.json`, no es una fecha de actualización del producto.

## Revisión de 20 registros

El 03/12/2026 se inspeccionó una muestra reproducible con `random.Random(42).sample(lista, 20)`: archivos de `categories/` ordenados por nombre, productos en orden original. Posiciones desde cero en `products`:

| Archivo en `categories/` | Posición | ID |
|---|---:|---|
| `L2272-lasana_y_canelones.json` | 11 | `16263` |
| `L2055-huevos.json` | 5 | `274540` |
| `L2013-vacuno.json` | 12 | `309666` |
| `L2306-suavizantes_y_cuidado_de_la_ropa.json` | 7 | `300985` |
| `L2107-agua.json` | 18 | `47770P6` |
| `L2096-aceitunas.json` | 6 | `116850` |
| `L2088-natillas_flan_y_arroz_con_leche.json` | 11 | `76114` |
| `L2063-chocolatinas_y_bombones.json` | 43 | `300055` |
| `L2303-mejor_valorados.json` | 28 | `130617` |
| `L2051-leche.json` | 36 | `34578P6` |
| `L2287-naranja.json` | 4 | `109413` |
| `L2306-suavizantes_y_cuidado_de_la_ropa.json` | 0 | `300986` |
| `L2217-bebidas_energeticas.json` | 6 | `207358` |
| `L2046-aceites.json` | 23 | `280364` |
| `L2230-carnes_pescados_y_mariscos.json` | 17 | `266548` |
| `L2154-desodorantes.json` | 25 | `274587` |
| `L2019-fresco.json` | 4 | `304867` |
| `L2017-hamburguesas.json` | 4 | `311341` |
| `L2048-ajo_sal_y_pimienta.json` | 24 | `307238` |
| `L2085-kefir_y_postres_vegetales.json` | 20 | `313226` |

Observaciones limitadas a esta muestra:

1. Hay 12 cantidades nulas; no se sustituyen por cero.
2. Las unidades observadas son 100 ML., DOCENA, KILO, LAVADO, LITRO. Requieren reglas de equivalencia; no todas pueden reducirse directamente a kg o litros.
3. Aparecen identificadores de pack como `47770P6` y `34578P6`. No se elimina el sufijo: debe comprobarse cómo representa el nombre el contenido total.

La comparación de precios entre supermercados puede distorsionarse si se comparan packs y productos individuales como equivalentes. Las preguntas sobre promociones no pueden responderse con los campos que conserva esta ingesta. No se generaliza la muestra al catálogo; los recuentos completos están en [Preparación](preparacion.md).

## Próximos pasos

Acordar equivalencias entre productos de otros supermercados mediante nombre, cantidad, unidad y presentación; el ID interno solo permite seguir productos de DIA. La preparación normaliza cantidades, interpreta packs finales inequívocos y conserva las cantidades desconocidas como nulas. Queda revisar su exactitud y la conservación de respuestas completas. Proponemos captura semanal del alcance completo y carga incremental del histórico. Se reconocerá el producto por `id`, detectando nuevos identificadores y diferencias de valores respecto de una captura comparable. Sin fecha de modificación, se usará la fecha de obtención de los metadatos como observación. Esa estrategia sigue propuesta: el guardado actual produce archivos por captura y no implementa una carga histórica incremental.

[Preparación, diagnóstico y validación](preparacion.md) · [Inicio](../README.md)
