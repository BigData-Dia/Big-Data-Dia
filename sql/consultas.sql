
-- Tarea 4.3. Analisis inicial de los datos de DIA
-- Consultas sobre los datos cargados en PostgreSQL.
-- Lote analizado: 2026-12-01.

-- =========================================================
-- 1. ¿Cuantos productos tenemos registrados por unidad?
-- =========================================================
-- Contamos los productos agrupados por unidad de contenido.
-- La cantidad puede ser NULL, por lo que contamos producto_id.

SELECT
    unidad_contenido,
    COUNT(*) AS numero_productos,
    COUNT(cantidad_contenido) AS productos_con_cantidad,
    COUNT(*) - COUNT(cantidad_contenido) AS productos_sin_cantidad
FROM supermercados.precios
WHERE supermercado = 'dia'
  AND fecha = '2026-12-01'
GROUP BY unidad_contenido
ORDER BY unidad_contenido;


-- =========================================================
-- 2. ¿Cuales son los productos mas caros y mas baratos?
-- =========================================================
-- Mostramos los 10 productos mas caros y los 10 mas baratos.
-- El precio corresponde a la presentacion completa.
-- No mezclamos los resultados como si fueran precios por kg o litro.

-- 2.1. Diez productos mas caros.

SELECT
    p.producto_id,
    p.nombre,
    p.marca,
    pr.unidad_contenido,
    pr.cantidad_contenido,
    pr.precio_centimos,
    ROUND(pr.precio_centimos / 100.0, 2) AS precio_euros
FROM supermercados.precios AS pr
JOIN supermercados.productos AS p
    ON pr.supermercado = p.supermercado
   AND pr.producto_id = p.producto_id
WHERE pr.supermercado = 'dia'
  AND pr.fecha = '2026-12-01'
ORDER BY pr.precio_centimos DESC, p.nombre
LIMIT 10;


-- 2.2. Diez productos mas baratos.

SELECT
    p.producto_id,
    p.nombre,
    p.marca,
    pr.unidad_contenido,
    pr.cantidad_contenido,
    pr.precio_centimos,
    ROUND(pr.precio_centimos / 100.0, 2) AS precio_euros
FROM supermercados.precios AS pr
JOIN supermercados.productos AS p
    ON pr.supermercado = p.supermercado
   AND pr.producto_id = p.producto_id
WHERE pr.supermercado = 'dia'
  AND pr.fecha = '2026-12-01'
ORDER BY pr.precio_centimos ASC, p.nombre
LIMIT 10;


-- =========================================================
-- 3. ¿Que categorias tienen mas productos asociados?
-- =========================================================
-- Relacionamos categorias con productos mediante
-- la tabla intermedia productos_categorias.
-- COUNT(DISTINCT) evita contar dos veces un producto
-- dentro de una misma categoria.

SELECT
    c.categoria_id,
    c.nombre AS categoria,
    COUNT(DISTINCT pc.producto_id) AS numero_productos
FROM supermercados.categorias AS c
JOIN supermercados.productos_categorias AS pc
    ON c.supermercado = pc.supermercado
   AND c.categoria_id = pc.categoria_id
WHERE c.supermercado = 'dia'
GROUP BY c.categoria_id, c.nombre
ORDER BY numero_productos DESC, c.nombre
LIMIT 15;


-- =========================================================
-- 4. ¿Cual es el precio medio por kg y por litro?
-- =========================================================
-- Calculamos el precio por unidad de medida.
-- Excluimos productos sin cantidad conocida.
-- Separamos KG y L para no mezclar magnitudes diferentes.

-- 4.1. Resumen del precio por kg y por litro.

SELECT
    pr.unidad_contenido,
    COUNT(*) AS numero_productos,
    ROUND(
        AVG(pr.precio_centimos / pr.cantidad_contenido) / 100.0,
        2
    ) AS precio_medio_euros_por_unidad,
    ROUND(
        MIN(pr.precio_centimos / pr.cantidad_contenido) / 100.0,
        2
    ) AS precio_minimo_euros_por_unidad,
    ROUND(
        MAX(pr.precio_centimos / pr.cantidad_contenido) / 100.0,
        2
    ) AS precio_maximo_euros_por_unidad
FROM supermercados.precios AS pr
WHERE pr.supermercado = 'dia'
  AND pr.fecha = '2026-12-01'
  AND pr.unidad_contenido IN ('KG', 'L')
  AND pr.cantidad_contenido IS NOT NULL
GROUP BY pr.unidad_contenido
ORDER BY pr.unidad_contenido;


-- 4.2. Diez productos con mayor precio por kg o litro.
-- Se muestran separados por unidad de contenido.

SELECT
    p.nombre,
    p.marca,
    pr.unidad_contenido,
    pr.cantidad_contenido,
    ROUND(pr.precio_centimos / 100.0, 2) AS precio_euros,
    ROUND(
        (pr.precio_centimos / pr.cantidad_contenido) / 100.0,
        2
    ) AS precio_euros_por_unidad
FROM supermercados.precios AS pr
JOIN supermercados.productos AS p
    ON pr.supermercado = p.supermercado
   AND pr.producto_id = p.producto_id
WHERE pr.supermercado = 'dia'
  AND pr.fecha = '2026-12-01'
  AND pr.unidad_contenido IN ('KG', 'L')
  AND pr.cantidad_contenido IS NOT NULL
ORDER BY
    pr.unidad_contenido,
    precio_euros_por_unidad DESC
LIMIT 10;


-- =========================================================
-- 5. ¿Como han evolucionado los precios entre las dos fechas?
-- =========================================================
-- Comparamos los precios de los mismos productos entre
-- el 1 y el 16 de diciembre.
-- Identificamos las subidas y bajadas de precio.
-- Tambien mostramos las cantidades para detectar posibles
-- cambios en el contenido de las presentaciones.
-- Los productos sin cambios de precio no se muestran.

SELECT
    p1.producto_id,
    pr.nombre,
    pr.marca,
    p1.unidad_contenido,
    p1.cantidad_contenido AS cantidad_anterior,
    p2.cantidad_contenido AS cantidad_actual,
    ROUND(p1.precio_centimos / 100.0, 2) AS precio_anterior,
    ROUND(p2.precio_centimos / 100.0, 2) AS precio_actual,
    ROUND(
        (p2.precio_centimos - p1.precio_centimos) / 100.0,
        2
    ) AS diferencia_euros,
    ROUND(
        (p2.precio_centimos - p1.precio_centimos) * 100.0
        / NULLIF(p1.precio_centimos, 0),
        2
    ) AS variacion_porcentual,
    CASE
        WHEN p2.precio_centimos > p1.precio_centimos
            THEN 'Subida'
        WHEN p2.precio_centimos < p1.precio_centimos
            THEN 'Bajada'
        ELSE 'Sin cambios'
    END AS evolucion
FROM supermercados.precios AS p1
JOIN supermercados.precios AS p2
    ON p1.supermercado = p2.supermercado
   AND p1.producto_id = p2.producto_id
JOIN supermercados.productos AS pr
    ON pr.supermercado = p1.supermercado
   AND pr.producto_id = p1.producto_id
WHERE p1.supermercado = 'dia'
  AND p1.fecha = '2026-12-01'
  AND p2.fecha = '2026-12-16'
  AND p1.precio_centimos <> p2.precio_centimos
ORDER BY
    ABS(p2.precio_centimos - p1.precio_centimos) DESC,
    pr.nombre;