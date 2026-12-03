"""
Identificación de hablantes: de "Hablante A" al nombre real.

La transcripción llega con etiquetas genéricas (Hablante A, B, C...), porque el
modelo que transcribe distingue voces pero no sabe cómo se llaman. Acá se le
pide a la IA que deduzca los nombres de lo que se dice en la reunión
("hola, soy Laura", "perfecto, Martín"), con una consulta corta y sin búsqueda web.

Si un hablante no se puede identificar, se deja su etiqueta original.
"""
import json
import logging
import re

from app.ia.base import ProveedorIA

log = logging.getLogger(__name__)

# Los nombres suelen decirse al principio (saludos y presentaciones). Para no gastar
# de más, se manda solo el comienzo de la transcripción.
CARACTERES_PARA_IDENTIFICAR = 6000
LARGO_MAXIMO_NOMBRE = 40

INSTRUCCIONES = """Identificá los nombres de las personas en una transcripción de reunión.

La transcripción está etiquetada como "Hablante A", "Hablante B", etc.
Deducí el nombre de cada hablante SOLO a partir de lo que se dice: presentaciones
("hola, soy Laura") o cuando alguien nombra a otro ("perfecto, Martín").

Respondé únicamente con un objeto JSON {"A": "Laura", "B": "Martín"}.
- Usá solo nombres que aparezcan en el texto. No inventes ni completes apellidos.
- Si no podés estar razonablemente seguro de un hablante, no lo incluyas.
- Si no podés identificar a nadie, respondé {}.

Importante: cuando el audio es largo se transcribe por partes, y entonces aparecen
etiquetas con número ("Hablante A2", "Hablante B3"): son las de cada parte y NO
siguen a las anteriores. La misma persona puede figurar como "A" en una parte y
como "B2" en otra. Incluí una entrada por cada etiqueta que aparezca, aunque a
varias les corresponda el mismo nombre, por ejemplo {"A": "Laura", "B2": "Laura"}.
No agregues explicaciones ni ningún otro texto."""


def leer_nombres(respuesta: str) -> dict[str, str]:
    """
    Saca el diccionario {etiqueta: nombre} de la respuesta de la IA.
    Tolera que venga envuelto en ```json ... ``` o con texto alrededor.
    """
    bloque = re.search(r"\{.*\}", respuesta or "", re.S)
    if not bloque:
        return {}
    try:
        datos = json.loads(bloque.group(0))
    except ValueError:
        return {}
    if not isinstance(datos, dict):
        return {}

    nombres = {}
    for etiqueta, nombre in datos.items():
        etiqueta, nombre = str(etiqueta).strip(), str(nombre).strip()
        # Nombre vacío, demasiado largo o que no identifica a nadie: se descarta.
        if not etiqueta or not nombre or len(nombre) > LARGO_MAXIMO_NOMBRE:
            continue
        if nombre.lower() in ("", "?", "null", "none", "desconocido", "no mencionado"):
            continue
        nombres[etiqueta] = nombre
    return nombres


def aplicar_nombres(texto: str, nombres: dict[str, str]) -> str:
    """Reemplaza "Hablante A:" por "Laura:" en toda la transcripción."""
    if not nombres:
        return texto
    for etiqueta, nombre in nombres.items():
        texto = re.sub(rf"\bHablante {re.escape(etiqueta)}\b", nombre, texto)
    return texto


def muestra_para_identificar(texto: str, limite: int = CARACTERES_PARA_IDENTIFICAR,
                             partes: int = 4) -> str:
    """
    El trozo de transcripción que se le manda a la IA.

    Si la transcripción entra en el límite, va entera. Si no, se toman varios trozos
    repartidos a lo largo de la reunión, no solo el principio: en un audio largo las
    etiquetas con número (A2, B3...) aparecen recién en las partes de más adelante,
    y si no se las mostramos nadie las puede identificar.
    """
    if len(texto) <= limite:
        return texto

    lineas = texto.splitlines()
    por_parte = max(1, limite // partes)
    salto = max(1, len(lineas) // partes)

    trozos, usado = [], 0
    for comienzo in range(0, len(lineas), salto):
        trozo = ""
        for linea in lineas[comienzo:]:
            if len(trozo) + len(linea) > por_parte:
                break
            trozo += linea + "\n"
        if trozo:
            trozos.append(trozo.rstrip())
            usado += len(trozo)
        if usado >= limite:
            break
    return "\n[...]\n".join(trozos)


async def identificar_hablantes(proveedor: ProveedorIA, texto: str) -> dict[str, str]:
    """Devuelve {etiqueta: nombre}. Si algo falla, devuelve {} (se siguen usando las etiquetas)."""
    respuesta = await proveedor.responder(muestra_para_identificar(texto), INSTRUCCIONES, busqueda_web=False)
    return leer_nombres(respuesta.texto)
