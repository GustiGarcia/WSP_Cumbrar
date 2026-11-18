"""
Procesamiento de cada mensaje (se ejecuta en segundo plano).

Acá se decide QUÉ responder. El webhook (main.py) ya le contestó 200 a
Meta antes de llegar acá, así que esto puede tardar sin problema.

Flujo (se completa por etapas):
    1. [Etapa 2] ¿El número está autorizado?  -> si no, no se responde.
    2. [Etapa 3] Generar la respuesta: eco o IA según el .env.
    3. Enviar la respuesta por WhatsApp.
"""
import logging

from app.config import Configuracion
from app.meta_parser import MensajeEntrante
from app.whatsapp_client import enviar_texto

log = logging.getLogger(__name__)


def generar_respuesta_eco(texto: str) -> str:
    """Primera versión: devuelve el mismo texto que llegó."""
    return texto


async def procesar_mensaje(mensaje: MensajeEntrante, config: Configuracion) -> None:
    # try/except: un error en un mensaje no debe tirar abajo el servidor.
    try:
        respuesta = generar_respuesta_eco(mensaje.texto)
        await enviar_texto(config, mensaje.numero, respuesta)
    except Exception:
        log.exception("Error inesperado procesando el mensaje %s", mensaje.id)
