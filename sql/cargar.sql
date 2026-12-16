-- Tarea 4.2. Ejecutar con psql y -v carpeta_csv=... . No ejecutar esquema.sql otra vez.
\set ON_ERROR_STOP on
\encoding UTF8
\if :{?carpeta_csv}
\else
    \echo 'Falta -v carpeta_csv=ruta_del_lote'
    \quit 3
\endif
BEGIN;
CREATE TEMP TABLE carga_productos (LIKE supermercados.productos INCLUDING ALL) ON COMMIT DROP;
CREATE TEMP TABLE carga_precios (LIKE supermercados.precios INCLUDING ALL) ON COMMIT DROP;
CREATE TEMP TABLE carga_categorias (
    supermercado TEXT NOT NULL, nombre TEXT NOT NULL,
    PRIMARY KEY (supermercado,nombre)
) ON COMMIT DROP;
CREATE TEMP TABLE carga_productos_categorias (
    supermercado TEXT NOT NULL, producto_id TEXT NOT NULL, categoria_nombre TEXT NOT NULL,
    PRIMARY KEY (supermercado,producto_id,categoria_nombre)
) ON COMMIT DROP;
CREATE TEMP TABLE carga_archivos_origen (
    supermercado TEXT NOT NULL, fecha DATE NOT NULL, archivo_origen TEXT NOT NULL,
    PRIMARY KEY (supermercado,fecha,archivo_origen)
) ON COMMIT DROP;
CREATE TEMP TABLE carga_procedencias (
    supermercado TEXT NOT NULL, fecha DATE NOT NULL, producto_id TEXT NOT NULL,
    archivo_origen TEXT NOT NULL, registro_origen BIGINT NOT NULL CHECK (registro_origen>=0),
    PRIMARY KEY (supermercado,fecha,archivo_origen,registro_origen)
) ON COMMIT DROP;
\ir importar_csv.sql
CREATE TEMP TABLE carga_captura ON COMMIT DROP AS SELECT DISTINCT supermercado,fecha FROM carga_precios;
DO $validar$
BEGIN
    IF (SELECT count(*) FROM carga_captura) <> 1 THEN
        RAISE EXCEPTION 'El lote debe contener exactamente un supermercado y una fecha';
    END IF;
    IF EXISTS ((SELECT supermercado,producto_id FROM carga_productos EXCEPT SELECT supermercado,producto_id FROM carga_precios) UNION ALL (SELECT supermercado,producto_id FROM carga_precios EXCEPT SELECT supermercado,producto_id FROM carga_productos)) THEN
        RAISE EXCEPTION 'Cobertura incoherente entre los seis CSV';
    END IF;
    IF EXISTS ((SELECT supermercado,producto_id FROM carga_productos EXCEPT SELECT supermercado,producto_id FROM carga_productos_categorias) UNION ALL (SELECT supermercado,producto_id FROM carga_productos_categorias EXCEPT SELECT supermercado,producto_id FROM carga_productos)) THEN
        RAISE EXCEPTION 'Cobertura incoherente entre los seis CSV';
    END IF;
    IF EXISTS ((SELECT supermercado,nombre FROM carga_categorias EXCEPT SELECT supermercado,categoria_nombre FROM carga_productos_categorias) UNION ALL (SELECT supermercado,categoria_nombre FROM carga_productos_categorias EXCEPT SELECT supermercado,nombre FROM carga_categorias)) THEN
        RAISE EXCEPTION 'Cobertura incoherente entre los seis CSV';
    END IF;
    IF EXISTS ((SELECT supermercado,fecha,producto_id FROM carga_precios EXCEPT SELECT supermercado,fecha,producto_id FROM carga_procedencias) UNION ALL (SELECT supermercado,fecha,producto_id FROM carga_procedencias EXCEPT SELECT supermercado,fecha,producto_id FROM carga_precios)) THEN
        RAISE EXCEPTION 'Cobertura incoherente entre los seis CSV';
    END IF;
    IF EXISTS ((SELECT supermercado,fecha,archivo_origen FROM carga_archivos_origen EXCEPT SELECT supermercado,fecha,archivo_origen FROM carga_procedencias) UNION ALL (SELECT supermercado,fecha,archivo_origen FROM carga_procedencias EXCEPT SELECT supermercado,fecha,archivo_origen FROM carga_archivos_origen)) THEN
        RAISE EXCEPTION 'Cobertura incoherente entre los seis CSV';
    END IF;
    IF EXISTS ((SELECT supermercado,fecha FROM carga_captura EXCEPT SELECT supermercado,fecha FROM carga_archivos_origen) UNION ALL (SELECT supermercado,fecha FROM carga_archivos_origen EXCEPT SELECT supermercado,fecha FROM carga_captura)) THEN
        RAISE EXCEPTION 'Cobertura incoherente entre los seis CSV';
    END IF;
END;
$validar$;
-- Serializar las cargas para no intercalar reemplazos de una misma fecha.
LOCK TABLE supermercados.productos, supermercados.categorias,
    supermercados.productos_categorias, supermercados.precios,
    supermercados.archivos_origen, supermercados.procedencias IN SHARE ROW EXCLUSIVE MODE;
CREATE TEMP TABLE carga_fichas_actualizables ON COMMIT DROP AS
SELECT c.supermercado,c.producto_id FROM carga_productos c
JOIN carga_captura lote USING (supermercado)
WHERE NOT EXISTS (SELECT 1 FROM supermercados.precios h
    WHERE h.supermercado=c.supermercado AND h.producto_id=c.producto_id AND h.fecha>lote.fecha);
-- Conservar la imagen existente y no sobrescribir fichas más recientes con un lote antiguo.
CREATE TEMP TABLE carga_fichas_esperadas ON COMMIT DROP AS
SELECT c.supermercado,c.producto_id,
    CASE WHEN f.producto_id IS NOT NULL THEN c.nombre ELSE p.nombre END AS nombre,
    CASE WHEN f.producto_id IS NOT NULL THEN c.marca ELSE p.marca END AS marca,
    COALESCE(p.imagen_url,c.imagen_url) AS imagen_url
FROM carga_productos c
LEFT JOIN supermercados.productos p USING (supermercado,producto_id)
LEFT JOIN carga_fichas_actualizables f USING (supermercado,producto_id);
INSERT INTO supermercados.productos (supermercado,producto_id,nombre,marca,imagen_url)
SELECT * FROM carga_fichas_esperadas WHERE TRUE
ON CONFLICT (supermercado,producto_id) DO UPDATE
SET nombre=EXCLUDED.nombre,marca=EXCLUDED.marca,imagen_url=EXCLUDED.imagen_url;
INSERT INTO supermercados.categorias (supermercado,nombre)
SELECT supermercado,nombre FROM carga_categorias WHERE TRUE
ON CONFLICT (supermercado,nombre) DO NOTHING;
DELETE FROM supermercados.productos_categorias r USING carga_fichas_actualizables f
WHERE r.supermercado=f.supermercado AND r.producto_id=f.producto_id;
INSERT INTO supermercados.productos_categorias (supermercado,producto_id,categoria_id)
SELECT r.supermercado,r.producto_id,c.categoria_id FROM carga_productos_categorias r
JOIN carga_fichas_actualizables USING (supermercado,producto_id)
JOIN supermercados.categorias c ON c.supermercado=r.supermercado AND c.nombre=r.categoria_nombre;
-- Reemplazar solo el día y supermercado del lote. Mantener el resto del histórico.
DELETE FROM supermercados.procedencias p USING carga_captura c
WHERE p.supermercado=c.supermercado AND p.fecha=c.fecha;
DELETE FROM supermercados.precios p USING carga_captura c
WHERE p.supermercado=c.supermercado AND p.fecha=c.fecha;
INSERT INTO supermercados.precios SELECT * FROM carga_precios;
INSERT INTO supermercados.archivos_origen (supermercado,fecha,archivo_origen)
SELECT supermercado,fecha,archivo_origen FROM carga_archivos_origen WHERE TRUE
ON CONFLICT (supermercado,fecha,archivo_origen) DO NOTHING;
INSERT INTO supermercados.procedencias (supermercado,fecha,producto_id,archivo_id,registro_origen)
SELECT p.supermercado,p.fecha,p.producto_id,a.archivo_id,p.registro_origen FROM carga_procedencias p
JOIN supermercados.archivos_origen a USING (supermercado,fecha,archivo_origen);
\ir comprobar_carga.sql
COMMIT;
