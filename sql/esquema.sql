-- Tarea 4.1. Modelo común del ejemplo del profesor, adaptado a la procedencia DIA.
-- Ejecutar en una base PostgreSQL existente. No crea la base ni carga datos.
-- La creación de tablas se hace una sola vez; si ya existen, se detiene.
\set ON_ERROR_STOP on
SET client_encoding = 'UTF8';
BEGIN;

CREATE SCHEMA IF NOT EXISTS supermercados;

CREATE TABLE supermercados.productos (
    supermercado TEXT NOT NULL,
    producto_id TEXT NOT NULL,
    nombre TEXT NOT NULL,
    marca TEXT,
    imagen_url TEXT,
    CONSTRAINT productos_pk PRIMARY KEY (supermercado, producto_id),
    CONSTRAINT supermercado_normalizado
        CHECK (supermercado <> '' AND supermercado = lower(btrim(supermercado))),
    CONSTRAINT producto_id_no_vacio
        CHECK (producto_id <> '' AND producto_id = btrim(producto_id)),
    CONSTRAINT nombre_no_vacio CHECK (btrim(nombre) <> ''),
    CONSTRAINT marca_no_vacia CHECK (marca IS NULL OR btrim(marca) <> ''),
    CONSTRAINT imagen_url_no_vacia CHECK (imagen_url IS NULL OR btrim(imagen_url) <> '')
);

CREATE TABLE supermercados.categorias (
    supermercado TEXT NOT NULL,
    categoria_id BIGINT GENERATED ALWAYS AS IDENTITY,
    nombre TEXT NOT NULL,
    CONSTRAINT categorias_pk PRIMARY KEY (supermercado, categoria_id),
    CONSTRAINT categorias_nombre_unico UNIQUE (supermercado, nombre),
    CONSTRAINT categorias_supermercado_normalizado
        CHECK (supermercado <> '' AND supermercado = lower(btrim(supermercado))),
    CONSTRAINT categoria_nombre_normalizado CHECK (nombre <> '' AND nombre = btrim(nombre))
);

CREATE TABLE supermercados.productos_categorias (
    supermercado TEXT NOT NULL,
    producto_id TEXT NOT NULL,
    categoria_id BIGINT NOT NULL,
    CONSTRAINT productos_categorias_pk PRIMARY KEY (supermercado, producto_id, categoria_id),
    CONSTRAINT productos_categorias_producto_fk FOREIGN KEY (supermercado, producto_id)
        REFERENCES supermercados.productos (supermercado, producto_id),
    CONSTRAINT productos_categorias_categoria_fk FOREIGN KEY (supermercado, categoria_id)
        REFERENCES supermercados.categorias (supermercado, categoria_id)
);

CREATE TABLE supermercados.precios (
    supermercado TEXT NOT NULL,
    fecha DATE NOT NULL,
    producto_id TEXT NOT NULL,
    precio_centimos BIGINT NOT NULL,
    unidad_contenido TEXT NOT NULL,
    cantidad_contenido NUMERIC,
    CONSTRAINT precios_pk PRIMARY KEY (supermercado, fecha, producto_id),
    CONSTRAINT precios_producto_fk FOREIGN KEY (supermercado, producto_id)
        REFERENCES supermercados.productos (supermercado, producto_id),
    CONSTRAINT fecha_finita CHECK (isfinite(fecha)),
    CONSTRAINT precio_positivo CHECK (precio_centimos > 0),
    CONSTRAINT unidad_admitida CHECK (unidad_contenido IN ('KG', 'L', 'UD')),
    CONSTRAINT cantidad_positiva_finita CHECK (
        cantidad_contenido IS NULL
        OR (cantidad_contenido > 0 AND cantidad_contenido < 'Infinity'::NUMERIC)
    )
);

CREATE TABLE supermercados.archivos_origen (
    supermercado TEXT NOT NULL,
    fecha DATE NOT NULL,
    archivo_id BIGINT GENERATED ALWAYS AS IDENTITY,
    archivo_origen TEXT NOT NULL,
    CONSTRAINT archivos_origen_pk PRIMARY KEY (supermercado, fecha, archivo_id),
    CONSTRAINT archivos_origen_ruta_unica UNIQUE (supermercado, fecha, archivo_origen),
    CONSTRAINT archivos_supermercado_normalizado
        CHECK (supermercado <> '' AND supermercado = lower(btrim(supermercado))),
    CONSTRAINT archivos_fecha_finita CHECK (isfinite(fecha)),
    CONSTRAINT archivo_origen_no_vacio
        CHECK (archivo_origen <> '' AND archivo_origen = btrim(archivo_origen))
);

CREATE TABLE supermercados.procedencias (
    supermercado TEXT NOT NULL,
    fecha DATE NOT NULL,
    producto_id TEXT NOT NULL,
    archivo_id BIGINT NOT NULL,
    registro_origen BIGINT NOT NULL,
    CONSTRAINT procedencias_pk PRIMARY KEY (supermercado, fecha, archivo_id, registro_origen),
    CONSTRAINT procedencias_precio_fk FOREIGN KEY (supermercado, fecha, producto_id)
        REFERENCES supermercados.precios (supermercado, fecha, producto_id),
    CONSTRAINT procedencias_archivo_fk FOREIGN KEY (supermercado, fecha, archivo_id)
        REFERENCES supermercados.archivos_origen (supermercado, fecha, archivo_id),
    CONSTRAINT registro_origen_no_negativo CHECK (registro_origen >= 0)
);

CREATE INDEX procedencias_precio_idx
    ON supermercados.procedencias (supermercado, fecha, producto_id);
CREATE INDEX precios_producto_fecha_idx
    ON supermercados.precios (supermercado, producto_id, fecha);
CREATE INDEX productos_categorias_categoria_idx
    ON supermercados.productos_categorias (supermercado, categoria_id);

COMMENT ON TABLE supermercados.productos IS
    'Ficha por supermercado y producto; no almacena un histórico de nombres o marcas.';
COMMENT ON TABLE supermercados.categorias IS
    'Categorías originales de cada supermercado; no son equivalencias entre cadenas.';
COMMENT ON TABLE supermercados.productos_categorias IS
    'Relación muchos a muchos de la ficha de producto con sus categorías actuales.';
COMMENT ON TABLE supermercados.precios IS
    'Precio y contenido por producto y día UTC; una captura diaria por supermercado.';
COMMENT ON TABLE supermercados.archivos_origen IS
    'Ruta del archivo RAW por supermercado y fecha, conservando la carpeta de captura.';
COMMENT ON TABLE supermercados.procedencias IS
    'Apariciones originales que justifican una observación de precio.';
COMMENT ON COLUMN supermercados.procedencias.registro_origen IS
    'DIA: índice desde cero en products del JSON de categoría; no es una línea del archivo.';
COMMENT ON COLUMN supermercados.productos.producto_id IS
    'Identificador de la fuente como texto, incluidos packs; no identifica equivalencias entre cadenas.';
COMMENT ON COLUMN supermercados.categorias.categoria_id IS
    'Generado por PostgreSQL; el CSV identifica la categoría por supermercado y nombre.';
COMMENT ON COLUMN supermercados.precios.fecha IS
    'Día UTC de started_at de metadata.json; no es la fecha de modificación del producto.';
COMMENT ON COLUMN supermercados.precios.precio_centimos IS
    'Precio de la presentación completa en céntimos de euro; no es precio por kg o litro.';
COMMENT ON COLUMN supermercados.precios.cantidad_contenido IS
    'Contenido total en unidad_contenido, positivo y finito o NULL cuando se desconoce.';
COMMENT ON COLUMN supermercados.archivos_origen.archivo_id IS
    'Generado por PostgreSQL; el CSV utiliza la ruta de archivo para resolver esta referencia.';

COMMIT;
