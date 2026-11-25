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


# Archivos que se tratan como audio aunque lleguen como "documento" (por ejemplo una grabación .m4a).
EXTENSIONES_AUDIO = (".mp3", ".m4a", ".mp4", ".ogg", ".opus", ".wav", ".webm", ".flac", ".mpga", ".mpeg")


@dataclass
class MensajeEntrante:
    """Un mensaje recibido (texto, audio o documento), solo con los datos que necesitamos."""

    id: str      # identificador único de Meta (wamid...). Sirve para detectar duplicados
    numero: str  # número del remitente tal como lo manda Meta (ej: 5491112345678)
    nombre: str  # nombre de perfil de WhatsApp (puede venir vacío)
    texto: str   # el mensaje; en los audios "" y en documentos e imágenes la leyenda del archivo
    tipo: str = "texto"          # "texto", "audio", "documento" o "imagen"
    media_id: str = ""           # id del archivo, para descargarlo de Meta
    mime: str = ""               # tipo de archivo (ej: "audio/ogg; codecs=opus", "application/pdf")
    nombre_archivo: str = ""     # nombre del archivo, cuando llega como documento


# Imágenes que el modelo puede mirar. GIF y otros formatos no los acepta.
MIMES_IMAGEN = ("image/jpeg", "image/png", "image/webp")
EXTENSIONES_IMAGEN = (".jpg", ".jpeg", ".png", ".webp")


def es_imagen(datos: dict) -> bool:
    """Una imagen en un formato que los modelos con visión aceptan."""
    mime = datos.get("mime_type", "").lower().split(";")[0].strip()
    nombre = datos.get("filename", "").lower()
    return mime in MIMES_IMAGEN or nombre.endswith(EXTENSIONES_IMAGEN)


def es_pdf(documento: dict) -> bool:
    """Un documento cuenta como PDF por su tipo o por la extensión del nombre."""
    return (documento.get("mime_type", "").lower().startswith("application/pdf")
            or documento.get("filename", "").lower().endswith(".pdf"))


def es_documento_de_audio(documento: dict) -> bool:
    """Un documento cuenta como audio si su tipo es audio/... o su extensión es de audio."""
    mime = documento.get("mime_type", "").lower()
    nombre = documento.get("filename", "").lower()
    return mime.startswith("audio/") or nombre.endswith(EXTENSIONES_AUDIO)


def extraer_mensajes(payload: dict) -> list[MensajeEntrante]:
    """
    Recorre el JSON de Meta y devuelve los mensajes de texto y de audio.

    - Ignora las notificaciones de estado (statuses).
    - Audios: notas de voz y archivos de audio enviados como documento.
    - Documentos PDF e imágenes, con su leyenda (lo que la persona escribió al adjuntarlos).
    - Ignora el resto (imágenes, videos, otros documentos) y deja un log.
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

                if not msg.get("id") or not remitente:
                    log.warning("Mensaje incompleto, se ignora: %s", msg)
                    continue

                # Audio: nota de voz, o archivo de audio enviado como documento
                datos_audio = None
                if tipo == "audio":
                    datos_audio = msg.get("audio", {})
                elif tipo == "document" and es_documento_de_audio(msg.get("document", {})):
                    datos_audio = msg.get("document", {})

                if datos_audio is not None:
                    if not datos_audio.get("id"):
                        log.warning("Audio sin id de archivo, se ignora: %s", msg)
                        continue
                    mensajes.append(
                        MensajeEntrante(
                            id=msg["id"],
                            numero=remitente,
                            nombre=nombres.get(remitente, ""),
                            texto="",
                            tipo="audio",
                            media_id=datos_audio["id"],
                            mime=datos_audio.get("mime_type", ""),
                            nombre_archivo=datos_audio.get("filename", ""),
                        )
                    )
                    continue

                # Archivos: PDF o imagen. La leyenda es el pedido ("resumime esto").
                # Una foto puede llegar como "image" o adjunta como documento.
                archivo, clase = None, ""
                if tipo == "document" and es_pdf(msg.get("document", {})):
                    archivo, clase = msg["document"], "documento"
                elif tipo == "image" and es_imagen(msg.get("image", {})):
                    archivo, clase = msg["image"], "imagen"
                elif tipo == "document" and es_imagen(msg.get("document", {})):
                    archivo, clase = msg["document"], "imagen"

                if archivo is not None:
                    if not archivo.get("id"):
                        log.warning("Archivo sin id, se ignora: %s", msg)
                        continue
                    mensajes.append(
                        MensajeEntrante(
                            id=msg["id"],
                            numero=remitente,
                            nombre=nombres.get(remitente, ""),
                            texto=archivo.get("caption", "").strip(),
                            tipo=clase,
                            media_id=archivo["id"],
                            mime=archivo.get("mime_type", ""),
                            nombre_archivo=archivo.get("filename", ""),
                        )
                    )
                    continue

                if tipo != "text":
                    log.info(
                        "Mensaje de tipo '%s' de %s ignorado (por ahora solo texto y audio)",
                        tipo, remitente,
                    )
                    continue

                texto = msg.get("text", {}).get("body", "").strip()
                if not texto:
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
