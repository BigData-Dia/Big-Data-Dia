\set ON_ERROR_STOP on
\encoding UTF8
-- Tabla temporal: solo dura esta conexión. Guardar el original fuera de la transacción de prueba.
CREATE TEMP TABLE prueba_original AS
SELECT supermercado,fecha,producto_id,precio_centimos FROM supermercados.precios
WHERE supermercado='dia' ORDER BY fecha DESC,producto_id LIMIT 1;
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM prueba_original) THEN
        RAISE EXCEPTION 'Primero hay que cargar precios DIA';
    END IF;
END $$;
BEGIN;
UPDATE supermercados.precios p SET precio_centimos=CASE WHEN o.precio_centimos=1 THEN 2 ELSE 1 END
FROM prueba_original o WHERE p.supermercado=o.supermercado AND p.fecha=o.fecha AND p.producto_id=o.producto_id;
SELECT p.producto_id,o.precio_centimos AS original,p.precio_centimos AS durante_prueba
FROM supermercados.precios p JOIN prueba_original o USING (supermercado,fecha,producto_id);
ROLLBACK;
DO $$ BEGIN
    IF EXISTS (SELECT 1 FROM prueba_original o LEFT JOIN supermercados.precios p
        USING (supermercado,fecha,producto_id)
        WHERE p.precio_centimos IS DISTINCT FROM o.precio_centimos) THEN
        RAISE EXCEPTION 'ROLLBACK no recuperó el valor original';
    END IF;
    RAISE NOTICE 'ROLLBACK verificado: precio original recuperado';
END $$;
SELECT p.* FROM supermercados.precios p JOIN prueba_original o USING (supermercado,fecha,producto_id);
