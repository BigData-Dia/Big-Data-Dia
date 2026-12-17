# Modelo y carga de datos de DIA

## 1. Modelado (Tarea 4.1)

**Estado:** el usuario confirmó COMMIT al ejecutar el esquema de la 4.1 en bigdata_practicas (localhost:5433, usuario postgres). La exportación CSV de la 4.2 está comprobada localmente; el usuario confirmó COMMIT para la carga y aportó la salida satisfactoria de la prueba ROLLBACK. La segunda carga del mismo lote también terminó con COMMIT y recuentos coincidentes, según la salida aportada.

### 1.1. Modelo común y decisiones

Se sigue el modelo relacional del profesor en `Ejemplo_Mercadona.pdf`, apartado «4.1. Esquema.sql» (páginas 31–35). Las seis tablas son comunes entre supermercados y coinciden con la estructura de intercambio de los CSV de Aldi. La adaptación específica de DIA afecta a la interpretación de su procedencia y sus campos, no a las unidades o reglas admitidas por el esquema.

El diseño parte de los Parquet de la Tarea 3.4. `productos.parquet` se repartirá entre fichas, categorías, relaciones y precios; `procedencias.parquet` aportará archivos y posiciones originales. Los CSV son un formato de intercambio previo a la carga; no requieren disponer de PostgreSQL para generarlos.

| Tabla | Qué representa una fila | Clave primaria | Relaciones |
|---|---|---|---|
| `productos` | Una ficha por supermercado y producto. | supermercado + producto_id | Recibe las referencias de precios y productos_categorias. |
| `categorias` | Un nombre de categoría de un supermercado. | supermercado + categoria_id | Nombre único por supermercado. |
| `productos_categorias` | La asociación de un producto con una categoría. | supermercado + producto_id + categoria_id | Referencias a productos y categorias. |
| `precios` | Una observación de precio y contenido por producto y día UTC. | supermercado + fecha + producto_id | Referencia a productos. |
| `archivos_origen` | Un archivo fuente de una fecha de captura. | supermercado + fecha + archivo_id | Ruta única por supermercado y fecha. |
| `procedencias` | Una aparición original que contribuye a una observación de precio. | supermercado + fecha + archivo_id + registro_origen | Referencias a precios y archivos_origen. |

Un producto puede tener varias categorías y un precio puede proceder de varias apariciones RAW. Se separan las relaciones para evitar listas de categorías y listas de procedencias dentro de una celda SQL. Los identificadores internos se contextualizan con supermercado: un ID de DIA no identifica automáticamente el mismo artículo de Aldi.

### 1.2. Campos, tipos y obligatoriedad

Todos los campos son obligatorios salvo `marca`, `imagen_url` y `cantidad_contenido`. Los identificadores generados no se introducen manualmente.

| Tabla | Campos y tipos |
|---|---|
| productos | supermercado TEXT, producto_id TEXT, nombre TEXT, marca TEXT nullable, imagen_url TEXT nullable. |
| categorias | supermercado TEXT, categoria_id BIGINT GENERATED ALWAYS AS IDENTITY, nombre TEXT. |
| productos_categorias | supermercado TEXT, producto_id TEXT, categoria_id BIGINT. |
| precios | supermercado TEXT, fecha DATE, producto_id TEXT, precio_centimos BIGINT, unidad_contenido TEXT, cantidad_contenido NUMERIC nullable. |
| archivos_origen | supermercado TEXT, fecha DATE, archivo_id BIGINT GENERATED ALWAYS AS IDENTITY, archivo_origen TEXT. |
| procedencias | supermercado TEXT, fecha DATE, producto_id TEXT, archivo_id BIGINT, registro_origen BIGINT. |

TEXT conserva códigos con letras, sufijos de pack y ceros iniciales. BIGINT almacena céntimos enteros y posiciones. NUMERIC permite cantidades decimales sin imponer un redondeo fijo. DATE sigue el contrato diario del profesor; se obtiene del día UTC de `started_at` en los metadatos. Las claves impiden duplicar una observación en la misma fecha.

### 1.3. Reglas y límites

- Supermercado en minúsculas, no vacío y sin espacios exteriores; en nuestro lote será `dia`.
- Identificadores y rutas no vacíos ni con espacios exteriores. Nombre, marca e imagen, si están informados, no pueden ser textos vacíos.
- Precio entero estrictamente positivo; se refiere al producto o pack completo.
- Unidad obligatoria y limitada a **KG, L y UD**, como en el ejemplo común. Cantidad opcional, positiva y finita cuando se conoce.
- Fechas finitas y posiciones de origen enteras no negativas.
- Claves foráneas que impiden precios sin producto, categorías sin relación válida o procedencias sin precio y archivo.

La captura preparada del 01/12 contiene 5.618 productos; 151 tienen unidad desconocida y 3 usan M. Esos 154 no cumplen el contrato común de carga. Para la 4.2 se prevé apartarlos del lote CSV, conservándolos en los Parquet y documentando la exclusión junto con sus procedencias. Los 5.464 restantes son candidatos por unidad; el exportador deberá verificar también los demás requisitos. No se inventan unidades UD ni se cambia el contrato SQL para admitirlos.

El modelo admite **una observación diaria por supermercado y producto**. Varias capturas del mismo día requieren elegir una política en la 4.2; no se pueden añadir ambas como observaciones diferentes a esta clave. Se conserva el histórico de precios, pero la ficha y las categorías no tienen histórico propio. Las promociones no forman parte del contrato actual.

### 1.4. Trazabilidad y correspondencia con los CSV

Para recuperar el origen: precio → procedencias → archivos_origen → ruta RAW y posición. En DIA, `registro_origen` es el índice desde cero en `products` del archivo de categoría. No es un número de línea.

Los seis CSV llevan los nombres de las tablas. En `productos_categorias.csv` se intercambia `categoria_nombre` en lugar de `categoria_id`; en `procedencias.csv` se intercambia `archivo_origen` en lugar de `archivo_id`. La futura carga resolverá estos nombres y rutas contra los identificadores generados por PostgreSQL. Las columnas técnicas de los Parquet que no forman parte del contrato no se añaden a los CSV por iniciativa propia.

## 2. Ejecutar el esquema cuando corresponda

Archivo: [sql/esquema.sql](../sql/esquema.sql). Requiere un servidor PostgreSQL en funcionamiento, el cliente `psql`, una base existente y un usuario con permisos para crear esquemas y tablas.

Comando de referencia utilizado para crear el esquema, desde la raíz en PowerShell (no repetir si ya aparece COMMIT):

```powershell
& "C:\Program Files\PostgreSQL\19\bin\psql.exe" -h localhost -p 5433 -U postgres -d bigdata_practicas -W -v ON_ERROR_STOP=1 -f .\sql\esquema.sql
```

`-W` solicita la contraseña de forma interactiva; no se escribe en el archivo ni en el repositorio. El script crea el esquema `supermercados`, las seis tablas vacías, sus claves, restricciones, tres índices adicionales y comentarios. Se ejecuta en una transacción: si falla la creación, no se confirman las tablas creadas durante ese intento.

No crea la base de datos, no carga los CSV y no modifica los RAW ni los Parquet. La creación se ejecuta una sola vez en una base sin estas tablas. Si ya existen, se detiene sin borrarlas; no se usa `DROP TABLE` ni se simula una actualización del modelo con `IF NOT EXISTS` para tablas.

Después de una ejecución correcta, se puede comprobar la presencia de las tablas:

```powershell
& "C:\Program Files\PostgreSQL\19\bin\psql.exe" -h localhost -p 5433 -U postgres -d bigdata_practicas -W -c "SELECT table_name FROM information_schema.tables WHERE table_schema = 'supermercados' AND table_type = 'BASE TABLE' ORDER BY table_name;"
```

Se esperan seis nombres: archivos_origen, categorias, precios, procedencias, productos y productos_categorias. Estos comandos se facilitan para ejecución del usuario; no se han ejecutado durante la preparación de la 4.1.

## 3. Carga (Tarea 4.2)

### 3.1. Preparación y resultados locales

`scripts/5_preparar_carga.py` sigue el contrato de las seis tablas del profesor. Lee los Parquet, valida identificadores, precios, categorías, fecha UTC, supermercado y procedencias; separa las unidades ajenas a KG/L/UD; genera los seis CSV y un ZIP que contiene exclusivamente esos seis archivos en su raíz.

```powershell
python scripts/5_preparar_carga.py 20261201T185146.054647Z
```

Salida CSV: `data/processed/sql/dia/20261201T185146.054647Z/`. ZIP: `data/processed/sql/dia/20261201T185146.054647Z.zip`.

| Archivo | Filas exportadas |
|---|---:|
| productos.csv | 5.464 |
| categorias.csv | 264 |
| productos_categorias.csv | 7.140 |
| precios.csv | 5.464 |
| archivos_origen.csv | 265 |
| procedencias.csv | 7.140 |

La fecha de todos los precios es 2026-12-01, obtenida de la fecha UTC de la preparación. No se deduce cortando el nombre de carpeta, que utiliza otro formato. Marca e imagen desconocidas se escriben como campos CSV vacíos, para interpretarlos como NULL.

Los 154 productos excluidos (151 unidades desconocidas y 3 M) y sus 158 procedencias se conservan en `data/processed/revision_carga/dia/<captura>/`, mediante dos Parquet y `resumen.json`. No se incluyen en el ZIP común ni se borran de los Parquet de la 3.4. Balance: 5.618 = 5.464 exportados + 154 excluidos; 7.298 procedencias = 7.140 exportadas + 158 excluidas.

Ejemplos fuente: 312882 tiene 379 céntimos y 0,45 KG; 273737 tiene 199 céntimos y 0,15 KG. Los scripts SQL comparan todas las filas del lote y muestran dos ejemplos adicionales ordenados por ID.

### 3.2. Estrategia de carga

`sql/cargar.sql` carga los seis CSV en tablas temporales y valida su cobertura antes de modificar tablas persistentes. Se usa una transacción y se serializan las cargas con bloqueos de tablas. Una carga inválida se detiene sin confirmar modificaciones.

La ficha se identifica por supermercado e ID. Nombre, marca y categorías solo se actualizan si el lote no es anterior a otro precio ya guardado para el producto. La imagen existente se conserva y solo se completa cuando falta, siguiendo el ejemplo del profesor.

Se reemplazan precios y procedencias únicamente del supermercado y día del lote; otras fechas y supermercados se conservan. Repetir el mismo lote no duplica filas. Los IDs de categorías y archivos se resuelven desde nombre y ruta y no se cambian al repetir la carga. Los archivos de origen previamente registrados se conservan aunque ya no aporten procedencias en un reemplazo.

### 3.3. Comandos para ejecutar el usuario

En PowerShell, desde `C:\Big-Data-Dia`, con PostgreSQL ya funcionando en el puerto de prácticas 5433. No ejecutar de nuevo esquema.sql.

```powershell
& "C:\Program Files\PostgreSQL\19\bin\psql.exe" -h localhost -p 5433 -U postgres -d bigdata_practicas -W -v ON_ERROR_STOP=1 -v "carpeta_csv=C:/Big-Data-Dia/data/processed/sql/dia/20261201T185146.054647Z" -f .\sql\cargar.sql
```

Solicita contraseña, importa los CSV, comprueba los datos y termina en COMMIT si todo es correcto. Requiere Python en PATH, como en el ejemplo del profesor para resolver el directorio cliente. `sql/importar_csv.sql` y `sql/comprobar_carga.sql` son auxiliares incluidos automáticamente: no ejecutarlos por separado.

`sql/comprobar_carga.sql` verifica igualdad de precios, cantidades, unidades, fichas, categorías actualizables y procedencias antes del COMMIT. Muestra los recuentos del lote y dos precios/cantidades CSV frente a base. El usuario confirmó COMMIT tras ejecutar cargar.sql. Como comprobar_carga.sql se ejecuta antes del COMMIT y detiene el proceso si falla, esa confirmación indica que la carga superó las comprobaciones. La salida aportada de la segunda carga confirma 5.464 productos, 264 categorías, 7.140 relaciones, 5.464 precios, 265 archivos y 7.140 procedencias. Los productos 100 y 1000 coinciden entre CSV y base: 575 y 189 céntimos, con cantidades 1,0 y 0,225, respectivamente.

Para demostrar que repetir la carga no duplica datos, ejecutar el mismo comando una segunda vez y conservar las dos salidas: ambas deben indicar los mismos recuentos del lote. El usuario aportó la salida de esta segunda ejecución: finaliza con COMMIT y conserva los recuentos previstos. Los mensajes DELETE 5464 e INSERT 0 5464 reflejan el reemplazo del lote, no la acumulación de precios duplicados. Las comprobaciones previas al COMMIT verifican igualdad exacta del lote de precios y procedencias.

### 3.4. Prueba de transacción

Después de cargar correctamente:

```powershell
& "C:\Program Files\PostgreSQL\19\bin\psql.exe" -h localhost -p 5433 -U postgres -d bigdata_practicas -W -v ON_ERROR_STOP=1 -f .\sql\prueba_rollback.sql
```

La prueba conserva un precio DIA en una tabla temporal, modifica ese precio dentro de BEGIN, muestra el cambio y ejecuta ROLLBACK. Comprueba después que el precio original ha vuelto. Se espera el aviso `ROLLBACK verificado: precio original recuperado`. No modifica el esquema wyscout, los RAW ni los Parquet.

### 3.5. Estado de verificación

- Exportación local: ejecutada y recuentos contrastados; ZIP con seis CSV comunes.
- Estructura CSV y cobertura de claves y referencias: comprobadas localmente.
- Carga en PostgreSQL: COMMIT confirmado por el usuario; las comprobaciones automáticas están situadas antes de confirmar. Segunda carga del mismo lote: confirmada con COMMIT y recuentos coincidentes; precios y procedencias se reemplazan sin duplicarse.
- Prueba ROLLBACK: ejecutada por el usuario, con salida aportada. Producto 100, supermercado dia, fecha 2026-12-01: 575 céntimos originales → 1 durante la prueba → 575 después de ROLLBACK. La cantidad se conserva en 1,0 L. Aparece el aviso ROLLBACK verificado: precio original recuperado.

La entrega del ZIP al profesor y la carga local son pasos independientes. No se necesitan credenciales de la base del profesor para exportar y compartir los CSV.

### 3.6. Evidencias aportadas por el usuario

La segunda ejecución de `cargar.sql` terminó con este resultado:

```text
Carga verificada: 5464 productos, 264 categorías, 7140 relaciones,
5464 precios, 265 archivos y 7140 procedencias
producto_id | centimos_csv | centimos_bd | cantidad_csv | cantidad_bd
100         | 575          | 575         | 1.0          | 1.0
1000        | 189          | 189         | 0.225        | 0.225
COMMIT
```

La prueba de transacción devolvió `ROLLBACK verificado: precio original recuperado` y recuperó 575 céntimos para el producto 100. Con estas evidencias quedan comprobadas la carga, dos valores relevantes, la repetición sin duplicados y la reversión de la modificación de prueba. Los recuentos corresponden al lote DIA de 2026-12-01, no a todas las fechas o supermercados que pudiera contener la base.

### 3.7. Lote de entrega del 16/12/2026

Se obtuvo la captura `20261216T105326.588952Z`, iniciada a las 10:53:26 UTC y terminada a las 11:02:13 UTC. Los metadatos indican complete, 265/265 subcategorías y ningún error. El intento anterior `20261216T105312.180073Z` falló por bloqueo de red antes de descargar productos; se conserva su metadata como evidencia y no se utiliza en la exportación.

El diagnóstico de la captura completa contabiliza 7.269 apariciones y 5.612 productos únicos. Preparación y guardado superaron los controles, la prueba de precio negativo, la repetición desde RAW y la recuperación Parquet: 5.612 preparados, 0 apartados y 1.657 apariciones adicionales agrupadas.

Para el contrato CSV se excluyeron 156 productos por unidad y 160 procedencias, conservados en revision_carga. El lote contiene 5.456 productos, 264 categorías, 7.109 relaciones, 5.456 precios, 265 archivos y 7.109 procedencias. Se verificaron las claves, las relaciones, la fecha 2026-12-16 y la integridad del ZIP.

El ZIP de entrega se ha renombrado a `data/processed/sql/dia/DIA_2026-12-16.zip`; contiene los seis CSV en su raíz. Regenerar la exportación crea el nombre automático basado en la captura y no renombra el ZIP de entrega. Esta captura está preparada para compartir; no se ha cargado en PostgreSQL durante esta ejecución. Las evidencias de carga y ROLLBACK anteriores corresponden al lote del 01/12.

## 4. Análisis inicial de los datos mediante SQL (Tarea 4.3)

### 4.1. Objetivo y alcance

Una vez cargados los datos en PostgreSQL, se realizan consultas SQL para explorar el catálogo de DIA, resumir sus características y comparar los precios registrados en dos capturas.

Se utilizan las observaciones correspondientes al **01/12/2026** y al **16/12/2026**. La primera captura contiene 5.464 productos y la segunda 5.456.

Las consultas se guardan en `sql/consultas.sql`. El análisis se organiza en cinco preguntas:

1. ¿Cuántos productos tenemos registrados por unidad de contenido?
2. ¿Cuáles son los productos más caros y más baratos?
3. ¿Qué categorías tienen más productos asociados?
4. ¿Cuál es el precio medio por kg y por litro?
5. ¿Cómo han evolucionado los precios entre las dos fechas?

### 4.2. Distribución de productos por unidad de contenido

Se cuentan los productos agrupados por unidad de contenido (KG, L y UD). También se comprueba cuántos tienen informada la cantidad de contenido.

Resultados:

| Unidad | Productos (01/12) | Productos (16/12) |
|---|---:|---:|
| KG | 3.312 | 3.316 |
| L | 1.669 | 1.665 |
| UD | 483 | 475 |
| **Total** | **5.464** | **5.456** |

En la consulta de la primera captura, todos los productos tienen informada la cantidad de contenido: 3.312 productos en KG, 1.669 en L y 483 en UD. No se encontraron cantidades nulas.

Entre las dos fechas se observa un ligero aumento de cuatro productos en KG y una disminución de cuatro productos en L y ocho en UD. El número total de productos registrados disminuye en ocho.

### 4.3. Productos más caros y más baratos

Se consultan los diez productos con mayor y menor precio de presentación en la captura del 01/12/2026.

El precio corresponde al producto o pack completo, no al precio por kilogramo o litro.

Entre los productos más caros aparecen, por ejemplo, un jamón serrano reserva de aproximadamente 7 kg, con un precio de 69 €, y varias bebidas y productos de alimentación con precios superiores a 20 €.

Entre los productos más baratos aparecen pequeñas piezas de bollería, productos de panadería y botellas de agua, con precios desde 0,15 €.

Esta consulta permite conocer los extremos del catálogo, aunque los precios de presentaciones diferentes no son directamente comparables por su tamaño o contenido.

### 4.4. Categorías con más productos asociados

Se relacionan las tablas `categorias` y `productos_categorias` para contar cuántos productos están asociados a cada categoría.

Se utiliza `COUNT(DISTINCT producto_id)` para evitar contar varias veces un mismo producto dentro de una categoría.

En la captura del 01/12/2026, las categorías con mayor número de productos son:

| Categoría | Número de productos |
|---|---:|
| Chocolatinas y bombones | 114 |
| Vino tinto | 100 |
| Golosinas | 99 |
| Conservas de verdura | 86 |
| Galletas de chocolate y rellenas | 84 |
| Conservas de verduras | 80 |
| Snacks salados | 75 |
| Magdalenas y bollería clásica | 74 |

Se observa una presencia destacada de productos de confitería, bebidas y alimentación envasada.

Las categorías proceden de la clasificación original de DIA. Por tanto, nombres similares, como «Conservas de verdura» y «Conservas de verduras», se mantienen como categorías independientes.

### 4.5. Precio medio por kilogramo y por litro

Se calcula el precio por unidad de medida utilizando el precio de la presentación y su cantidad de contenido. Se excluyen las unidades UD y los productos sin cantidad conocida, y se analizan KG y L por separado.

Resultados de la captura del 01/12/2026:

| Unidad | Productos | Precio medio | Precio mínimo | Precio máximo |
|---|---:|---:|---:|---:|
| KG | 3.312 | 16,03 €/kg | 0,32 €/kg | 6.875,00 €/kg |
| L | 1.669 | 12,53 €/L | 0,14 €/L | 419,00 €/L |

Los resultados muestran diferencias importantes entre productos y unidades de medida.

Los valores máximos pueden estar condicionados por productos que se comercializan en cantidades muy pequeñas. Por ejemplo, el azafrán en hebras de 0,4 g presenta un precio calculado de 6.875 €/kg, aunque su presentación cuesta 2,75 €.

Por tanto, el precio por kilogramo o litro permite comparar presentaciones de distinto tamaño, pero los valores extremos deben interpretarse teniendo en cuenta el tipo de producto y su cantidad.

### 4.6. Evolución de precios entre las dos fechas

Se comparan los precios de los productos presentes en ambas capturas, relacionando los registros mediante `supermercado` y `producto_id`.

Para cada producto se calcula:

- Precio anterior: correspondiente al 01/12/2026.
- Precio actual: correspondiente al 16/12/2026.
- Diferencia en euros entre ambos precios.
- Variación porcentual respecto al precio anterior.
- Evolución: subida, bajada o sin cambios.

La comparación se realiza sobre el precio de la presentación completa. También se muestran las cantidades de contenido de ambas fechas para poder detectar posibles cambios en el tamaño de las presentaciones.

En los primeros resultados obtenidos aparecen numerosos productos con subidas de precio. Algunos ejemplos muestran incrementos superiores al 30 % y, en determinados casos, superiores al 50 %.

Estos resultados deben interpretarse con precaución: una variación del precio de la presentación no implica necesariamente que haya cambiado el precio por kilogramo o litro. Si la cantidad de contenido también cambia, es necesario tenerlo en cuenta.

La consulta excluye los productos cuyo precio no ha variado, por lo que permite centrarse en las subidas y bajadas. No se establece todavía un balance global de productos con cada tipo de evolución.

### 4.7. Consideraciones y limitaciones del análisis

- La comparación temporal se limita a dos capturas separadas por quince días. No permite establecer una tendencia general ni explicar las causas de los cambios.
- Solo pueden compararse directamente los productos que aparecen en ambas fechas y mantienen el mismo identificador.
- El precio analizado corresponde a la presentación completa, salvo cuando se calcula expresamente el precio por kg o litro.
- Los cambios en la cantidad de contenido pueden afectar a la interpretación de las variaciones de precio.
- Las categorías se mantienen según la clasificación original de DIA, sin unificar nombres similares.
- Los resultados describen los datos recogidos en las capturas y no deben interpretarse como una evolución permanente de los precios del supermercado.

### 4.8. Conclusión

Las consultas SQL permiten explorar la estructura del catálogo, conocer la distribución de productos por unidad de contenido, identificar las categorías con mayor presencia y analizar los precios de las presentaciones y sus equivalencias por kilogramo o litro.

La comparación entre las capturas del 01/12/2026 y del 16/12/2026 añade una dimensión temporal al análisis y permite detectar variaciones de precio en los productos presentes en ambas fechas.

Con este apartado se completa el análisis inicial mediante SQL, aplicando consultas de selección, filtrado, ordenación, agregación, agrupación y combinación de tablas.

Las consultas utilizadas se encuentran documentadas en `sql/consultas.sql`.

# 5. Interpretación de resultados (Tarea 4.4)

## 5.1. Indicador seleccionado

Para interpretar los resultados del análisis SQL, hemos seleccionado la evolución de los precios entre las dos capturas disponibles de DIA.

La medida elegida es el porcentaje de productos cuyo precio ha aumentado entre el 1 y el 16 de diciembre de 2026.

Se trata de una **métrica**, ya que describe el comportamiento de los precios observados. No se considera un KPI porque no se ha establecido un objetivo de negocio ni una referencia justificada para evaluar su cumplimiento.

### Definición del indicador

| Elemento | Definición |
|---|---|
| Pregunta | ¿Qué porcentaje de productos ha aumentado su precio entre las dos capturas disponibles? |
| Población | Productos de DIA presentes en ambas capturas y con la misma cantidad y unidad de contenido. |
| Periodo observado | Del 1 al 16 de diciembre de 2026. |
| Cálculo | Productos con subida divididos entre productos comparables, multiplicado por 100. |
| Unidad | Porcentaje (%). |
| Exclusiones | Productos que solo aparecen en una captura, precios ausentes y productos cuya cantidad o unidad de contenido ha cambiado. |
| Datos insuficientes | Si no existen productos comparables con precios conocidos en ambas fechas, no se puede calcular el indicador. |

La fórmula utilizada es:

**Porcentaje de subidas = (Productos con subida / Productos comparables) × 100**

Los productos se clasifican en tres grupos:
- Subida: el precio del 16 de diciembre es superior al del 1 de diciembre.
- Bajada: el precio del 16 de diciembre es inferior al del 1 de diciembre.
- Sin cambios: ambos precios son iguales.

## 5.2. Consulta y procedimiento

El cálculo se ha guardado como una vista SQL en `sql/indicadores.sql`, denominada `supermercados.indicadores_precios`.

La consulta relaciona la tabla `supermercados.precios` consigo misma mediante un JOIN, utilizando el identificador del producto y el supermercado.

Se comparan las observaciones correspondientes a las fechas 01/12/2026 y 16/12/2026. También se comprueba que la cantidad y la unidad de contenido sean iguales en ambas observaciones, para evitar comparar presentaciones diferentes.

La vista calcula:
- Número de productos comparables.
- Número de productos con subida, bajada y sin cambios.
- Porcentaje correspondiente a cada grupo.

Para reproducir el resultado, desde la raíz del proyecto se ejecuta:

```powershell
psql -U postgres -p 5432 -d bigdata_dia -f sql/indicadores.sql
```

Después, dentro de `psql`, se consulta la vista:

```sql
SELECT *
FROM supermercados.indicadores_precios;
```

La vista utiliza los datos almacenados en PostgreSQL y permite volver a obtener el indicador sin escribir nuevamente la consulta.

## 5.3. Resultados obtenidos

La comparación entre ambas fechas ha proporcionado los siguientes resultados:

| Indicador | Número de productos | Porcentaje |
|---|---:|---:|
| Productos comparables | 5.285 | 100 % |
| Productos con subida | 327 | 6,19 % |
| Productos con bajada | 356 | 6,74 % |
| Productos sin cambios | 4.602 | 87,08 % |

Los porcentajes pueden sumar 100,01 % debido al redondeo a dos decimales.

## 5.4. Validación del resultado

Se ha comprobado el resultado mediante cálculos independientes.

En primer lugar, verificamos que la suma de las tres categorías coincide con el total de productos comparables:

327 + 356 + 4.602 = 5.285

A continuación, comprobamos los porcentajes:

- Subidas: (327 / 5.285) × 100 = 6,19 %.
- Bajadas: (356 / 5.285) × 100 = 6,74 %.
- Sin cambios: (4.602 / 5.285) × 100 = 87,08 %.

Los cálculos manuales coinciden con los resultados obtenidos mediante SQL.

## 5.5. Interpretación y limitaciones

Los resultados muestran que el 87,08 % de los productos comparables mantuvo el mismo precio entre las dos capturas. Un 6,19 % experimentó una subida y un 6,74 % registró una bajada.

Por tanto, durante el periodo analizado hubo 29 productos más con bajadas que con subidas.

Esta medida describe la proporción de productos que han cambiado de precio, pero no permite conocer el impacto económico global de esos cambios. Todos los productos tienen el mismo peso en el recuento, independientemente de su precio o de la magnitud de su variación.

También debemos tener en cuenta las siguientes limitaciones:

- Solo se incluyen productos presentes en ambas capturas.
- Se exige que mantengan la misma cantidad y unidad de contenido.
- Únicamente se dispone de dos observaciones, por lo que no conocemos la evolución diaria de los precios.
- El indicador no tiene en cuenta la importancia de cada producto en una cesta de compra.
- Los datos no permiten determinar las causas de las variaciones observadas.

Por tanto, no podemos afirmar que el coste general de la compra haya disminuido ni que exista una tendencia sostenida de bajada de precios.

## 5.6. Conservación del resultado

La consulta SQL se conserva en `sql/indicadores.sql` y el resultado se exporta a `reports/indicadores_precios.csv`.

La exportación se realiza desde `psql` mediante:

```sql
\copy (SELECT * FROM supermercados.indicadores_precios) TO 'reports/indicadores_precios.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')
```

La vista SQL permite recalcular el indicador utilizando los datos actuales de la base de datos, mientras que el CSV conserva el resultado obtenido en el momento de la exportación.

La carga de las dos capturas se realizó previamente mediante el procedimiento de la Tarea 4.2, que permite repetir la carga sin introducir duplicados.

Con este procedimiento se conserva tanto el cálculo como su resultado, y es posible reproducir el análisis a partir de los datos almacenados en PostgreSQL.