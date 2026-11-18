"""
Procesamiento de cada mensaje (se ejecuta en segundo plano).

Acá se decide QUÉ responder. El webhook (main.py) ya le contestó 200 a
Meta antes de llegar acá, así que esto puede tardar sin problema.

Flujo:
    1. ¿El número está autorizado?  -> si no, no se responde nada.
    2. Generar la respuesta (hoy: eco. [Etapa 3]: IA según el .env).
    3. Enviar la respuesta por WhatsApp.
"""
import logging
from functools import lru_cache

from app.autorizados import FiltroAutorizados, FuenteArchivo
from app.config import Configuracion
from app.meta_parser import MensajeEntrante
from app.whatsapp_client import enviar_texto

log = logging.getLogger(__name__)


@lru_cache
def obtener_filtro(ruta_archivo: str) -> FiltroAutorizados:
    """
    Crea el filtro una sola vez por archivo (@lru_cache) y lo reutiliza.
    Cuando pasemos a Google Sheets, acá se elegiría la otra fuente.
    """
    return FiltroAutorizados(FuenteArchivo(ruta_archivo))


def generar_respuesta_eco(texto: str) -> str:
    """Primera versión: devuelve el mismo texto que llegó."""
    return texto


async def procesar_mensaje(mensaje: MensajeEntrante, config: Configuracion) -> None:
    # try/except: un error en un mensaje no debe tirar abajo el servidor.
    try:
        # 1) Filtro de autorizados
        filtro = obtener_filtro(config.archivo_autorizados)
        if not filtro.esta_autorizado(mensaje.numero):
            log.info("NO AUTORIZADO: %s (%s) -> no se responde",
                     mensaje.numero, mensaje.nombre or "sin nombre")
            return

        # 2) Generar la respuesta
        respuesta = generar_respuesta_eco(mensaje.texto)

        # 3) Enviarla
        await enviar_texto(config, mensaje.numero, respuesta)
    except Exception:
        log.exception("Error inesperado procesando el mensaje %s", mensaje.id)
