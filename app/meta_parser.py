"""
Lectura (parseo) del JSON que Meta envía al webhook.

Forma simplificada de lo que manda Meta:

{
  "object": "whatsapp_business_account",
  "entry": [{
    "changes": [{
      "field": "messages",
      "value": {
        "contacts": [{"wa_id": "549...", "profile": {"name": "Ana"}}],
        "messages": [{"id": "wamid...", "from": "549...", "type": "text",
                      "text": {"body": "hola"}}],
        "statuses": [...]   # avisos de enviado/entregado/leído -> se ignoran
      }
    }]
  }]
}
"""
import logging
from dataclasses import dataclass

log = logging.getLogger(__name__)


@dataclass
class MensajeEntrante:
    """Un mensaje de texto recibido, solo con los datos que necesitamos."""

    id: str      # identificador único de Meta (wamid...). Sirve para detectar duplicados
    numero: str  # número del remitente tal como lo manda Meta (ej: 5491112345678)
    nombre: str  # nombre de perfil de WhatsApp (puede venir vacío)
    texto: str   # contenido del mensaje


def extraer_mensajes(payload: dict) -> list[MensajeEntrante]:
    """
    Recorre el JSON de Meta y devuelve solo los mensajes de texto.

    - Ignora las notificaciones de estado (statuses).
    - Ignora mensajes que no son texto (audio, imagen, etc.) y deja un log.
    - Si el JSON no tiene la forma esperada, devuelve una lista vacía (no explota).
    """
    mensajes: list[MensajeEntrante] = []

    if not isinstance(payload, dict):
        log.warning("El webhook no trajo un objeto JSON")
        return mensajes

    if payload.get("object") != "whatsapp_business_account":
        log.warning("Webhook con 'object' inesperado: %s", payload.get("object"))
        return mensajes

    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            if change.get("field") != "messages":
                continue
            value = change.get("value", {})

            # Avisos de "enviado / entregado / leído" de NUESTROS mensajes.
            # No son mensajes de usuarios, así que no se responden.
            for estado in value.get("statuses", []):
                log.debug(
                    "Estado ignorado: %s -> %s", estado.get("recipient_id"), estado.get("status")
                )

            # Diccionario wa_id -> nombre, para saber quién escribe.
            nombres = {
                contacto.get("wa_id"): contacto.get("profile", {}).get("name", "")
                for contacto in value.get("contacts", [])
            }

            for msg in value.get("messages", []):
                tipo = msg.get("type")
                remitente = msg.get("from", "")

                if tipo != "text":
                    log.info(
                        "Mensaje de tipo '%s' de %s ignorado (por ahora solo texto)",
                        tipo, remitente,
                    )
                    continue

                texto = msg.get("text", {}).get("body", "").strip()
                if not msg.get("id") or not remitente or not texto:
                    log.warning("Mensaje de texto incompleto, se ignora: %s", msg)
                    continue

                mensajes.append(
                    MensajeEntrante(
                        id=msg["id"],
                        numero=remitente,
                        nombre=nombres.get(remitente, ""),
                        texto=texto,
                    )
                )

    return mensajes
