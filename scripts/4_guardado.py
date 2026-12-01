import json
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path
import pandas as pd

# .parent.parent porque el script está dentro de la carpeta scripts/
BASE = Path(__file__).resolve().parent.parent
SUPERMERCADO = "dia"
carpeta_raw = BASE / "data/raw"


def convertir_a_centimos(valor):
    # Decimal permite convertir "4.65" en 465 sin errores de coma flotante.
    if pd.isna(valor):
        return pd.NA
    try:
        texto = str(valor).replace("€", "").replace(",", ".").strip()
        centimos = Decimal(texto) * 100
        if not centimos.is_finite() or centimos <= 0:
            return pd.NA
        if centimos != centimos.to_integral_value() or centimos > 2**63 - 1:
            return pd.NA
        return int(centimos)
    except InvalidOperation:
        return pd.NA


def extraer_categorias(valor):
    nombres = []
    if isinstance(valor, list):
        for categoria in valor:
            if isinstance(categoria, dict):
                nombre = categoria.get("name") or categoria.get("title")
            else:
                nombre = categoria
            if isinstance(nombre, str):
                nombre = nombre.strip()
                if nombre and nombre not in nombres:
                    nombres.append(nombre)
    return nombres


def reunir_categorias(listas):
    nombres = []
    for lista in listas:
        for nombre in lista:
            if nombre not in nombres:
                nombres.append(nombre)
    return nombres


PATRON_CANTIDAD = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*(kg|g|gr|l|lt|ml|cl|ud|uds|unidad|unidades)\b",
    flags=re.IGNORECASE,
)


def inferir_cantidad_y_unidad(fila):
    cant = fila["cantidad_contenido"]
    unid = fila["unidad_contenido"]
    if pd.notna(cant) and pd.notna(unid):
        return cant, unid
    nombre = fila["nombre"]
    if pd.notna(nombre):
        coincidencia = PATRON_CANTIDAD.search(str(nombre))
        if coincidencia:
            cant_inferida = coincidencia.group(1).replace(",", ".")
            unid_inferida = coincidencia.group(2).upper()
            return (
                cant if pd.notna(cant) else cant_inferida,
                unid if pd.notna(unid) else unid_inferida,
            )
    return cant, unid


if not carpeta_raw.is_dir():
    raise FileNotFoundError(f"No existe la carpeta raw: {carpeta_raw}")

for carpeta in sorted(carpeta_raw.iterdir()):
    if not carpeta.is_dir() or not any(carpeta.rglob("*.json")):
        continue

    CAPTURA = carpeta.name
    carpeta_salida = BASE / "data/processed/parquet" / SUPERMERCADO / CAPTURA

    productos_guardados = carpeta_salida / "productos.parquet"
    apartados_guardados = carpeta_salida / "apartados.parquet"
    procedencias_guardadas = carpeta_salida / "procedencias.parquet"

    if (
        productos_guardados.is_file()
        and apartados_guardados.is_file()
        and procedencias_guardadas.is_file()
    ):
        print("Captura ya procesada:", CAPTURA)
        continue

    print("\n========================================================")
    print("Procesando captura:", CAPTURA)

    # 1. CARGAR LOS ORIGINALES -----------------------------------------------
    productos = []
    archivos = sorted(
        p for p in carpeta.rglob("*.json")
        if p.name.lower() not in {"categories.json", "categorias.json", "indice.json"}
    )
    origenes = []

    def extraer_categorias_dia(datos, archivo):
        nombres = []
        breadcrumb = datos.get("breadcrumb") or datos.get("plp_view", {}).get("breadcrumb")
        if isinstance(breadcrumb, list):
            for item in breadcrumb:
                if isinstance(item, dict):
                    nombre = item.get("name") or item.get("title")
                    if isinstance(nombre, str):
                        nombre = nombre.strip()
                        if nombre and nombre.lower() not in {"inicio", "home"} and nombre not in nombres:
                            nombres.append(nombre)
        if not nombres:
            rel = archivo.relative_to(carpeta)
            for parte in rel.parts:
                limpio = Path(parte).stem.strip()
                if limpio and limpio.lower() != "categories" and limpio not in nombres:
                    nombres.append(limpio)
        return nombres

    for archivo in archivos:
        datos = json.loads(archivo.read_text(encoding="utf-8-sig"))
        registro_archivo = 0

        if isinstance(datos, list):
            lista_productos = datos
        elif isinstance(datos.get("plp_view"), dict) and isinstance(datos["plp_view"].get("products"), list):
            lista_productos = datos["plp_view"]["products"]
        elif isinstance(datos.get("products"), list):
            lista_productos = datos["products"]
        else:
            lista_productos = []

        categorias_archivo = extraer_categorias_dia(datos, archivo)

        for producto in lista_productos:
            if not isinstance(producto, dict):
                continue
            item = dict(producto)
            if "categories" not in item or not item["categories"]:
                item["categories"] = categorias_archivo
            productos.append(item)
            origenes.append((archivo.relative_to(BASE).as_posix(), registro_archivo))
            registro_archivo += 1

    if not productos:
        print(f"Aviso: no se encontraron productos en la captura {CAPTURA}, se omite.")
        continue

    # Aplana los objetos JSON para examinarlos con pandas; conserva los nombres originales.
    original = pd.json_normalize(productos)
    original["archivo_origen"] = pd.array([o[0] for o in origenes], dtype="string")
    original["registro_origen"] = pd.array([o[1] for o in origenes], dtype="Int64")

    # 2. APLICAMOS TRANSFORMACIONES ----------------------------------------------
    trabajo = original.copy()

    trabajo = trabajo.rename(columns={
        "object_id": "producto_id",
        "display_name": "nombre",
        "brand": "marca",
        "categories": "categorias",
        "image": "imagen_url",
        "measure.unit_size": "cantidad_contenido",
        "prices.measure_unit": "unidad_contenido",
    })

    if "producto_id" not in trabajo:
        for col in ["sku_id", "id", "product_id"]:
            if col in trabajo:
                trabajo = trabajo.rename(columns={col: "producto_id"})
                break

    if "nombre" not in trabajo and "name" in trabajo:
        trabajo = trabajo.rename(columns={"name": "nombre"})

    if "imagen_url" not in trabajo:
        for col in ["image_url", "thumbnail", "img"]:
            if col in trabajo:
                trabajo = trabajo.rename(columns={col: "imagen_url"})
                break

    for col_faltante in ["producto_id", "nombre", "marca", "imagen_url", "cantidad_contenido", "unidad_contenido"]:
        if col_faltante not in trabajo:
            trabajo[col_faltante] = pd.NA

    # 2.1. Limpiamos las columnas de texto
    for campo in ["producto_id", "nombre", "marca", "imagen_url", "unidad_contenido"]:
        trabajo[campo] = trabajo[campo].astype("string").str.strip().replace("", pd.NA)

    trabajo["categorias"] = trabajo["categorias"].map(extraer_categorias)

    serie_precio = original.get(
        "prices.price",
        original.get("price", pd.Series(pd.NA, index=original.index)),
    )
    trabajo["precio_centimos"] = pd.array(
        serie_precio.map(convertir_a_centimos),
        dtype="Int64",
    )

    inferidos = trabajo[["nombre", "cantidad_contenido", "unidad_contenido"]].apply(
        inferir_cantidad_y_unidad, axis=1
    )
    trabajo["cantidad_contenido"] = [x[0] for x in inferidos]
    trabajo["unidad_contenido"] = pd.Series([x[1] for x in inferidos], index=trabajo.index, dtype="string")

    cantidad_original = trabajo["cantidad_contenido"].copy()
    trabajo["cantidad_contenido"] = pd.to_numeric(
        trabajo["cantidad_contenido"], errors="coerce"
    ).astype("Float64")

    # 2.2. Cambiamos unidades y cantidades (ej: 500g a 0,5kg)
    trabajo["unidad_contenido"] = trabajo["unidad_contenido"].str.upper().str.strip()
    trabajo["unidad_contenido"] = trabajo["unidad_contenido"].replace({
        "GR": "G",
        "GRAMOS": "G",
        "LT": "L",
        "LITROS": "L",
        "UNIDAD": "UD",
        "UNIDADES": "UD",
        "UDS": "UD",
    })

    en_gramos = trabajo["unidad_contenido"].eq("G").fillna(False)
    en_centilitros = trabajo["unidad_contenido"].eq("CL").fillna(False)
    en_mililitros = trabajo["unidad_contenido"].eq("ML").fillna(False)

    trabajo.loc[en_gramos, "cantidad_contenido"] /= 1000
    trabajo.loc[en_centilitros, "cantidad_contenido"] /= 100
    trabajo.loc[en_mililitros, "cantidad_contenido"] /= 1000
    trabajo["unidad_contenido"] = trabajo["unidad_contenido"].replace({
        "G": "KG",
        "CL": "L",
        "ML": "L",
    })

    # 3. SEPARAR LOS CASOS QUE NECESITAN REVISIÓN ------------------------------
    motivos = pd.Series("", index=trabajo.index, dtype="string")

    cantidad_informada = (
        cantidad_original.notna()
        & cantidad_original.astype("string").str.strip().ne("").fillna(False)
    )
    cantidad_invalida = cantidad_informada & (
        trabajo["cantidad_contenido"].isna()
        | trabajo["cantidad_contenido"].le(0).fillna(False)
        | trabajo["cantidad_contenido"].isin([float("inf"), float("-inf")])
    )

    condiciones = [
        ("id_ausente", trabajo["producto_id"].isna()),
        ("nombre_ausente", trabajo["nombre"].isna()),
        ("categorias_ausentes", trabajo["categorias"].map(len).eq(0)),
        ("precio_ausente_o_invalido", trabajo["precio_centimos"].isna()),
        ("cantidad_invalida", cantidad_invalida),
        ("unidad_ausente_o_no_prevista", ~trabajo["unidad_contenido"].isin(["KG", "L", "UD"])),
    ]

    for motivo, condicion in condiciones:
        motivos.loc[motivos.eq("") & condicion] = motivo

    campos_comparacion = [
        "nombre", "marca", "precio_centimos", "cantidad_contenido", "unidad_contenido",
        "prices.price_per_unit", "prices.measure_unit",
        "is_pack", "pack_size", "total_units",
    ]
    comparacion = trabajo.reindex(columns=campos_comparacion)
    variaciones = comparacion.groupby(trabajo["producto_id"]).nunique(dropna=False)
    hay_conflicto = variaciones.gt(1).any(axis=1)
    ids_conflictivos = variaciones.index[hay_conflicto]

    motivos.loc[trabajo["producto_id"].isin(ids_conflictivos)] = "conflicto_mismo_producto"

    apartados = original.loc[motivos.ne("")].copy()
    apartados["motivo"] = motivos.loc[motivos.ne("")]

    # 4. REUNIR LAS APARICIONES VÁLIDAS ---------------------------------------
    columnas_salida = [
        "producto_id", "nombre", "marca", "categorias", "imagen_url",
        "precio_centimos", "unidad_contenido", "cantidad_contenido",
    ]
    validos = trabajo.loc[motivos.eq(""), columnas_salida].copy()

    preparados = validos.groupby("producto_id", as_index=False, sort=False).agg(
        nombre=("nombre", "first"),
        marca=("marca", "first"),
        categorias=("categorias", reunir_categorias),
        imagen_url=("imagen_url", "first"),
        precio_centimos=("precio_centimos", "first"),
        unidad_contenido=("unidad_contenido", "first"),
        cantidad_contenido=("cantidad_contenido", "first"),
    )

    procedencias = trabajo.loc[
        motivos.eq(""), ["producto_id", "archivo_origen", "registro_origen"]
    ].copy().reset_index(drop=True)
    if procedencias.duplicated(["archivo_origen", "registro_origen"]).any():
        raise ValueError("Una posición original tiene más de una procedencia")
    if set(procedencias["producto_id"]) != set(preparados["producto_id"]):
        raise ValueError("Las procedencias no cubren los productos preparados")

    # 5. REVISAR LOS RESULTADOS ----------------------------------------------
    ejemplos = pd.DataFrame({
        "producto_id": trabajo["producto_id"],
        "precio_original_eur": serie_precio,
        "precio_centimos": trabajo["precio_centimos"],
        "cantidad_original": cantidad_original,
        "cantidad_preparada": trabajo["cantidad_contenido"],
        "unidad_original": original.get(
            "prices.measure_unit", pd.Series(pd.NA, index=original.index)
        ),
        "unidad_preparada": trabajo["unidad_contenido"],
    })
    print("\nANTES Y DESPUÉS: DOS REGISTROS QUE ENTRAN EN EL RESULTADO")
    print(ejemplos.loc[motivos.eq("")].head(2).to_string(index=False))

    apariciones_reunidas = len(validos) - len(preparados)
    print("\nRECUENTOS DE LA CAPTURA:", CAPTURA)
    print("Originales:", len(original), "apariciones")
    print("Preparados:", len(preparados), "productos")
    print("Apartados:", len(apartados), "apariciones")
    print("Apariciones adicionales reunidas con el mismo producto:", apariciones_reunidas)
    print(
        f"Balance: {len(original)} = {len(preparados)} preparados"
        f" + {len(apartados)} apartados + {apariciones_reunidas} apariciones reunidas."
    )

    print("\nMOTIVOS DE LOS APARTADOS")
    print(apartados["motivo"].value_counts())
    print("\nEJEMPLO DE LA TABLA PREPARADA")
    print(preparados.head().to_string(index=False, max_colwidth=45))
    print("\nEJEMPLO DE LOS APARTADOS")
    cols_ejemplo = [c for c in ["object_id", "sku_id", "id", "display_name", "name", "motivo"] if c in apartados.columns]
    print(apartados[cols_ejemplo].head().to_string(index=False))

    print("\nProcedencias conservadas:", len(procedencias))
    print("Registro de origen: posición desde cero dentro de cada archivo,")
    print("recorriendo los productos en el orden del JSON.")
    print("Los RAW siguen intactos. Las tablas quedan en preparados y apartados.")

    # 6. GUARDADO -----------------------------------------------------
    carpeta_salida.mkdir(parents=True, exist_ok=True)

    preparados.to_parquet(carpeta_salida / "productos.parquet", index=False)
    apartados.to_parquet(carpeta_salida / "apartados.parquet", index=False)
    procedencias.to_parquet(carpeta_salida / "procedencias.parquet", index=False)

    # 6.1. LECTURA Y COMPROBACIÓN DE LOS DATOS GUARDADOS -----------------------------------------------------
    productos_recuperados = pd.read_parquet(carpeta_salida / "productos.parquet")
    apartados_recuperados = pd.read_parquet(carpeta_salida / "apartados.parquet")
    procedencias_recuperadas = pd.read_parquet(carpeta_salida / "procedencias.parquet")

    productos_recuperados["categorias"] = productos_recuperados["categorias"].map(list)
    for col in apartados.columns:
        if apartados[col].map(lambda x: isinstance(x, list)).any():
            apartados_recuperados[col] = apartados_recuperados[col].map(
                lambda x: list(x) if x is not None and not isinstance(x, list) else x
            )

    pd.testing.assert_frame_equal(
        preparados,
        productos_recuperados,
        check_dtype=True,
        check_exact=True,
    )
    pd.testing.assert_frame_equal(
        apartados.reset_index(drop=True),
        apartados_recuperados,
        check_dtype=True,
        check_exact=True,
    )
    pd.testing.assert_frame_equal(
        procedencias,
        procedencias_recuperadas,
        check_dtype=True,
        check_exact=True,
    )

    print("Los archivos conservan correctamente el contenido y los tipos")