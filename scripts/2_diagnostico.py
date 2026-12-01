
import json
from pathlib import Path

import pandas as pd


# 0. CONFIGURACIÓN -------------------------------------------------------

# Si CAPTURA es None, se selecciona la captura más reciente.
# Para elegir una concreta:
# CAPTURA = "2026-11-09T13-32-49-511162Z"
CAPTURA = None

PROJECT_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_DIR / "data" / "raw"


# 1. LOCALIZAR LA CAPTURA ------------------------------------------------

if CAPTURA is None:
    capturas = sorted(
        [
            carpeta
            for carpeta in RAW_DIR.iterdir()
            if carpeta.is_dir()
            and (carpeta / "metadata.json").exists()
            and (carpeta / "categories").is_dir()
        ],
        key=lambda carpeta: carpeta.name,
        reverse=True,
    )

    if not capturas:
        raise FileNotFoundError("No se han encontrado capturas válidas.")

    carpeta = capturas[0]

else:
    carpeta = RAW_DIR / CAPTURA

if not carpeta.exists():
    raise FileNotFoundError(f"No existe la captura: {carpeta}")

carpeta_categorias = carpeta / "categories"

if not carpeta_categorias.is_dir():
    raise FileNotFoundError(
        f"No existe la carpeta de categorías: {carpeta_categorias}"
    )

print("CAPTURA ANALIZADA:", carpeta.name)


# 2. CARGAR LOS ARCHIVOS ORIGINALES --------------------------------------

productos = []

archivos = sorted(carpeta_categorias.glob("*.json"))

if not archivos:
    raise FileNotFoundError("No hay archivos JSON en la carpeta categories.")

for archivo in archivos:

    datos = json.loads(archivo.read_text(encoding="utf-8-sig"))

    if not isinstance(datos, dict):
        raise ValueError(f"El archivo {archivo.name} no contiene un objeto JSON.")

    if not isinstance(datos.get("products"), list):
        raise ValueError(
            f"El archivo {archivo.name} no contiene una lista 'products'."
        )

    # Guardamos cada producto y añadimos información de procedencia
    # para saber de qué archivo procede.
    for producto in datos["products"]:

        registro = producto.copy()

        registro["_archivo"] = archivo.name
        registro["_subcategoria_id"] = datos.get("id")
        registro["_subcategoria_nombre"] = datos.get("name")

        productos.append(registro)


# Aplanamos los productos para examinarlos con pandas.
original = pd.json_normalize(productos)

if not productos:
    raise ValueError(
        "La captura no contiene productos para diagnosticar."
    )

# Campos que queremos estudiar.
campos = [
    "id",
    "sku_id",
    "brand",
    "display_name",
    "categories",
    "thumbnail",
    "price",
    "price_per_unit",
    "measure_unit",
    "currency",
    "cantidad_contenido",
    "unidad_contenido",
]


# 3. EXAMINAR LA ESTRUCTURA ----------------------------------------------

print("\n--- ESTRUCTURA DE LOS DATOS ---")

print("Número de archivos de subcategorías:", len(archivos))
print("Número de filas y columnas:", original.shape)

print("\nTipos de datos:")
print(original.dtypes)

print("\nPrimeros registros:")
print(
    original.reindex(columns=campos)
    .head()
    .to_string(index=False, max_colwidth=40)
)


# 4. COMPROBAR VALORES AUSENTES Y TEXTOS VACÍOS --------------------------

print("\n--- VALORES AUSENTES ---")

datos_relevantes = original.reindex(columns=campos)

ausencias = datos_relevantes.isna().sum()

print("Valores ausentes en los campos relevantes:")
print(ausencias)


def es_texto_vacio(valor):

    if isinstance(valor, str):
        return valor.strip() == ""

    return False


vacios = datos_relevantes.map(es_texto_vacio).sum()

print("\nTextos vacíos o compuestos solo por espacios:")
print(vacios)


# 5. COMPROBAR PRODUCTOS REPETIDOS ---------------------------------------

print("\n--- DUPLICADOS E IDENTIFICADORES ---")

# Convertimos los productos a texto para poder comparar
# también los campos que contienen listas u objetos.
textos_completos = []

textos_sin_categoria = []

for producto in productos:

    producto_original = {
        clave: valor
        for clave, valor in producto.items()
        if clave not in [
            "_archivo",
            "_subcategoria_id",
            "_subcategoria_nombre",
        ]
    }

    texto = json.dumps(
        producto_original,
        sort_keys=True,
        ensure_ascii=False
    )

    textos_completos.append(texto)

    # Se crea una copia sin el campo categories.
    # Así podemos detectar productos iguales que aparecen
    # en distintas categorías.
    producto_sin_categoria = producto_original.copy()
    producto_sin_categoria.pop("categories", None)

    texto_sin_categoria = json.dumps(
        producto_sin_categoria,
        sort_keys=True,
        ensure_ascii=False
    )

    textos_sin_categoria.append(texto_sin_categoria)


productos_como_texto = pd.Series(textos_completos)
productos_sin_categoria = pd.Series(textos_sin_categoria)

repeticiones_completas = productos_como_texto.duplicated().sum()

repeticiones_sin_categoria = (
    productos_sin_categoria.duplicated().sum()
)

ids = datos_relevantes["id"]

repeticiones_id = ids.duplicated().sum()

ids_repetidos = ids[
    ids.duplicated(keep=False)
].nunique()

print("Registros completos repetidos:", repeticiones_completas)

print(
    "Registros repetidos al excluir la categoría:",
    repeticiones_sin_categoria
)

print("Productos únicos según su ID:", ids.nunique())

print(
    "Veces que aparece un ID después de su primera aparición:",
    repeticiones_id
)

print("IDs que aparecen más de una vez:", ids_repetidos)

print(
    "Un ID repetido puede corresponder a un producto "
    "presente en varias subcategorías."
)


# 6. COMPROBAR CATEGORÍAS -----------------------------------------------

print("\n--- CATEGORÍAS ---")

nombres_categorias = []

for producto in productos:

    categorias_producto = producto.get("categories")

    if isinstance(categorias_producto, list):

        for categoria in categorias_producto:

            if isinstance(categoria, dict):
                nombre = categoria.get("name")

                if isinstance(nombre, str):
                    nombres_categorias.append(nombre)


categorias = pd.Series(nombres_categorias, dtype="object")

print("Categorías diferentes:", categorias.nunique())

print("\nNúmero de apariciones por categoría:")
print(categorias.value_counts())


def no_tiene_categorias(valor):

    if not isinstance(valor, list):
        return True

    if len(valor) == 0:
        return True

    return False


categorias_vacias = datos_relevantes["categories"].map(
    no_tiene_categorias
).sum()


print(
    "\nApariciones sin una lista de categorías informada:",
    categorias_vacias
)


# 7. COMPROBAR UNIDADES --------------------------------------------------

print("\n--- UNIDADES DE MEDIDA ---")

unidades = datos_relevantes["measure_unit"]

print("Unidades encontradas:")
print(unidades.value_counts(dropna=False))


# No imponemos una lista de unidades permitidas.
# Primero examinamos los valores que devuelve DIA.


# 8. COMPROBAR VALORES NUMÉRICOS ----------------------------------------

print("\n--- PRECIOS Y CANTIDADES ---")

precios = pd.to_numeric(
    original["price"],
    errors="coerce"
)

precios_referencia = pd.to_numeric(
    original["price_per_unit"],
    errors="coerce"
)

cantidades = pd.to_numeric(
    original["cantidad_contenido"],
    errors="coerce"
)


precios_no_numericos = (
    original["price"].notna()
    & precios.isna()
)

precios_referencia_no_numericos = (
    original["price_per_unit"].notna()
    & precios_referencia.isna()
)

cantidades_no_numericas = (
    original["cantidad_contenido"].notna()
    & cantidades.isna()
)


print(
    "Precios informados que no se interpretan como números:",
    precios_no_numericos.sum()
)

print(
    "Precios por unidad que no se interpretan como números:",
    precios_referencia_no_numericos.sum()
)

print(
    "Cantidades informadas que no se interpretan como números:",
    cantidades_no_numericas.sum()
)

print(
    "Precios iguales o inferiores a cero:",
    (precios <= 0).sum()
)

print(
    "Precios por unidad iguales o inferiores a cero:",
    (precios_referencia <= 0).sum()
)

print(
    "Cantidades iguales o inferiores a cero:",
    (cantidades <= 0).sum()
)


# Resumen de monedas.
print("\nMonedas encontradas:")
print(original["currency"].value_counts(dropna=False))


# 9. COMPROBAR MARCAS ----------------------------------------------------

print("\n--- MARCAS ---")

marcas = datos_relevantes["brand"]

marcas_vacias = marcas.isna().sum()

marcas_con_espacios = marcas.map(
    lambda valor: (
        isinstance(valor, str)
        and valor != valor.strip()
    )
).sum()

print("Marcas ausentes:", marcas_vacias)

print(
    "Marcas con espacios al principio o al final:",
    marcas_con_espacios
)

print("Marcas diferentes:", marcas.nunique())


# 10. COMPROBAR METADATA DE LA CAPTURA ----------------------------------

print("\n--- METADATA DE LA CAPTURA ---")

archivo_metadata = carpeta / "metadata.json"

metadata = json.loads(
    archivo_metadata.read_text(encoding="utf-8-sig")
)

print("Fecha de obtención:", metadata.get("started_at"))
print("Fecha de finalización:", metadata.get("finished_at"))
print("Estado de la captura:", metadata.get("status"))

resumen = metadata.get("summary", {})

print(
    "Subcategorías esperadas:",
    resumen.get("expected_subcategories")
)

print(
    "Subcategorías descargadas correctamente:",
    resumen.get("successful_subcategories")
)

print("Errores registrados:", len(metadata.get("errors", [])))

for error in metadata.get("errors", []):
    print("-", error)


# Comprobamos los códigos HTTP de las peticiones realizadas.
peticiones = metadata.get("requests", [])

estados_http = pd.Series([
    peticion.get("http_status")
    for peticion in peticiones
])

print("\nEstados HTTP de las peticiones:")
print(estados_http.value_counts(dropna=False))


print("\n--- FIN DEL DIAGNÓSTICO ---")