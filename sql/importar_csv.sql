-- Incluido por cargar.sql: los nombres de CSV son estables, como en el ejemplo.
\set carga_directorio_anterior `python -c "from pathlib import Path; print(Path.cwd().as_posix())"`
\if :SHELL_ERROR
    DO $$ BEGIN RAISE EXCEPTION 'No se pudo obtener el directorio; comprueba Python en PATH'; END $$;
\endif
\cd :carpeta_csv
\copy carga_productos (supermercado,producto_id,nombre,marca,imagen_url) FROM 'productos.csv' WITH (FORMAT CSV,HEADER true,ENCODING 'UTF8')
\copy carga_categorias (supermercado,nombre) FROM 'categorias.csv' WITH (FORMAT CSV,HEADER true,ENCODING 'UTF8')
\copy carga_productos_categorias (supermercado,producto_id,categoria_nombre) FROM 'productos_categorias.csv' WITH (FORMAT CSV,HEADER true,ENCODING 'UTF8')
\copy carga_precios (supermercado,fecha,producto_id,precio_centimos,unidad_contenido,cantidad_contenido) FROM 'precios.csv' WITH (FORMAT CSV,HEADER true,ENCODING 'UTF8')
\copy carga_archivos_origen (supermercado,fecha,archivo_origen) FROM 'archivos_origen.csv' WITH (FORMAT CSV,HEADER true,ENCODING 'UTF8')
\copy carga_procedencias (supermercado,fecha,producto_id,archivo_origen,registro_origen) FROM 'procedencias.csv' WITH (FORMAT CSV,HEADER true,ENCODING 'UTF8')
\cd :carga_directorio_anterior
\unset carga_directorio_anterior
