# Preparación de los datos

Documento actualizado el 03/12/2026 para el formato nuevo de DIA. El alcance es exclusivamente la captura `20261201T185146.054647Z`. Las cifras y estructuras de noviembre no se utilizan como evidencias de esta versión. Los apartados siguientes distinguen el resultado implementado de los requisitos pendientes.

## 1. Entender (Tarea 3.1)

**Pregunta de trabajo:** ¿qué productos, precios y cantidades podemos preparar de la captura actual para una comparación posterior entre supermercados?

**Datos necesarios:** identificador, nombre, marca, categorías, imagen, precio publicado, cantidad y unidad, más la identidad de la captura y la procedencia. La comparación temporal necesita otra captura del mismo formato; la comparación entre supermercados necesita acordar productos equivalentes, pues sus identificadores son internos.

### 1.1. Unidad de observación, claves y alcance

El RAW actual contiene una aparición por producto y subcategoría en `categories/<id>-<nombre>.json`, dentro de `products`. La preparación agrupa las apariciones válidas en una fila por producto dentro de cada captura.

| Tabla actual | Qué representa una fila | Clave candidata |
|---|---|---|
| `productos.parquet` | Un producto preparado de la captura. | `producto_id`, dentro de su carpeta de captura. |
| `apartados.parquet` | Una aparición excluida, conservando el dato recibido y su motivo. | `archivo_origen` + `registro_origen`. |
| `procedencias.parquet` | Una aparición válida que contribuye a un producto preparado. | `archivo_origen` + `registro_origen`; `producto_id` enlaza con productos. |

Al combinar capturas o supermercados deberá añadirse esa identidad a las claves. La salida conserva `supermercado` y `fecha_captura` (UTC); la clave histórica es `(supermercado, producto_id, fecha_captura)`. La carpeta identifica además la ejecución de captura.

La captura comenzó el 01/12/2026 a las 18:51:46 UTC y finalizó a las 19:00:38 UTC. Sus metadatos indican 265 subcategorías obtenidas de 265 previstas. Esto acredita el alcance registrado por el script, no todo el surtido nacional ni su disponibilidad real. No hay un código postal confirmado.

### 1.2. Esquema de productos actual

| Columna | Tipo en pandas | Obligatoria según las reglas actuales | Descripción |
|---|---|---|---|
| `producto_id` | `string` | Sí | Identificador completo como texto, incluidos los sufijos de pack. |
| `nombre` | `string` | Sí | Nombre comercial recortado. |
| `marca` | `string` | No | Marca sin espacios en los extremos; desconocida como nulo. |
| `categorias` | `object`, colección de textos | Sí, no vacía | Categorías reunidas sin repetir. |
| `imagen_url` | `string` | No | URL de imagen tomada del archivo de categoría. |
| `precio_centimos` | `Int64` | Sí | Precio del producto completo en céntimos positivos. |
| `unidad_contenido` | `string` | No | KG, L, UD o M; desconocida cuando no puede determinarse el contenido. |
| `cantidad_contenido` | `Float64` | No | Cantidad informada o inferida del nombre; si existe, debe ser positiva y finita. Los packs finales inequívocos se expresan como contenido total. |

| `origen_contenido` | `string` | Sí | ingesta, nombre o desconocido; distingue la procedencia de la cantidad. |
| `fecha_captura` | `datetime64[ns, UTC]` | Sí | Inicio de obtención según metadata.json. |
| `supermercado` | `string` | Sí | dia. |
| `moneda` | `string` | Sí | EUR. |

En procedencias, `producto_id` y `archivo_origen` son textos y `registro_origen` es entero: los tres deben estar informados. En apartados se conservan las columnas originales aplanadas, `archivo_origen`, `registro_origen` y `motivo`. No se atribuye a esas tablas el esquema antiguo de listas `origenes` o `ruta_json`.

### 1.3. Procedencia y transformaciones previstas

Para localizar un preparado se consulta su `producto_id` en procedencias y se abre el archivo y la posición indicados, desde cero en `products`. Los apartados incluyen directamente esa referencia.

Las operaciones del proceso actual son renombrar columnas, limpiar textos, convertir euros a céntimos, interpretar cantidades, normalizar unidades, separar registros con motivos, investigar conflictos y agrupar apariciones compatibles reuniendo categorías y procedencias. Los apartados 3 y 4 describen lo que realmente hace el código y sus pendientes.

Las promociones, los indicadores Club, el precio tachado y el stock no se conservan en el RAW nuevo. Por tanto, las antiguas preguntas sobre promociones no pueden responderse con esta captura. Recuperarlas requiere revisar la ingesta con los responsables del código; no se inventan esos campos en la documentación.

## 2. Diagnosticar (Tarea 3.2)

El 03/12/2026 se ejecutó `python scripts/2_diagnostico.py` sobre la captura actual, sin modificarla. Requiere pandas. Con `CAPTURA = None`, el script selecciona la carpeta más reciente con `metadata.json` y `categories/`; futuras capturas cambiarán el alcance de ese comando. Para repetir estas cifras debe fijarse la captura indicada en la configuración del script.

### 2.1. Comprobaciones, resultados y conclusiones

| Comprobación | Resultado observado | Conclusión |
|---|---|---|
| Estructura | 265 archivos; 7.298 filas y 16 columnas de diagnóstico, incluidas las tres columnas de contexto añadidas por el lector. IDs y textos como `object`; precios y cantidad como `float64`. | Una fila es una aparición de producto; las categorías son listas anidadas. No son las 33 columnas del formato antiguo. |
| Ausencias y textos vacíos | 192 marcas ausentes y 3.180 cantidades ausentes; ningún ausente en ID, nombre, categorías, imagen, precios, moneda o unidad. Ningún texto vacío en los campos examinados. | Se admiten marca y cantidad desconocidas. El dato ausente no equivale a cero. |
| Repeticiones | 0 registros completos idénticos; 1.680 repeticiones al excluir la categoría; 5.618 IDs únicos y 1.363 IDs con varias apariciones. | El ID no es único por aparición RAW; requiere consolidación con conservación de categorías. |
| Categorías | 264 nombres distintos en 265 archivos; ninguna lista de categorías vacía. | No confundir número de nombres con número de subcategorías o archivos. |
| Unidades | KILO: 4.585; LITRO: 1.615; UNIDAD: 575; 100 ML.: 440; LAVADO: 40; 100 GR.: 26; DOCENA: 11; METRO: 6. | Son unidades del precio de referencia, no necesariamente del contenido. La transformación conserva la cantidad conocida o infiere el contenido del nombre sin equiparar ambas medidas. |
| Validez numérica | 0 precios o cantidades informadas no numéricos; 0 precios, precios de referencia o cantidades informadas no positivos. | Superar estos controles no confirma exactitud ni interpretación correcta del tamaño de los packs. |
| Moneda y marcas | EUR en las 7.298 apariciones; 946 marcas distintas no nulas y 91 marcas con espacios en los extremos. | Se justifica recortar espacios. El script de guardado no unifica mayúsculas de las marcas. |
| Metadatos | Estado `complete`; 265/265 subcategorías; 0 errores generales y 486 registros HTTP 200. | La captura completó el alcance que registra el script. No demuestra que todos los datos sean correctos o que estén disponibles en una ubicación concreta. |

### 2.2. Problemas confirmados y dudas

1. El identificador se repite por categoría: la salida debe agrupar sin perder procedencias. No es un error de duplicación demostrado.
2. Las etiquetas KILO/LITRO y las unidades fraccionarias necesitan interpretación. La transformación actual usa KG/L para cantidades ya normalizadas y evita volver a escalarlas; no excluye productos por desconocer su contenido.
3. Cantidad ausente en 3.180 apariciones y formatos de pack requieren revisión. La unidad de precio de referencia no debe atribuirse automáticamente a una cantidad extraída del nombre. La cantidad desconocida queda nula y no impide conservar el precio publicado.

El diagnóstico describe una sola captura; no demuestra evolución temporal. No se trasladan a ella los resultados anteriores de Ajax, stock o promociones, que pertenecían a otro formato y otras fechas.

## 3. Preparar y transformar (Tarea 3.3)

### 3.1. Implementación y reglas

`scripts/3_transformacion.py` prepara los archivos `categories/*.json` de la captura nueva. `scripts/4_guardado.py` reutiliza esa misma preparación para validar y guardar: no existe una segunda interpretación de los datos ni dependencia de un módulo de promociones. Se mantiene la secuencia del ejemplo del profesor: originales, copia de trabajo, reglas, apartados, agrupación y revisión.

| Condición | Acción | Motivo |
|---|---|---|
| Columnas propias de DIA | Renombrar identificador, nombre, marca, imagen y categorías. | Construir el esquema común. |
| Texto vacío o con espacios en extremos | Recortar espacios y convertir vacíos a nulos; conservar IDs como texto. | Evitar diferencias de formato sin alterar el significado. |
| Precio publicado en euros | Convertir con Decimal a céntimos Int64; apartar si es ausente, no positivo, no finito, fracción de céntimo o fuera de rango. | Mantener importes exactos y detectar valores inválidos. |
| Cantidad de ingesta informada en KILO/LITRO | Conservar su valor, ya expresado en kg/l, cambiando la etiqueta a KG/L. | Evitar una segunda conversión de escala. |
| Cantidad desconocida y expresión final inequívoca en el nombre | Extraer cantidad y unidad; convertir g, cl o ml a kg/l; multiplicar en packs como 2 x 225 g. Marcar origen nombre. | Obtener el contenido total sin confundirlo con el precio de referencia. |
| Contenido no reconocido o compuesto con + | Mantener cantidad y unidad nulas; marcar origen desconocido. | No inventar tamaños ni excluir precios conocidos. |
| Falta ID, nombre o categoría; precio inválido o moneda distinta de EUR | Conservar la aparición original en apartados con motivo. | Evitar resultados que incumplen el diseño. |
| Mismo ID con diferencias de nombre, marca, precio o contenido | Apartar todas sus apariciones como conflicto_mismo_producto. | No elegir silenciosamente una versión contradictoria. |
| Varias apariciones compatibles | Agrupar dentro de la captura, reunir categorías y conservar todas las procedencias. | Pasar de apariciones a productos. |
| Metadatos de obtención | Añadir fecha UTC, supermercado dia y moneda EUR. | Permitir claves históricas y contextualizar precios. |

### 3.2. Procedencia y apartados

La posición original empieza en cero en `products` de cada archivo de categoría. `procedencias.parquet` contiene `producto_id`, `archivo_origen` y `registro_origen`; todas las apariciones válidas permanecen localizables aunque el producto se agrupe. Los apartados conservan los campos originales aplanados, archivo, posición y motivo. En esta ejecución son **0**: se genera igualmente su tabla vacía con esquema.

La preparación lee los archivos sin modificarlos y transforma `original.copy()`. Un contenido desconocido no equivale a precio inválido: el producto permanece preparado con cantidad y unidad nulas.

### 3.3. Dos ejemplos antes y después

Ejemplos reales de `categories/L2001-jamon_cocido.json`, captura `20261201T185146.054647Z`:

| ID y posición | Valores anteriores | Valores preparados |
|---|---|---|
| 312882, posición 0 | Precio 3,79 EUR; cantidad nula; nombre con 2 x 225 g. | 379 céntimos; cantidad total 0,45 KG; origen nombre. |
| 273737, posición 1 | Precio 1,99 EUR; cantidad 0,15 y etiqueta KILO. | 199 céntimos; cantidad 0,15 KG; origen ingesta, sin dividir de nuevo por 1.000. |

El primer producto preparado conserva nombre, marca Dia Nuestra Alacena, categoría Jamón cocido, URL de imagen y fecha UTC de inicio de la captura. El precio se refiere a todo el paquete, no a cada uno de sus dos contenidos.

### 3.4. Recuentos y limitaciones

Ejecución comprobada el 03/12/2026:

| Concepto | Recuento |
|---|---:|
| Apariciones originales | 7.298 |
| Procedencias válidas | 7.298 |
| Productos preparados | 5.618 |
| Apariciones apartadas | 0 |
| Apariciones adicionales agrupadas | 1.680 |

**Balance: 7.298 = 5.618 productos + 1.680 apariciones adicionales agrupadas + 0 apartadas.** No se pierden apariciones; cambia la unidad de observación.

El contenido procede de ingesta en 2.953 productos, del nombre en 2.514 y es desconocido en 151. Hay 3.312 productos con KG, 1.669 con L, 483 con UD y 3 con M. Las inferencias deben revisarse antes de comparar tamaños: una expresión válida no demuestra exactitud. Las unidades desconocidas se excluyen del análisis por cantidad, no del catálogo preparado. No se corrigen automáticamente precios de referencia ni se incorporan campos de promociones que la ingesta no conserva.

## 4. Validar y guardar (Tarea 3.4)

### 4.1. Controles antes del guardado

`scripts/4_guardado.py` aplica la función `validar` antes de guardar. La ejecución del 03/12/2026 superó los diez controles siguientes:

| Control | Requisito comprobado |
|---|---|
| Obligatorios | ID, nombre, precio, categorías, fecha, supermercado y moneda presentes; textos identificativos y categorías no vacíos. |
| Clave | Sin repeticiones de supermercado + producto_id + fecha_captura. |
| Precio | Tipo entero y todos los importes positivos. |
| Fecha | Tipo datetime64[ns, UTC]. |
| Moneda y supermercado | EUR y dia. |
| Contenido | Unidad KG/L/UD/M o nula; cantidades informadas positivas y finitas; cantidad y unidad conocidas o desconocidas conjuntamente. |
| Procedencias | Ninguna posición válida repetida; mismos IDs que en productos. |
| Balance | Posiciones válidas y apartadas disjuntas; su unión coincide con todas las posiciones originales; recuentos coherentes. |
| Archivos | Todos los archivos de origen existen. |
| Motivos | Cada apartado tiene un motivo informado y no vacío; tabla vacía admisible. |

### 4.2. Prueba de error y reproducibilidad

El script introduce **-1 céntimo** en una copia de preparados, manteniendo intacto el resultado correcto. La validación lo rechazó con `Control no superado: precio_entero_positivo`; si no lo detecta, el proceso falla.

Después vuelve a preparar la misma captura desde los RAW y compara los cuatro DataFrames (originales, productos, apartados y procedencias) mediante `pd.testing.assert_frame_equal`, con igualdad exacta de valores y tipos. Las dos preparaciones coincidieron. Se probaron también packs de 6 x 330 ml, conversión de 500 g ya normalizados, cantidades compuestas desconocidas y 3 unidades.

### 4.3. Guardado y recuperación

Solo después de las validaciones se generan:

```text
data/processed/parquet/dia/20261201T185146.054647Z/
    productos.parquet
    apartados.parquet
    procedencias.parquet
```

Parquet conserva tipos numéricos anulables, fecha UTC y categorías anidadas. Se vuelve a leer cada archivo y se compara con su tabla preparada, comprobando contenido exacto y tipos. Las colecciones recuperadas como arrays se normalizan a listas, sin alterar los valores. Las tres comparaciones finalizaron correctamente.

### 4.4. Repetir el proceso

Entorno verificado: Python 3.13.7, pandas 2.3.2 y pyarrow 26.0.1. Desde la raíz:

```powershell
python -m pip install pandas pyarrow
python scripts/3_transformacion.py 20261201T185146.054647Z
python scripts/4_guardado.py 20261201T185146.054647Z
```

El primer comando de script prepara y muestra resultados sin guardar. El segundo reutiliza la preparación, valida, prueba el error, repite el cálculo y guarda y recupera las tablas. Puede usarse `--salida <carpeta>` para un destino alternativo; repetir en el destino habitual regenera sus Parquet. Sin captura explícita se procesan solo las carpetas del formato nuevo con metadata y categories, excluyendo los formatos históricos.

### 4.5. Límites del resultado

Los controles demuestran que se cumplen las reglas programadas, no que todos los datos coincidan con la realidad. La ingesta selecciona y adapta campos, no conserva respuestas completas; las promociones están fuera de este flujo. Una captura no permite estudiar tendencias temporales, y las cantidades inferidas no garantizan equivalencia entre supermercados. Las tareas 4.1 y 4.2 siguen fuera del alcance.
