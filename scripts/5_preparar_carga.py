"""Tarea 4.2: validar Parquet DIA y exportar los seis CSV comunes y ZIP."""
import argparse
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import pandas as pd

BASE = Path(__file__).resolve().parent.parent
COLUMNAS = {
    'productos': ['supermercado','producto_id','nombre','marca','imagen_url'],
    'categorias': ['supermercado','nombre'],
    'productos_categorias': ['supermercado','producto_id','categoria_nombre'],
    'precios': ['supermercado','fecha','producto_id','precio_centimos','unidad_contenido','cantidad_contenido'],
    'archivos_origen': ['supermercado','fecha','archivo_origen'],
    'procedencias': ['supermercado','fecha','producto_id','archivo_origen','registro_origen'],
}


def exportar(captura, salida):
    if Path(captura).name != captura or captura in {'.','..'}:
        raise ValueError('Indica un nombre de captura, no una ruta.')
    carpeta = BASE/'data/processed/parquet/dia'/captura
    datos = pd.read_parquet(carpeta/'productos.parquet')
    origen = pd.read_parquet(carpeta/'procedencias.parquet')
    fechas = pd.to_datetime(datos['fecha_captura'],utc=True,errors='raise')
    if datos.empty or fechas.isna().any() or fechas.dt.date.nunique()!=1 or not datos.supermercado.eq('dia').all():
        raise ValueError('El lote debe contener productos DIA de un único día UTC.')
    fecha = fechas.dt.strftime('%Y-%m-%d').iloc[0]
    if datos.producto_id.duplicated().any():
        raise ValueError('IDs repetidos.')
    for campo in ['producto_id','nombre']:
        if datos[campo].isna().any() or not datos[campo].str.strip().eq(datos[campo]).all() or datos[campo].eq('').any():
            raise ValueError('Texto obligatorio inválido: '+campo)
    for campo in ['marca','imagen_url']:
        s=datos[campo].dropna()
        if not s.str.strip().eq(s).all() or s.eq('').any():
            raise ValueError('Texto opcional inválido: '+campo)
    if not pd.api.types.is_integer_dtype(datos.precio_centimos) or datos.precio_centimos.isna().any() or not datos.precio_centimos.gt(0).all():
        raise ValueError('Precios no enteros positivos.')
    cantidades=datos.cantidad_contenido.dropna()
    if not (cantidades.gt(0) & cantidades.lt(float('inf'))).all():
        raise ValueError('Cantidades inválidas.')
    if origen[['producto_id','archivo_origen','registro_origen']].isna().any().any() or origen.duplicated(['archivo_origen','registro_origen']).any():
        raise ValueError('Procedencias incompletas o repetidas.')
    if not pd.api.types.is_integer_dtype(origen.registro_origen) or origen.registro_origen.lt(0).any() or set(origen.producto_id)!=set(datos.producto_id):
        raise ValueError('Procedencias incompatibles.')
    for archivo in origen.archivo_origen:
        if not isinstance(archivo,str) or not archivo.strip() or archivo!=archivo.strip():
            raise ValueError('Ruta de origen inválida.')
    # El contrato común admite solo KG/L/UD. Conservar las exclusiones fuera del ZIP.
    valido=datos.unidad_contenido.isin(['KG','L','UD'])
    excluidos=datos.loc[~valido].copy()
    excluidos['motivo']='unidad_ausente_o_no_admitida_en_contrato_comun'
    datos=datos.loc[valido].copy()
    if datos.empty:
        raise ValueError('No hay productos compatibles para exportar.')
    origen_excluido=origen.loc[origen.producto_id.isin(excluidos.producto_id)].copy()
    origen=origen.loc[origen.producto_id.isin(datos.producto_id)].copy()
    datos['fecha']=fecha
    origen=origen.assign(supermercado='dia',fecha=fecha)
    relaciones=[]
    for r in datos.itertuples():
        cats=list(r.categorias)
        if not cats or len(cats)!=len(set(cats)) or any(not isinstance(c,str) or not c.strip() or c!=c.strip() for c in cats):
            raise ValueError('Categorías inválidas.')
        relaciones.extend({'supermercado':'dia','producto_id':r.producto_id,'categoria_nombre':c} for c in cats)
    relaciones=pd.DataFrame(relaciones)
    categorias=relaciones[['supermercado','categoria_nombre']].drop_duplicates().rename(columns={'categoria_nombre':'nombre'}).sort_values('nombre')
    archivos=origen[['supermercado','fecha','archivo_origen']].drop_duplicates().sort_values('archivo_origen')
    tablas={'productos':datos,'categorias':categorias,'productos_categorias':relaciones,'precios':datos,'archivos_origen':archivos,'procedencias':origen}
    destino=salida/'dia'/captura
    destino.mkdir(parents=True,exist_ok=True)
    for nombre,tabla in tablas.items():
        tabla[COLUMNAS[nombre]].to_csv(destino/(nombre+'.csv'),index=False,encoding='utf-8',na_rep='')
    revision=BASE/'data/processed/revision_carga/dia'/captura
    revision.mkdir(parents=True,exist_ok=True)
    excluidos.to_parquet(revision/'productos_excluidos.parquet',index=False)
    origen_excluido.to_parquet(revision/'procedencias_excluidas.parquet',index=False)
    informe={'captura':captura,'fecha':fecha,'productos_parquet':len(datos)+len(excluidos),'productos_excluidos':len(excluidos),'procedencias_excluidas':len(origen_excluido),'filas_csv':{k:len(v) for k,v in tablas.items()},'ejemplos_precios':datos[['producto_id','precio_centimos','cantidad_contenido','unidad_contenido']].head(2).to_dict('records')}
    (revision/'resumen.json').write_text(json.dumps(informe,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
    zip_path=destino.parent/(captura+'.zip')
    with ZipFile(zip_path,'w',ZIP_DEFLATED) as z:
        for nombre in COLUMNAS:
            z.write(destino/(nombre+'.csv'),nombre+'.csv')
    print(json.dumps(informe,ensure_ascii=False,indent=2,default=str))
    print('CSV:',destino,'ZIP:',zip_path)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('captura')
    parser.add_argument('--salida',type=Path,default=BASE/'data/processed/sql')
    args=parser.parse_args()
    exportar(args.captura,args.salida.resolve())
