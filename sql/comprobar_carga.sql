-- Incluido por cargar.sql antes de COMMIT. Compara todas las filas y valores.
DO $comprobar$
BEGIN
    IF EXISTS ((SELECT * FROM carga_precios EXCEPT SELECT p.* FROM supermercados.precios p JOIN carga_captura USING (supermercado,fecha)) UNION ALL (SELECT p.* FROM supermercados.precios p JOIN carga_captura USING (supermercado,fecha) EXCEPT SELECT * FROM carga_precios)) THEN
        RAISE EXCEPTION 'No coinciden precios con el lote';
    END IF;
    IF EXISTS ((SELECT * FROM carga_fichas_esperadas EXCEPT SELECT p.supermercado,p.producto_id,p.nombre,p.marca,p.imagen_url FROM supermercados.productos p JOIN carga_productos c USING (supermercado,producto_id)) UNION ALL (SELECT p.supermercado,p.producto_id,p.nombre,p.marca,p.imagen_url FROM supermercados.productos p JOIN carga_productos c USING (supermercado,producto_id) EXCEPT SELECT * FROM carga_fichas_esperadas)) THEN
        RAISE EXCEPTION 'No coinciden fichas con el lote';
    END IF;
    IF EXISTS ((SELECT r.* FROM carga_productos_categorias r JOIN carga_fichas_actualizables USING (supermercado,producto_id) EXCEPT SELECT r.supermercado,r.producto_id,c.nombre FROM supermercados.productos_categorias r JOIN supermercados.categorias c USING (supermercado,categoria_id) JOIN carga_fichas_actualizables USING (supermercado,producto_id)) UNION ALL (SELECT r.supermercado,r.producto_id,c.nombre FROM supermercados.productos_categorias r JOIN supermercados.categorias c USING (supermercado,categoria_id) JOIN carga_fichas_actualizables USING (supermercado,producto_id) EXCEPT SELECT r.* FROM carga_productos_categorias r JOIN carga_fichas_actualizables USING (supermercado,producto_id))) THEN
        RAISE EXCEPTION 'No coinciden categorías con el lote';
    END IF;
    IF EXISTS ((SELECT * FROM carga_procedencias EXCEPT SELECT p.supermercado,p.fecha,p.producto_id,a.archivo_origen,p.registro_origen FROM supermercados.procedencias p JOIN supermercados.archivos_origen a USING (supermercado,fecha,archivo_id) JOIN carga_captura USING (supermercado,fecha)) UNION ALL (SELECT p.supermercado,p.fecha,p.producto_id,a.archivo_origen,p.registro_origen FROM supermercados.procedencias p JOIN supermercados.archivos_origen a USING (supermercado,fecha,archivo_id) JOIN carga_captura USING (supermercado,fecha) EXCEPT SELECT * FROM carga_procedencias)) THEN
        RAISE EXCEPTION 'No coinciden procedencias con el lote';
    END IF;
    RAISE NOTICE 'Carga verificada: % productos, % categorías, % relaciones, % precios, % archivos y % procedencias',
        (SELECT count(*) FROM carga_productos),(SELECT count(*) FROM carga_categorias),
        (SELECT count(*) FROM carga_productos_categorias),(SELECT count(*) FROM carga_precios),
        (SELECT count(*) FROM carga_archivos_origen),(SELECT count(*) FROM carga_procedencias);
END;
$comprobar$;
-- Dos ejemplos comparados con el valor que trae el CSV (además de la comparación total).
SELECT c.producto_id,c.precio_centimos AS centimos_csv,p.precio_centimos AS centimos_bd,
       c.cantidad_contenido AS cantidad_csv,p.cantidad_contenido AS cantidad_bd
FROM carga_precios c JOIN supermercados.precios p USING (supermercado,fecha,producto_id)
ORDER BY c.producto_id LIMIT 2;
