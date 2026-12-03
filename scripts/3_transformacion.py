"""Tarea 3.3: preparar una captura nueva de DIA sin modificar los originales."""
import argparse
import json
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path
import pandas as pd

BASE = Path(__file__).resolve().parent.parent
UNIDADES = {"kg": ("KG", 1), "g": ("KG", .001), "gr": ("KG", .001),
            "l": ("L", 1), "lt": ("L", 1), "ml": ("L", .001), "cl": ("L", .01),
            "m": ("M", 1), "ud": ("UD", 1), "uds": ("UD", 1),
            "unidad": ("UD", 1), "unidades": ("UD", 1)}
PATRON = re.compile(r"(?<![\w.,])(?:(\d+)\s*[x×]\s*)?(\d+(?:[.,]\d+)?)\s*(kg|gr|g|lt|ml|cl|l|unidades|unidad|uds|ud|m)\s*(?:aprox\.?)?\s*$", re.I)


def convertir_a_centimos(valor):
    if valor is None or pd.isna(valor):
        return pd.NA
    try:
        numero = Decimal(str(valor).replace(',', '.')) * 100
        if not numero.is_finite() or numero <= 0 or numero != numero.to_integral_value() or numero > 2**63-1:
            return pd.NA
        return int(numero)
    except InvalidOperation:
        return pd.NA


def contenido(nombre, cantidad, medida):
    # La cantidad de la ingesta ya está en kg o litros: no volver a escalarla.
    if cantidad is not None and pd.notna(cantidad) and medida in {'KILO', 'LITRO'}:
        try:
            numero = float(cantidad)
            if numero > 0 and numero < float('inf'):
                return numero, {'KILO': 'KG', 'LITRO': 'L'}[medida], 'ingesta'
        except (ValueError, TypeError):
            pass
    # Solo inferir una expresión final inequívoca; los tamaños compuestos quedan desconocidos.
    nombre = str(nombre or '')
    match = PATRON.search(nombre)
    if not match or '+' in nombre or nombre[:match.start()].rstrip().endswith(('x', '×')):
        return pd.NA, pd.NA, 'desconocido'
    count, value, unit = match.groups()
    unidad, factor = UNIDADES[unit.lower()]
    total = Decimal(value.replace(',', '.')) * Decimal(count or '1') * Decimal(str(factor))
    if total <= 0 or (unidad == 'UD' and total != total.to_integral_value()):
        return pd.NA, pd.NA, 'desconocido'
    return float(total), unidad, 'nombre'


def capturas(captura=None):
    carpetas = [BASE / 'data/raw' / captura] if captura else sorted((BASE / 'data/raw').iterdir())
    result = [p for p in carpetas if p.is_dir() and (p/'metadata.json').is_file() and (p/'categories').is_dir()]
    if not result:
        raise ValueError('No hay capturas del formato nuevo con metadata.json y categories/.')
    return result


def preparar(carpeta):
    # 1. CARGAR ORIGINALES Y PROCEDENCIAS
    registros = []
    for archivo in sorted((carpeta/'categories').glob('*.json')):
        datos = json.loads(archivo.read_text(encoding='utf-8-sig'))
        for posicion, producto in enumerate(datos['products']):
            registros.append({**producto, 'archivo_origen': archivo.relative_to(BASE).as_posix(),
                              'registro_origen': posicion})
    if not registros:
        raise ValueError('Captura sin productos.')
    original = pd.json_normalize(registros)
    original['archivo_origen'] = original['archivo_origen'].astype('string')
    original['registro_origen'] = original['registro_origen'].astype('Int64')
    metadata = json.loads((carpeta/'metadata.json').read_text(encoding='utf-8-sig'))
    fecha = pd.to_datetime(metadata['started_at'], utc=True, errors='raise')
    # 2. TRANSFORMAR SOBRE UNA COPIA
    trabajo = original.copy().rename(columns={'id':'producto_id', 'display_name':'nombre',
        'brand':'marca', 'thumbnail':'imagen_url', 'categories':'categorias'})
    for campo in ['producto_id','nombre','marca','imagen_url']:
        if campo not in trabajo:
            trabajo[campo] = pd.NA
        trabajo[campo] = trabajo[campo].astype('string').str.strip().replace('', pd.NA)
    trabajo['categorias'] = trabajo['categorias'].map(lambda xs: list(dict.fromkeys(
        x['name'].strip() for x in (xs or []) if isinstance(x,dict) and isinstance(x.get('name'),str) and x['name'].strip())))
    trabajo['precio_centimos'] = pd.array(original['price'].map(convertir_a_centimos), dtype='Int64')
    inferencias = [contenido(r.get('display_name'), r.get('cantidad_contenido'), r.get('measure_unit')) for r in registros]
    trabajo['cantidad_contenido'] = pd.array([x[0] for x in inferencias], dtype='Float64')
    trabajo['unidad_contenido'] = pd.array([x[1] for x in inferencias], dtype='string')
    trabajo['origen_contenido'] = pd.array([x[2] for x in inferencias], dtype='string')
    trabajo['fecha_captura'] = fecha
    trabajo['supermercado'] = pd.Series('dia', index=trabajo.index, dtype='string')
    trabajo['moneda'] = original['currency'].astype('string').str.strip().str.upper()
    # 3. APARTAR CON MOTIVO, SIN INVENTAR CANTIDADES DESCONOCIDAS
    motivos = pd.Series('', index=trabajo.index, dtype='string')
    condiciones = [('id_ausente', trabajo.producto_id.isna()), ('nombre_ausente', trabajo.nombre.isna()),
        ('categorias_ausentes', trabajo.categorias.map(len).eq(0)),
        ('precio_ausente_o_invalido', trabajo.precio_centimos.isna()),
        ('moneda_no_prevista', trabajo.moneda.ne('EUR').fillna(True))]
    for motivo, condicion in condiciones:
        motivos.loc[motivos.eq('') & condicion] = motivo
    campos = ['nombre','marca','precio_centimos','cantidad_contenido','unidad_contenido']
    variantes = trabajo.groupby('producto_id')[campos].nunique(dropna=False)
    conflictos = variantes.index[variantes.gt(1).any(axis=1)]
    motivos.loc[trabajo.producto_id.isin(conflictos)] = 'conflicto_mismo_producto'
    apartados = original.loc[motivos.ne('')].copy().reset_index(drop=True)
    apartados['motivo'] = pd.array(motivos.loc[motivos.ne('')], dtype='string')
    # 4. REUNIR APARICIONES COMPATIBLES Y CONSERVAR TODAS LAS PROCEDENCIAS
    validos = trabajo.loc[motivos.eq('')].copy()
    columnas = ['producto_id','nombre','marca','categorias','imagen_url','precio_centimos',
        'cantidad_contenido','unidad_contenido','origen_contenido','fecha_captura','supermercado','moneda']
    preparados = validos[columnas].groupby('producto_id',sort=False,as_index=False).agg({
        c: (lambda listas: list(dict.fromkeys(x for xs in listas for x in xs))) if c=='categorias' else 'first'
        for c in columnas if c!='producto_id'})
    procedencias = validos[['producto_id','archivo_origen','registro_origen']].reset_index(drop=True)
    # 5. REVISAR DOS EJEMPLOS Y EL BALANCE, SIN GUARDAR
    return original, preparados, apartados, procedencias


def resumen(original, preparados, apartados, procedencias):
    print('Originales:',len(original),'Preparados:',len(preparados),'Apartados:',len(apartados),
          'Apariciones reunidas:',len(procedencias)-len(preparados))
    print('Motivos:', apartados.motivo.value_counts().to_dict())
    for _, row in preparados.head(2).iterrows():
        origen = procedencias.loc[procedencias.producto_id.eq(row.producto_id)].iloc[0]
        raw = original.loc[original.archivo_origen.eq(origen.archivo_origen) & original.registro_origen.eq(origen.registro_origen)].iloc[0]
        print(row.producto_id, raw['price'], 'EUR ->',row.precio_centimos,'centimos;',origen.archivo_origen,origen.registro_origen)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('captura', nargs='?')
    args = parser.parse_args()
    for carpeta in capturas(args.captura):
        print('Captura:',carpeta.name)
        resumen(*preparar(carpeta))
