
-- Tarea 4.4. Indicador de evolución de precios
-- Comparación entre las capturas del 01/12/2026 y 16/12/2026.

CREATE OR REPLACE VIEW supermercados.indicadores_precios AS

WITH comparacion AS (
    SELECT
        p1.producto_id,
        p1.precio_centimos AS precio_inicial,
        p2.precio_centimos AS precio_final

    FROM supermercados.precios AS p1

    JOIN supermercados.precios AS p2
        ON p1.supermercado = p2.supermercado
        AND p1.producto_id = p2.producto_id

    WHERE p1.supermercado = 'dia'
        AND p1.fecha = DATE '2026-12-01'
        AND p2.fecha = DATE '2026-12-16'

        -- Solo comparamos presentaciones equivalentes.
        AND p1.unidad_contenido = p2.unidad_contenido
        AND p1.cantidad_contenido = p2.cantidad_contenido

        -- Ambos precios deben estar disponibles.
        AND p1.precio_centimos IS NOT NULL
        AND p2.precio_centimos IS NOT NULL
)

SELECT
    DATE '2026-12-01' AS fecha_inicial,
    DATE '2026-12-16' AS fecha_final,

    COUNT(*) AS productos_comparables,

    COUNT(*) FILTER (
        WHERE precio_final > precio_inicial
    ) AS productos_con_subida,

    COUNT(*) FILTER (
        WHERE precio_final < precio_inicial
    ) AS productos_con_bajada,

    COUNT(*) FILTER (
        WHERE precio_final = precio_inicial
    ) AS productos_sin_cambios,

    ROUND(
        100.0 * COUNT(*) FILTER (
            WHERE precio_final > precio_inicial
        ) / NULLIF(COUNT(*), 0),
        2
    ) AS porcentaje_subidas,

    ROUND(
        100.0 * COUNT(*) FILTER (
            WHERE precio_final < precio_inicial
        ) / NULLIF(COUNT(*), 0),
        2
    ) AS porcentaje_bajadas,

    ROUND(
        100.0 * COUNT(*) FILTER (
            WHERE precio_final = precio_inicial
        ) / NULLIF(COUNT(*), 0),
        2
    ) AS porcentaje_sin_cambios

FROM comparacion;
