"""
Glosario: las palabras propias de la consultora, para que la transcripción las acierte.

Lo que peor transcribe cualquier modelo son los nombres propios y la jerga: en una
prueba real "ClickUp" salió como "clip-up" y "Acomat" como "Akomat".

El glosario se usa de dos formas: se manda en el pedido de transcripción (si el modelo
lo acepta) y, sobre todo, se corrigen los términos después (ver más abajo).

El glosario es un archivo de texto (uno por línea, con comentarios después de "#"),
igual que la lista de autorizados: se edita sin tocar código y se relee cuando cambia.
"""
import json
import logging
import os
import re

log = logging.getLogger(__name__)

# La lista va en cada pedido de transcripción: con muchas palabras pierde efecto
# (y crece el pedido), así que se corta.
MAXIMO_TERMINOS = 100
LARGO_MAXIMO_TERMINO = 60
# Cuánta transcripción se le muestra a la IA para buscar errores de términos.
CARACTERES_PARA_CORREGIR = 12000


class Glosario:
    """Lee los términos del archivo y los relee solo cuando el archivo cambia."""

    def __init__(self, ruta: str):
        self.ruta = ruta
        self._terminos: list[str] = []
        self._fecha_leida: float | None = None

    def terminos(self) -> list[str]:
        if not self.ruta:
            return []
        try:
            fecha = os.path.getmtime(self.ruta)
        except OSError:
            # Sin glosario se transcribe igual: es una ayuda, no un requisito.
            if self._fecha_leida is not None or self._terminos:
                self._terminos, self._fecha_leida = [], None
            return []

        if fecha != self._fecha_leida:
            with open(self.ruta, encoding="utf-8") as archivo:
                self._terminos = leer_terminos(archivo.readlines())
            self._fecha_leida = fecha
            log.info("Glosario cargado: %d términos (%s)", len(self._terminos), self.ruta)
        return self._terminos


def leer_terminos(lineas: list[str]) -> list[str]:
    """Una línea por término; se ignoran las vacías y lo que esté después de '#'."""
    terminos: list[str] = []
    vistos = set()
    for linea in lineas:
        termino = linea.split("#", 1)[0].strip()
        if not termino or len(termino) > LARGO_MAXIMO_TERMINO:
            continue
        if termino.lower() in vistos:
            continue
        vistos.add(termino.lower())
        terminos.append(termino)
        if len(terminos) >= MAXIMO_TERMINOS:
            log.warning("El glosario tiene más de %d términos: se usan los primeros", MAXIMO_TERMINOS)
            break
    return terminos


# --- Corregir los términos después de transcribir ---
#
# El modelo que separa voces (gpt-4o-transcribe-diarize) NO acepta el glosario en el
# pedido: probado el 03/12/2026, responde 400 y hay que transcribir sin él. Así que la
# corrección se hace después: se le pide a la IA el MAPA de palabras mal escritas
# ({"clip-up": "ClickUp"}) y los reemplazos se hacen acá. Pedir el mapa en vez del texto
# corregido es más barato y, sobre todo, evita que la IA reescriba la reunión.

INSTRUCCIONES_CORRECCION = """Vas a recibir la transcripción automática de una reunión y una lista de
términos correctos (nombres de clientes, herramientas y jerga de la empresa).

Buscá en la transcripción lo que, por error de transcripción, debería ser alguno de
esos términos. Por ejemplo:
- mal escrito: "clip-up" por "ClickUp", "a Comat" por "Acomat"
- mal separado o pegado: "deseo" por "de SEO", "el click up" por "el ClickUp"
- bien escrito pero con otras mayúsculas: "acomat" por "Acomat", "clickup" por "ClickUp"

Respondé únicamente con un objeto JSON {"como aparece": "como debería decir"}.
- Solo texto que realmente esté en la transcripción, copiado tal cual aparece.
- Solo si estás razonablemente seguro de que es ese término.
- Ojo con las palabras comunes: si "deseo" se usa de verdad como deseo, no la incluyas.
- Si no hay nada para corregir, respondé {}.
No agregues explicaciones ni ningún otro texto."""


def aplicar_correcciones(texto: str, correcciones: dict[str, str]) -> tuple[str, int]:
    """Reemplaza las palabras mal transcriptas. Devuelve (texto, cuántas se cambiaron)."""
    cambiadas = 0
    for mal, bien in correcciones.items():
        if not mal or mal == bien:
            continue
        # \b...\b para no romper palabras más largas; sin distinguir mayúsculas
        patron = re.compile(rf"(?<!\w){re.escape(mal)}(?!\w)", re.IGNORECASE)
        texto, cuantas = patron.subn(bien, texto)
        cambiadas += cuantas
    return texto, cambiadas


async def correcciones_de(proveedor, texto: str, terminos: list[str]) -> dict[str, str]:
    """Le pide a la IA el mapa de palabras a corregir. Si algo falla, devuelve {}."""
    if not terminos or not texto.strip():
        return {}
    consulta = (f"Términos correctos: {', '.join(terminos)}\n\n"
                f"Transcripción:\n{texto[:CARACTERES_PARA_CORREGIR]}")
    respuesta = await proveedor.responder(consulta, INSTRUCCIONES_CORRECCION, busqueda_web=False)
    return leer_correcciones(respuesta.texto)


def leer_correcciones(respuesta: str) -> dict[str, str]:
    """Saca el {mal: bien} de la respuesta de la IA, tolerando ```json y texto alrededor."""
    bloque = re.search(r"\{.*\}", respuesta or "", re.S)
    if not bloque:
        return {}
    try:
        datos = json.loads(bloque.group(0))
    except ValueError:
        return {}
    if not isinstance(datos, dict):
        return {}

    correcciones = {}
    for mal, bien in datos.items():
        mal, bien = str(mal).strip(), str(bien).strip()
        # Nada vacío ni larguísimo. Sí se aceptan las que solo cambian mayúsculas
        # ("acomat" -> "Acomat"), que son la mitad de los errores con nombres propios.
        if not mal or not bien or mal == bien:
            continue
        if len(mal) > LARGO_MAXIMO_TERMINO or len(bien) > LARGO_MAXIMO_TERMINO:
            continue
        correcciones[mal] = bien
    return correcciones
