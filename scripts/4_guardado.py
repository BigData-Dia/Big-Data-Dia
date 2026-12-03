"""Tarea 3.4: validar, guardar y recuperar los resultados de la preparación común."""
import argparse
import importlib.util
from pathlib import Path
import pandas as pd

BASE = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('transformacion_dia', BASE/'scripts/3_transformacion.py')
transformacion = importlib.util.module_from_spec(spec)
spec.loader.exec_module(transformacion)


def validar(original, preparados, apartados, procedencias):
    obligatorios = ['producto_id','nombre','precio_centimos','categorias','fecha_captura','supermercado','moneda']
    def posiciones(df):
        return set(zip(df.archivo_origen, df.registro_origen))
    validas, excluidas, todas = posiciones(procedencias), posiciones(apartados), posiciones(original)
    controles = {
        'obligatorios': preparados[obligatorios].notna().all().all() and preparados.nombre.str.strip().ne('').all() and preparados.producto_id.str.strip().ne('').all() and preparados.categorias.map(len).gt(0).all(),
        'clave_unica': not preparados.duplicated(['supermercado','producto_id','fecha_captura']).any(),
        'precio_entero_positivo': pd.api.types.is_integer_dtype(preparados.precio_centimos) and preparados.precio_centimos.gt(0).all(),
        'fecha_utc': str(preparados.fecha_captura.dtype) == 'datetime64[ns, UTC]',
        'moneda_y_supermercado': preparados.moneda.eq('EUR').all() and preparados.supermercado.eq('dia').all(),
        'contenido': (preparados.unidad_contenido.isna() | preparados.unidad_contenido.isin(['KG','L','UD','M'])).all() and (preparados.cantidad_contenido.isna() | (preparados.cantidad_contenido.gt(0) & preparados.cantidad_contenido.lt(float('inf')))).all() and preparados.cantidad_contenido.isna().eq(preparados.unidad_contenido.isna()).all(),
        'procedencias': not procedencias.duplicated(['archivo_origen','registro_origen']).any() and set(procedencias.producto_id)==set(preparados.producto_id),
        'balance_posiciones': not (validas & excluidas) and validas | excluidas == todas and len(validas)+len(excluidas)==len(original) and len(apartados)==len(excluidas),
        'archivos_localizables': all((BASE/p).is_file() for p in original.archivo_origen.unique()),
        'motivos': apartados.motivo.notna().all() and apartados.motivo.str.strip().ne('').all(),
    }
    for nombre, cumple in controles.items():
        if not cumple:
            raise ValueError('Control no superado: '+nombre)
    return controles


def normalizar_listas(df):
    # Arrow devuelve arrays en columnas anidadas; se normaliza solo su representación.
    def convertir(valor):
        if isinstance(valor,dict):
            return {k:convertir(v) for k,v in valor.items()}
        if isinstance(valor,list) or hasattr(valor,'tolist'):
            return [convertir(v) for v in (valor if isinstance(valor,list) else valor.tolist())]
        return valor
    df = df.copy()
    for col in df.select_dtypes(include='object'):
        df[col] = df[col].map(convertir)
    return df


def comparar(primero, segundo):
    for a,b in zip(primero,segundo):
        pd.testing.assert_frame_equal(normalizar_listas(a),normalizar_listas(b),check_dtype=True,check_exact=True)


def ejecutar(carpeta, salida=None):
    tablas = transformacion.preparar(carpeta)
    original, preparados, apartados, procedencias = tablas
    print('Captura:',carpeta.name)
    print('Controles:',validar(*tablas))
    prueba = preparados.copy(deep=True)
    if prueba.empty:
        raise ValueError('No hay productos para la prueba de error.')
    prueba.loc[prueba.index[0],'precio_centimos'] = -1
    try:
        validar(original,prueba,apartados,procedencias)
    except ValueError as error:
        if 'precio_entero_positivo' not in str(error):
            raise
        print('Error intencionado detectado:',error)
    else:
        raise AssertionError('No se detectó el precio negativo.')
    repetidas = transformacion.preparar(carpeta)
    comparar(tablas,repetidas)
    print('Reproducibilidad: dos preparaciones iguales, incluidos tipos.')
    transformacion.resumen(*tablas)
    destino = (salida or BASE/'data/processed/parquet/dia') / carpeta.name
    destino.mkdir(parents=True,exist_ok=True)
    validar(*tablas)
    for nombre,tabla in [('productos',preparados),('apartados',apartados),('procedencias',procedencias)]:
        archivo = destino/(nombre+'.parquet')
        tabla.to_parquet(archivo,index=False)
        recuperada = pd.read_parquet(archivo)
        comparar([tabla.reset_index(drop=True)],[recuperada])
    print('Tres Parquet guardados y recuperados con contenido y tipos iguales:',destino)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('captura',nargs='?')
    parser.add_argument('--salida',type=Path,help='Raíz alternativa para verificar sin sustituir resultados existentes.')
    args = parser.parse_args()
    for carpeta in transformacion.capturas(args.captura):
        ejecutar(carpeta,args.salida)
