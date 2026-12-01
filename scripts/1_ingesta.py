#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Captura de categorías y productos de DIA.

Requiere Python >= 3.10 y la biblioteca requests.

Salida:
  data/raw/<fecha-hora>/categories.json                 menú de DIA, con las categorías y subcategorías
  data/raw/<fecha-hora>/categories/<id>-<nombre>.json   una subcategoría con todos sus productos, paginados y unidos
  data/raw/<fecha-hora>/metadata.json                   registro de la captura
"""

# Permite obtener fechas y usar la zona horaria UTC.
from datetime import datetime, timezone
# Permite calcular huellas de contenido para detectar páginas repetidas.
import hashlib
# Permite leer y guardar JSON.
import json
# Permite buscar patrones de texto y validar identificadores.
import re
# Permite quitar tildes de los nombres de archivo.
import unicodedata
# Permite construir rutas y trabajar con archivos y carpetas.
from pathlib import Path
# Permite introducir pausas entre peticiones.
import time
# Permite codificar identificadores para usarlos dentro de una URL.
from urllib.parse import quote
# Biblioteca externa que realiza las peticiones HTTP.
import requests


BASE_URL = "https://www.dia.es"
MENU_URL = f"{BASE_URL}/api/v1/common-aggregator/menu-data"
PRODUCTS_URL = f"{BASE_URL}/api/v1/plp-back/l1/all/{{parent_id}}/reduced"

CABECERAS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/157.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "es-ES,es;q=0.9",
    "Referer": f"{BASE_URL}/",
    "Origin": BASE_URL,
}

# Timeout: 10 s para conectar y 30 s sin recibir datos.
TIMEOUT = (10, 30)
# Pausa antes de cada petición.
PAUSE = 1
# Máximo de páginas por subcategoría. Para probar: 2. Para la extracción completa: 100.
MAX_PAGES = 100
# __file__ es este script; resolve() obtiene su ruta absoluta, el primer parent es scripts/ y el segundo, la raíz del proyecto.
PROJECT_DIR = Path(__file__).resolve().parent.parent

# Si es True, se omiten los nodos "Todo X" (agregados de toda la categoría).
# Incluirlos duplicaría productos al descargar las subcategorías.
OMITIR_AGREGADOS = True

# Unidades de peso que se reconocen en el nombre, con el factor para pasarlas a kilos.
# Solo se usan cuando measure_unit es KILO.
FACTORES_PESO = {
    "kg": 1,
    "g": 0.001,
}

# Medidas de DIA cuyo nombre se puede interpretar con FACTORES_PESO.
MEDIDAS_PESO = {"KILO"}

# Busca un número (con coma o punto decimal) seguido de una unidad de peso.
PATRON_CANTIDAD = re.compile(r"(\d+(?:[.,]\d+)?)\s*(kg|g)\b", re.IGNORECASE)
# Detecta multipacks como "6 x 330 g" o "pack"; en esos casos el contenido es ambiguo.
PATRON_MULTIPACK = re.compile(r"\d\s*[x×]\s*\d|\bpacks?\b", re.IGNORECASE)


# Hace una petición GET y devuelve el JSON y el registro de la petición. No guarda nada.
def pedir_json(sesion, url, params=None):

    registro = {"url": url, "file": None, "http_status": None, "error": None}

    try:
        # Espera antes de la petición para no saturar el servidor.
        time.sleep(PAUSE)
        respuesta = sesion.get(url, params=params, timeout=TIMEOUT)

        # Guarda la URL final y el código HTTP.
        registro.update(url=respuesta.url, http_status=respuesta.status_code)

        # Lanza HTTPError si el código indica un error 4xx o 5xx.
        respuesta.raise_for_status()
        return respuesta.json(), registro

    # Captura errores de conexión, timeout, HTTP o JSON inválido.
    except (requests.RequestException, ValueError) as error:
        registro["error"] = f"{type(error).__name__}: {error}"
        return None, registro


# Escribe el contenido en un archivo nuevo, con sangría, y anota su ruta en el registro.
def guardar_json(destino, captura, contenido, registro):

    # x crea un archivo nuevo sin sobrescribir; encoding UTF-8 para escribir texto.
    # indent=2 lo deja con sangría; ensure_ascii=False conserva tildes y ñ.
    with destino.open("x", encoding="utf-8") as archivo:
        json.dump(contenido, archivo, ensure_ascii=False, indent=2)

    # Guarda la ruta relativa del archivo dentro de la captura.
    registro["file"] = destino.relative_to(captura).as_posix()


# Convierte un nombre en un fragmento seguro para nombres de archivo:
# sin tildes, en minúsculas y con cualquier carácter que no sea letra o número sustituido por "_".
def nombre_seguro(texto):

    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")
    seguro = re.sub(r"[^a-z0-9]+", "_", sin_tildes.lower()).strip("_")
    return seguro or "sin_nombre"


# Extrae el peso del nombre del producto, en kilos, solo si la medida de DIA es de peso.
# Devuelve None si el nombre no permite una lectura clara.
def extraer_cantidad(nombre, medida):

    if not isinstance(nombre, str) or medida not in MEDIDAS_PESO:
        return None

    # Los multipacks no se interpretan: "6 x 330 g" es ambiguo.
    if PATRON_MULTIPACK.search(nombre):
        return None

    coincidencias = PATRON_CANTIDAD.findall(nombre)

    # Si hay más de una cantidad, el nombre es ambiguo.
    if len(coincidencias) != 1:
        return None

    numero, unidad = coincidencias[0]

    # La coma decimal se cambia por punto antes de convertir a número.
    cantidad = float(numero.replace(",", ".")) * FACTORES_PESO[unidad.lower()]

    if cantidad <= 0:
        return None

    # Redondea para eliminar errores de coma flotante, por ejemplo 0.21000000000000002.
    return round(cantidad, 6)


# Convierte el menú de DIA a una lista de categorías con sus subcategorías.
def normalizar_menu(datos):

    resultados = []

    for categoria in datos["categories"]:

        subcategorias = []
        for hijo in categoria.get("children", []):
            if OMITIR_AGREGADOS and hijo.get("name", "").startswith("Todo "):
                continue
            subcategorias.append({"id": hijo["id"], "name": hijo["name"]})

        resultados.append({
            "id": categoria["id"],
            "name": categoria["name"],
            "icon_url": f"{BASE_URL}{categoria['icon']}" if categoria.get("icon") else None,
            "categories": subcategorias,
        })

    return {"count": len(resultados), "results": resultados}


# Recibe el JSON original del menú de DIA y devuelve la lista de subcategorías a consultar.
# Cada subcategoría incluye el id de su categoría principal, necesario para la URL de productos.
def obtener_subcategorias(datos):

    if not isinstance(datos, dict) or not isinstance(datos.get("categories"), list):
        raise ValueError("El menú no contiene un array 'categories'.")

    subcategorias = []
    vistos = set()

    for categoria in datos["categories"]:

        if not isinstance(categoria, dict):
            raise ValueError("Una categoría principal no es un objeto.")

        identificador_padre = categoria.get("id")
        if not isinstance(identificador_padre, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", identificador_padre):
            raise ValueError(f"ID de categoría no válido: {identificador_padre!r}")

        # En DIA las subcategorías están en 'children'.
        for subcategoria in categoria.get("children", []):

            if not isinstance(subcategoria, dict):
                raise ValueError("Una subcategoría no es un objeto.")

            identificador = subcategoria.get("id")
            nombre = subcategoria.get("name", "")

            if not isinstance(identificador, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", identificador):
                raise ValueError(f"ID de subcategoría no válido: {identificador!r}")

            if OMITIR_AGREGADOS and isinstance(nombre, str) and nombre.startswith("Todo "):
                continue

            if identificador in vistos:
                continue

            vistos.add(identificador)
            subcategorias.append({"parent_id": identificador_padre, "id": identificador, "name": nombre})

    if not subcategorias:
        raise ValueError("El menú no contiene subcategorías consultables.")

    return subcategorias


# Convierte un producto de DIA al formato guardado.
# Los datos se guardan tal como vienen; la cantidad se extrae del nombre cuando es posible.
def convertir_producto(item, subcategoria):

    precios = item.get("prices") or {}
    url = item.get("url")
    imagen = item.get("image")
    nombre = item.get("display_name")
    medida = precios.get("measure_unit")

    return {
        "id": item.get("object_id"),
        "sku_id": item.get("sku_id"),
        "brand": item.get("brand"),
        "display_name": nombre,
        "share_url": f"{BASE_URL}{url}" if url else None,
        "thumbnail": f"{BASE_URL}{imagen}" if imagen else None,
        "categories": [{
            "id": subcategoria["id"],
            "name": subcategoria["name"],
        }],
        "price": precios.get("price"),
        "price_per_unit": precios.get("price_per_unit"),
        "measure_unit": medida,
        "currency": precios.get("currency"),
        "cantidad_contenido": extraer_cantidad(nombre, medida),
        "unidad_contenido": medida,
    }


# Organiza la respuesta de una subcategoría. Se guarda un único archivo por subcategoría.
def normalizar_subcategoria(subcategoria, productos):

    return {
        "id": subcategoria["id"],
        "name": subcategoria["name"],
        "products": [convertir_producto(p, subcategoria) for p in productos],
    }


# Descarga todas las páginas de una subcategoría, las une y guarda un único archivo categories/<id>-<nombre>.json.
def descargar_subcategoria(sesion, subcategoria, captura, metadata):

    url = PRODUCTS_URL.format(parent_id=quote(subcategoria["parent_id"], safe=""))

    resultado = {
        "id": subcategoria["id"],
        "name": subcategoria["name"],
        "products": 0,
        "success": False,
        "bloqueado": False,
    }

    productos = []
    firmas = set()
    total_esperado = None
    error = None
    ultimo_registro = None

    for pagina in range(1, MAX_PAGES + 1):

        datos, registro = pedir_json(
            sesion, url, params={"category_id": subcategoria["id"], "page": pagina},
        )
        metadata["requests"].append(registro)
        ultimo_registro = registro

        # Un 401, 403 o 429 indica permisos insuficientes o límite del servidor.
        if registro["http_status"] in (401, 403, 429):
            resultado["bloqueado"] = True

        if datos is None:
            error = registro["error"]
            break

        if not isinstance(datos, dict) or not isinstance(datos.get("items"), list):
            error = f"Página {pagina}: falta el array 'items'."
            break

        # El total de la subcategoría se lee de la primera página.
        if pagina == 1:
            total_esperado = (datos.get("current_subcategory") or {}).get("total_items")

        items = datos["items"]

        # Una página vacía indica el final de la subcategoría.
        if not items:
            break

        # Detecta si DIA devuelve una página repetida.
        firma = hashlib.sha256(
            json.dumps(items, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()

        if firma in firmas:
            metadata["errors"].append(f"{subcategoria['id']}: la página {pagina} repite la anterior.")
            break

        firmas.add(firma)
        productos.extend(items)

        # Si ya se han recogido todos los productos anunciados, no hace falta pedir más páginas.
        if isinstance(total_esperado, int) and len(productos) >= total_esperado:
            break

    if error is None and isinstance(total_esperado, int) and total_esperado != len(productos):
        metadata["errors"].append(
            f"{subcategoria['id']}: total esperado {total_esperado}, productos descargados {len(productos)}."
        )

    resultado["products"] = len(productos)

    # Solo se guarda el archivo si la descarga de la subcategoría no ha tenido errores.
    if error is None and ultimo_registro is not None:
        nombre_archivo = f"{subcategoria['id']}-{nombre_seguro(subcategoria['name'])}.json"
        destino = captura / "categories" / nombre_archivo
        guardar_json(destino, captura, normalizar_subcategoria(subcategoria, productos), ultimo_registro)
        resultado["success"] = True
    elif error is not None:
        print(f"  ERROR: {error}")

    return resultado


# Organiza la captura completa y guarda el registro.
def main():

    inicio = datetime.now(timezone.utc)
    captura = PROJECT_DIR / "data" / "raw" / inicio.strftime("%Y%m%dT%H%M%S.%fZ")
    (captura / "categories").mkdir(parents=True, exist_ok=False)

    metadata = {
        "source": BASE_URL,
        "started_at": inicio.isoformat(),
        "status": "in_progress",
        "summary": {"expected_subcategories": 0, "successful_subcategories": 0},
        "requests": [],
        "errors": [],
    }

    resumen = metadata["summary"]
    print(f"Destino: {captura}")

    try:

        with requests.Session() as sesion:

            sesion.headers.update(CABECERAS)

            # Visita la página principal para establecer la sesión con DIA.
            try:
                time.sleep(PAUSE)
                respuesta = sesion.get(f"{BASE_URL}/", timeout=TIMEOUT)
                respuesta.raise_for_status()
            except requests.RequestException as error:
                raise ValueError(f"No se pudo establecer la sesión con DIA: {error}") from error

            # Descarga el menú, lo convierte al formato guardado y lo guarda como categories.json.
            datos, registro = pedir_json(sesion, MENU_URL)
            metadata["requests"].append(registro)

            if datos is None:
                raise ValueError(f"No se pudo obtener el menú: {registro['error']}")

            guardar_json(captura / "categories.json", captura, normalizar_menu(datos), registro)

            # Extrae las subcategorías a consultar, con el id de su categoría principal.
            subcategorias = obtener_subcategorias(datos)
            resumen["expected_subcategories"] = len(subcategorias)

            for indice, subcategoria in enumerate(subcategorias, start=1):

                print(f"[{indice}/{len(subcategorias)}] {subcategoria['name']} ({subcategoria['id']})")

                resultado = descargar_subcategoria(sesion, subcategoria, captura, metadata)

                if resultado["success"]:
                    resumen["successful_subcategories"] += 1

                print(
                    f"  Productos: {resultado['products']} | "
                    f"Guardada: {'Sí' if resultado['success'] else 'No'}"
                )

                # Si el servidor bloquea o limita, no se insiste con el resto de subcategorías.
                if resultado["bloqueado"]:
                    break

        if resumen["successful_subcategories"] == resumen["expected_subcategories"]:
            metadata["status"] = "complete"
        else:
            metadata["status"] = "partial" if resumen["successful_subcategories"] else "failed"

    # Captura una interrupción solicitada desde el teclado, normalmente Ctrl+C.
    except KeyboardInterrupt:
        metadata["status"] = "interrupted"
        metadata["errors"].append("Captura interrumpida por el usuario.")

    # Captura valores inválidos, claves ausentes, tipos inesperados y errores de archivos.
    except (ValueError, KeyError, TypeError, OSError) as error:
        metadata["status"] = "failed"
        metadata["errors"].append(str(error))
        print(f"ERROR: {error}")

    # Se escribe siempre el registro, incluso si la captura falla.
    finally:
        metadata["finished_at"] = datetime.now(timezone.utc).isoformat()
        with (captura / "metadata.json").open("x", encoding="utf-8") as archivo:
            json.dump(metadata, archivo, ensure_ascii=False, indent=2)

    print(f"\nEstado: {metadata['status']}")
    print(f"Subcategorías descargadas: {resumen['successful_subcategories']}/{resumen['expected_subcategories']}")
    print(f"Registro de la captura: {captura / 'metadata.json'}")

    return 0 if metadata["status"] == "complete" else 2


# Inicia la captura y devuelve el código de salida.
if __name__ == "__main__":
    raise SystemExit(main())
