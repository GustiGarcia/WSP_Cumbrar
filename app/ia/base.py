"""
Interfaz común para los proveedores de IA y formato de la respuesta.

Todos los proveedores (Gemini, OpenAI, etc.) devuelven lo mismo: un objeto
RespuestaIA. Así el procesador no necesita saber cuál se está usando.
"""
import re
from dataclasses import dataclass, field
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


class ErrorCuotaIA(Exception):
    """El proveedor de IA rechazó la consulta por cuota agotada (error 429)."""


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
    busco_en_web: bool = True  # False = respondió de memoria (datos sin verificar)


class ProveedorIA(Protocol):
    """Lo que tiene que saber hacer cualquier proveedor de IA."""

    nombre: str

    async def responder(self, pregunta: str, instrucciones: str) -> RespuestaIA:
        """
        pregunta:     el mensaje del usuario.
        instrucciones: la "skill" (archivo Markdown) que define cómo responder.
        """
        ...


def markdown_a_whatsapp(texto: str) -> str:
    """
    Los modelos suelen responder en Markdown, pero WhatsApp usa otro formato:
        **negrita**  ->  *negrita*
        ## Título    ->  *Título*
        [sitio](https://...)  ->  sitio   (los links completos van en la lista de fuentes)
    """
    texto = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r"\1", texto)
    texto = re.sub(r"\*\*(.+?)\*\*", r"*\1*", texto)
    texto = re.sub(r"^#{1,6}\s*(.+?)\s*$", r"*\1*", texto, flags=re.MULTILINE)
    return texto.strip()


def formatear_para_whatsapp(respuesta: RespuestaIA) -> str:
    """
    Arma el texto final: la respuesta y, según el caso,
    la lista de fuentes web o el aviso de que no se verificó en la web.
    """
    lineas = [markdown_a_whatsapp(respuesta.texto)]

    if respuesta.fuentes:
        lineas += ["", "*Fuentes web consultadas:*"]
        for numero, fuente in enumerate(respuesta.fuentes[:MAXIMO_FUENTES], start=1):
            lineas.append(f"[{numero}] {fuente.titulo}: {fuente.url}")

    if not respuesta.busco_en_web:
        lineas += ["", NOTA_SIN_VERIFICAR]

    return "\n".join(lineas)
