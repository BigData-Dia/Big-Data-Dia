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
