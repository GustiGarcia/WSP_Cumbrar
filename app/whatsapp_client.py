"""
Envío de mensajes por la WhatsApp Cloud API (Graph API de Meta).

Documentación: POST https://graph.facebook.com/{version}/{phone_number_id}/messages
"""
import logging

import httpx

from app.config import Configuracion
from app.logs import resumir
from app.telefonos import variantes_para_envio

log = logging.getLogger(__name__)

TIMEOUT_SEGUNDOS = 15

# Códigos de error de Meta que tratamos de forma especial.
ERROR_NUMERO_NO_PERMITIDO = 131030  # el destinatario no está en la lista permitida
ERROR_TOKEN_INVALIDO = 190          # token vencido o inválido


def _leer_error(respuesta: httpx.Response) -> dict:
    """Saca el bloque "error" de la respuesta de Meta (si no es JSON, devuelve {})."""
    try:
        return respuesta.json().get("error", {})
    except ValueError:
        return {}


async def enviar_texto(config: Configuracion, numero: str, texto: str) -> bool:
    """
    Envía un mensaje de texto. Devuelve True si Meta lo aceptó.

    Si Meta responde 131030 (número no permitido), reintenta con la otra
    variante del número argentino (con o sin 9). Ver app/telefonos.py.
    """
    url = (
        f"https://graph.facebook.com/{config.graph_api_version}"
        f"/{config.whatsapp_phone_number_id}/messages"
    )
    # El token va en la cabecera, nunca en la URL ni en los logs.
    cabeceras = {"Authorization": f"Bearer {config.whatsapp_token}"}
    variantes = variantes_para_envio(numero)

    async with httpx.AsyncClient(timeout=TIMEOUT_SEGUNDOS) as cliente:
        for intento, destino in enumerate(variantes, start=1):
            cuerpo = {
                "messaging_product": "whatsapp",
                "recipient_type": "individual",
                "to": destino,
                "type": "text",
                "text": {"preview_url": False, "body": texto},
            }

            try:
                respuesta = await cliente.post(url, json=cuerpo, headers=cabeceras)
            except httpx.HTTPError as error:
                log.error("No se pudo conectar con la Graph API: %s", error)
                return False

            if respuesta.is_success:
                log.info("ENVIADO  -> %s | %s", destino, resumir(texto))
                return True

            error = _leer_error(respuesta)
            codigo = error.get("code")

            hay_otra_variante = intento < len(variantes)
            if codigo == ERROR_NUMERO_NO_PERMITIDO and hay_otra_variante:
                log.warning(
                    "Meta rechazó %s (131030: no está en la lista permitida). "
                    "Reintento con %s",
                    destino, variantes[intento],
                )
                continue

            if codigo == ERROR_TOKEN_INVALIDO:
                log.error("Token de WhatsApp vencido o inválido: renovar WHATSAPP_TOKEN en el .env")

            log.error(
                "ERROR al enviar a %s: HTTP %s, código %s: %s",
                destino, respuesta.status_code, codigo, error.get("message"),
            )
            return False

    return False
