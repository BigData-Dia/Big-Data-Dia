#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""Prepara y revisa las tablas de DIA de la Tarea 3.3.

Uso: python scripts/3_transformacion.py [ruta/productos_dia.json]
Sin ruta, revisa las capturas del formato diagnosticado en data/raw.
Con --guardar, exporta las dos tablas a data/processed/<captura>/.
"""

import argparse
import json
import re
import tempfile
from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

from promociones import extraer_promociones


BASE = Path(__file__).resolve().parent.parent
DATA_DIR = BASE / "data"
REFERENCE_SCALES = {'100 GR.': ('KILO', 10), '100 ML.': ('LITRO', 10)}
REFERENCE_UNITS = {'KILO', 'LITRO', 'UNIDAD', 'LAVADO', 'DOCENA', 'METRO'}
UNIT_CONVERSIONS = {
    'kg': ('kg', Decimal('1')),
    'g': ('kg', Decimal('0.001')),
    'mg': ('kg', Decimal('0.000001')),
    'l': ('l', Decimal('1')),
    'dl': ('l', Decimal('0.1')),
    'cl': ('l', Decimal('0.01')),
    'ml': ('l', Decimal('0.001')),
    'km': ('m', Decimal('1000')),
    'm': ('m', Decimal('1')),
    'cm': ('m', Decimal('0.01')),
    'mm': ('m', Decimal('0.001')),
    'unidad': ('unidad', Decimal('1')),
}
CONTENT_PATTERN = re.compile(
    r"(?<![\w.,])(?:(?P<count>\d+)\s*[x×]\s*)?"
    r"(?P<quantity>\d+(?:[.,]\d+)?)\s*"
    r"(?P<unit>kg|mg|g|ml|cl|dl|litros?|l|unidades?|uds?\.?|km|cm|mm|metros?|m)"
    r"\s*(?:aprox\.?)?\s*$",
    re.IGNORECASE,
)
PACKAGING_PATTERN = re.compile(
    r"\b(botella|botellín|brik|brick|tetrabrik|bote|lata|tarro|"
    r"bandeja|bolsa|saco|caja|estuche|tubo|sobre|tarrina|pack)\b",
    re.IGNORECASE,
)


def extract_content(name: str) -> tuple[int | None, int | float | None, str | None]:
    """Devuelve el número de contenidos y su tamaño individual en kg, l, m o unidad."""
    match = CONTENT_PATTERN.search(name)
    if match is None:
        return None, None, None

    quantity = Decimal(match['quantity'].replace(',', '.'))
    count = int(match['count'] or 1)
    if not quantity or not count or name[:match.start()].rstrip().endswith('+'):
        return None, None, None
    unit = match['unit'].lower().rstrip('.')
    if unit.startswith('ud') or unit.startswith('unidad'):
        unit = 'unidad'
        if quantity != quantity.to_integral_value():
            return None, None, None
        count *= int(quantity)
        quantity = Decimal(1)
    elif unit.startswith('litro'):
        unit = 'l'
    elif unit.startswith('metro'):
        unit = 'm'

    unit, factor = UNIT_CONVERSIONS[unit]
    quantity *= factor
    number = int(quantity) if quantity == quantity.to_integral_value() else float(quantity)
    return count, number, unit


def clean_text(value: Any) -> str | None:
    if value is None:
        return None
    return str(value).strip() or None


# 1. CARGAR LOS ORIGINALES ------------------------------------------------
def load_originals(data: dict[str, Any], source: Path) -> list[dict[str, Any]]:
    source = source.resolve()
    filename = source.relative_to(BASE).as_posix() if source.is_relative_to(BASE) else source.as_posix()
    originals = []
    for category_index, category in enumerate(data['categories']):
        category_name = clean_text(category.get('name')) or clean_text(category.get('id'))
        for item_index, item in enumerate(category['items']):
            originals.append({
                'captured_at': data.get('captured_at'),
                'categoria': category_name,
                'registro_original': item,
                'origen': {
                    'archivo': filename,
                    'ruta_json': f'/categories/{category_index}/items/{item_index}',
                },
            })
    return originals


# 2. APLICAR TRANSFORMACIONES ---------------------------------------------
def transform_product(item: dict[str, Any], category: str | None) -> dict[str, Any]:
    product_id = clean_text(item.get('object_id'))
    name = clean_text(item.get('display_name'))
    count, size, unit = extract_content(name or '')
    packaging = PACKAGING_PATTERN.search(name or '')
    image = clean_text(item.get('image'))
    price_data = item.get('prices') or {}

    product = {
        'producto_id': product_id,
        'categorias': [category] if category else [],
        'nombre': name,
        'marca': clean_text(item.get('brand')),
        'supermercado': 'DIA',
        'envase': packaging.group().lower() if packaging else None,
        'imagen_url': urljoin('https://www.dia.es/', image) if image else None,
        'cantidad_contenidos': count,
        'unidad_contenido': unit,
        'tamano_unidad': size,
    }
    product.update(extraer_promociones(item))
    price = product['precio_centimos']
    product['precio_por_unidad_centimos'] = int(
        (Decimal(price) / count).quantize(Decimal('1'), rounding=ROUND_HALF_UP)
    ) if price is not None and count else None

    reference = product['precio_referencia_centimos']
    reference_unit = (clean_text(price_data.get('measure_unit')) or '').upper()
    reference_unit, factor = REFERENCE_SCALES.get(reference_unit, (reference_unit, 1))
    # La corrección se limita al valor anómalo confirmado en la Tarea 3.2.
    if product_id == '157027' and reference_unit == 'LITRO' and reference == 224167:
        reference = 224
    product['unidad_precio_referencia'] = reference_unit if reference_unit in REFERENCE_UNITS else None
    product['precio_referencia_centimos'] = (
        reference * factor if reference is not None and reference_unit in REFERENCE_UNITS else None
    )
    product['moneda'] = (clean_text(price_data.get('currency')) or '').upper() or None
    return product


# 3. SEPARAR LOS CASOS QUE NECESITAN REVISIÓN -------------------------------
def review_reason(product: dict[str, Any], item: dict[str, Any]) -> str | None:
    if not product['producto_id']:
        return 'id_ausente'
    if not product['fecha_captura']:
        return 'fecha_ausente_o_invalida'
    if not product['nombre']:
        return 'nombre_ausente'
    if not product['categorias']:
        return 'categoria_ausente'
    if product['moneda'] != 'EUR':
        return 'moneda_ausente_o_no_prevista'
    price = (item.get('prices') or {}).get('price')
    if price is not None and not product['precio_centimos']:
        return 'precio_invalido'
    return None


def commercial_fields(product: dict[str, Any], item: dict[str, Any]) -> tuple:
    fields = (
        'nombre', 'marca', 'cantidad_contenidos', 'tamano_unidad', 'unidad_contenido',
        'precio_centimos', 'precio_anterior_centimos', 'precio_referencia_centimos',
        'unidad_precio_referencia', 'moneda',
    )
    prices = item.get('prices') or {}
    return tuple(product[field] for field in fields) + (
        prices.get('is_promo_price'), prices.get('is_club_price'),
    )


# 4. REUNIR LAS APARICIONES VÁLIDAS -----------------------------------------
def prepare_tables(originals: list[dict[str, Any]]) -> tuple[list[dict], list[dict]]:
    work = deepcopy(originals)
    groups = {}
    apartados = []
    brands = {}
    for row in work:
        item = row['registro_original']
        product = transform_product(item, row['categoria'])
        try:
            captured = datetime.fromisoformat((row['captured_at'] or '').replace('Z', '+00:00'))
            product['fecha_captura'] = (
                captured.astimezone(timezone.utc).isoformat().replace('+00:00', 'Z')
                if captured.utcoffset() is not None else None
            )
        except ValueError:
            product['fecha_captura'] = None
        if product['marca']:
            brand = product['marca']
            product['marca'] = brands.setdefault(brand.casefold(), brand)

        reason = review_reason(product, item)
        if reason:
            apartados.append({**row, 'motivo': reason})
        else:
            key = product['producto_id'], product['fecha_captura']
            groups.setdefault(key, []).append((row, product))

    preparados = []
    for appearances in groups.values():
        signatures = {
            commercial_fields(product, row['registro_original']) for row, product in appearances
        }
        if len(signatures) > 1:
            apartados.extend({**row, 'motivo': 'conflicto_mismo_producto'} for row, _ in appearances)
            continue

        first_row, product = appearances[0]
        promotions = []
        product['categorias'] = list(dict.fromkeys(row['categoria'] for row, _ in appearances))
        product['origenes'] = [row['origen'] for row, _ in appearances]
        product['imagen_url'] = next(
            (p['imagen_url'] for _, p in appearances if p['imagen_url']), None
        )
        for row, _ in appearances:
            for promotion in row['registro_original'].get('promotions') or []:
                if promotion not in promotions:
                    promotions.append(promotion)
        # Recalcula los resúmenes de ofertas y conserva los precios ya normalizados.
        summary = extraer_promociones({
            'prices': first_row['registro_original'].get('prices'),
            'promotions': promotions,
        })
        product.update({key: value for key, value in summary.items() if key not in {
            'precio_centimos', 'precio_anterior_centimos', 'precio_referencia_centimos',
            'unidad_precio_referencia', 'moneda',
        }})
        preparados.append(product)
    return preparados, apartados


# 5. REVISAR LOS RESULTADOS ------------------------------------------------
def review_results(originals: list[dict], preparados: list[dict], apartados: list[dict]) -> None:
    def position(origin):
        return origin['archivo'], origin['ruta_json']

    valid_origins = [origin for product in preparados for origin in product['origenes']]
    accounted = valid_origins + [row['origen'] for row in apartados]
    if Counter(map(position, accounted)) != Counter(position(row['origen']) for row in originals):
        raise ValueError('Cada aparición original debe quedar representada una sola vez.')

    merged = len(valid_origins) - len(preparados)
    print(f'Originales: {len(originals)} apariciones')
    print(f'Preparados: {len(preparados)} productos por captura')
    print(f'Apartados: {len(apartados)} apariciones')
    print(f'Procedencias válidas: {len(valid_origins)}')
    print(f'Balance: {len(originals)} = {len(preparados)} preparados '
          f'+ {len(apartados)} apartados + {merged} apariciones adicionales reunidas.')
    print('Motivos de los apartados:', dict(Counter(row['motivo'] for row in apartados)))

    by_origin = {position(row['origen']): row['registro_original'] for row in originals}
    print('\nANTES Y DESPUÉS: DOS REGISTROS QUE ENTRAN EN EL RESULTADO')
    for product in preparados[:2]:
        item = by_origin[position(product['origenes'][0])]
        original_price = (item.get('prices') or {}).get('price')
        print(f"{product['producto_id']} | marca {item.get('brand')!r} → {product['marca']!r} "
              f"| precio {original_price} EUR → {product['precio_centimos']} céntimos")
    if preparados:
        print('\nEJEMPLO DE LA TABLA PREPARADA')
        print(json.dumps(preparados[0], ensure_ascii=False))


def save_table(rows: list[dict], destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode='w', encoding='utf-8', dir=destination.parent,
            suffix='.tmp', delete=False,
        ) as file:
            temporary_path = Path(file.name)
            json.dump(rows, file, ensure_ascii=False, indent=2, allow_nan=False)
            file.write('\n')
        temporary_path.replace(destination)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
    print(f'{len(rows)} registros guardados en {destination}')


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', nargs='?', type=Path, help='Captura JSON a transformar')
    parser.add_argument('--guardar', action='store_true', help='Exporta las tablas JSON')
    args = parser.parse_args()
    sources = [args.source] if args.source else sorted(
        (DATA_DIR / 'raw').glob('*/productos_dia.json')
    )
    if not sources:
        parser.error('No hay capturas productos_dia.json en data/raw.')
    for source in sources:
        data = json.loads(source.read_text(encoding='utf-8-sig'))
        originals = load_originals(data, source)
        preparados, apartados = prepare_tables(originals)
        print(f'\nRECUENTOS DE LA CAPTURA {source.parent.name}')
        review_results(originals, preparados, apartados)
        if args.guardar:
            destination = DATA_DIR / 'processed' / source.resolve().parent.name
            save_table(preparados, destination / 'productos_dia.json')
            save_table(apartados, destination / 'apartados.json')


if __name__ == '__main__':
    main()
