"""
Interfaz común para los proveedores de IA y formato de la respuesta.

Todos los proveedores (Gemini, OpenAI, etc.) devuelven lo mismo: un objeto
RespuestaIA. Así el procesador no necesita saber cuál se está usando.
"""
import re
from dataclasses import dataclass, field
from datetime import date
from typing import Protocol

MAXIMO_FUENTES = 5  # cuántos links se muestran al final del mensaje

# Se agrega a la skill cuando la IA responde SIN búsqueda web, para que no
# invente fuentes: sin búsqueda, el modelo solo tiene lo que "recuerda".
AVISO_SIN_BUSQUEDA = """

## IMPORTANTE para esta consulta
En esta consulta NO tenés acceso a búsqueda web.
- No cites sitios ni fuentes: en lugar de "(Fuente: ...)" escribí "(sin verificar)".
- Si no estás seguro de un dato, escribí "No encontrado".
"""

# Se agrega al final del mensaje cuando la respuesta no se verificó en la web.
NOTA_SIN_VERIFICAR = "⚠️ _Respuesta sin búsqueda web: los datos no están verificados._"

DIAS_SEMANA = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")

# Los modelos no saben qué día es hoy: se entrenaron hace meses. Sin esto, ante
# "mandalo el viernes" contestan "fecha exacta: No mencionado".
AVISO_FECHA = """

## Fecha

Hoy es {hoy}. Usala para resolver "el viernes", "mañana", "el lunes que viene"
o "el 21", y escribí siempre la fecha con día y mes (por ejemplo "vie 27/11")."""


class ErrorCuotaIA(Exception):
    """El proveedor de IA rechazó la consulta por cuota agotada (error 429)."""


@dataclass
class Turno:
    """Un mensaje anterior de la conversación, para que la IA tenga contexto."""
    rol: str    # "usuario" o "asistente"
    texto: str


@dataclass
class Imagen:
    """Una imagen para que el modelo la mire (una foto mandada por WhatsApp)."""
    contenido: bytes
    mime: str    # "image/jpeg", "image/png", "image/webp"


@dataclass
class Fuente:
    titulo: str  # nombre del sitio (ej: "afip.gob.ar")
    url: str


@dataclass
class RespuestaIA:
    texto: str
    fuentes: list[Fuente] = field(default_factory=list)
    tokens_entrada: int = 0  # para llevar control del costo
    tokens_salida: int = 0
    busco_en_web: bool = True     # si efectivamente buscó en la web
    pidio_busqueda: bool = True   # si la skill necesitaba buscar (False: por ejemplo, resumir una reunión)


class ProveedorIA(Protocol):
    """Lo que tiene que saber hacer cualquier proveedor de IA."""

    nombre: str

    async def responder(self, pregunta: str, instrucciones: str, busqueda_web: bool = True,
                        historial: list[Turno] | None = None,
                        imagenes: list[Imagen] | None = None) -> RespuestaIA:
        """
        pregunta:      el mensaje del usuario.
        instrucciones: la "skill" (archivo Markdown) que define cómo responder.
        busqueda_web:  False para skills que no necesitan buscar en la web.
        historial:     mensajes anteriores de la conversación (memoria), del más viejo al más nuevo.
        imagenes:      fotos que el modelo tiene que mirar (necesita un modelo con visión).
        """
        ...


def markdown_a_whatsapp(texto: str) -> str:
    """
    Los modelos suelen responder en Markdown, pero WhatsApp usa otro formato:
        **negrita**  ->  *negrita*
        ## Título    ->  *Título*
        ([sitio](https://...))  ->  se borra  (cita repetida: el modelo ya escribe "(Fuente: ...)")
        [sitio](https://...)    ->  sitio     (los links completos van en la lista de fuentes)
    """
    texto = re.sub(r"[ \t]?\(\[[^\]]+\]\(https?://[^)\s]+\)\)", "", texto)
    texto = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r"\1", texto)
    texto = re.sub(r"\*\*(.+?)\*\*", r"*\1*", texto)
    # Título = "#" + ESPACIO. Así no se confunde con una línea de hashtags (#Marketing #DuE).
    texto = re.sub(r"^#{1,6}[ \t]+(.+?)\s*$", r"*\1*", texto, flags=re.MULTILINE)
    return texto.strip()


def titulo_corto(titulo: str, largo: int = 70) -> str:
    """Una sola línea y no muy largo (algunos títulos de páginas traen saltos de línea)."""
    una_linea = " ".join(titulo.split())
    return una_linea if len(una_linea) <= largo else una_linea[:largo].rstrip() + "..."


def formatear_para_whatsapp(respuesta: RespuestaIA) -> str:
    """
    Arma el texto final: la respuesta y, según el caso,
    la lista de fuentes web o el aviso de que no se verificó en la web.
    """
    lineas = [markdown_a_whatsapp(respuesta.texto)]

    if respuesta.fuentes:
        lineas += ["", "*Fuentes web consultadas:*"]
        for numero, fuente in enumerate(respuesta.fuentes[:MAXIMO_FUENTES], start=1):
            lineas.append(f"[{numero}] {titulo_corto(fuente.titulo)}: {fuente.url}")

    # El aviso solo va si la skill necesitaba buscar y no se pudo.
    if respuesta.pidio_busqueda and not respuesta.busco_en_web:
        lineas += ["", NOTA_SIN_VERIFICAR]

    return "\n".join(lineas)


def hoy_legible(hoy: date | None = None) -> str:
    """2026-11-20 -> "viernes 20/11/2026"."""
    hoy = hoy or date.today()
    return f"{DIAS_SEMANA[hoy.weekday()]} {hoy.strftime('%d/%m/%Y')}"


def con_fecha_de_hoy(instrucciones: str, hoy: date | None = None) -> str:
    """Le agrega a las instrucciones de la skill qué día es hoy (ver AVISO_FECHA)."""
    return instrucciones + AVISO_FECHA.format(hoy=hoy_legible(hoy))
