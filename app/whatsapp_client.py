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

# WhatsApp acepta hasta 4096 caracteres por mensaje. Dejamos margen.
LARGO_MAXIMO = 4000

# Códigos de error de Meta que tratamos de forma especial.
ERROR_NUMERO_NO_PERMITIDO = 131030  # el destinatario no está en la lista permitida
ERROR_TOKEN_INVALIDO = 190          # token vencido o inválido

# Número como llega de Meta -> formato que Meta aceptó para enviarle.
# Así, después del primer mensaje, no se repiten los intentos fallidos.
# Está en memoria: si se reinicia el servidor, se vuelve a averiguar.
formatos_que_funcionaron: dict[str, str] = {}


def dividir_texto(texto: str, largo_maximo: int = LARGO_MAXIMO) -> list[str]:
    """
    Corta un texto largo en partes de hasta largo_maximo caracteres.
    Intenta cortar en un salto de línea (o en un espacio) para no partir frases.
    """
    partes = []
    resto = texto.strip()
    while len(resto) > largo_maximo:
        corte = resto.rfind("\n", 0, largo_maximo)
        if corte <= 0:
            corte = resto.rfind(" ", 0, largo_maximo)
        if corte <= 0:
            corte = largo_maximo  # una "palabra" larguísima: se corta donde sea
        partes.append(resto[:corte].strip())
        resto = resto[corte:].strip()
    if resto:
        partes.append(resto)
    return partes


def _leer_error(respuesta: httpx.Response) -> dict:
    """Saca el bloque "error" de la respuesta de Meta (si no es JSON, devuelve {})."""
    try:
        return respuesta.json().get("error", {})
    except ValueError:
        return {}


async def _enviar_parte(
    cliente: httpx.AsyncClient, url: str, cabeceras: dict, variantes: list[str], texto: str
) -> str | None:
    """
    Envía UN mensaje. Prueba las variantes del número en orden si Meta
    responde 131030. Devuelve el número que funcionó, o None si falló.
    """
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
            return None

        if respuesta.is_success:
            log.info("ENVIADO  -> %s | %s", destino, resumir(texto))
            return destino

        error = _leer_error(respuesta)
        codigo = error.get("code")

        hay_otra_variante = intento < len(variantes)
        if codigo == ERROR_NUMERO_NO_PERMITIDO and hay_otra_variante:
            log.warning(
                "Meta rechazó %s (131030: no está en la lista permitida). Reintento con %s",
                destino, variantes[intento],
            )
            continue

        if codigo == ERROR_TOKEN_INVALIDO:
            log.error("Token de WhatsApp vencido o inválido: renovar WHATSAPP_TOKEN en el .env")

        log.error(
            "ERROR al enviar a %s: HTTP %s, código %s: %s",
            destino, respuesta.status_code, codigo, error.get("message"),
        )
        return None

    return None


async def enviar_texto(
    config: Configuracion, numero: str, texto: str, formato_preferido: str | None = None
) -> bool:
    """
    Envía un texto (dividido en varios mensajes si es muy largo).
    Devuelve True si Meta aceptó todas las partes.

    formato_preferido: cómo está escrito el número en la lista de autorizados
    (por ejemplo 54261153469521). Si viene, se prueba primero.

    Si Meta responde 131030 (número no permitido), reintenta con las otras
    variantes del número argentino (con o sin 9, con 15). Ver app/telefonos.py.
    """
    url = (
        f"https://graph.facebook.com/{config.graph_api_version}"
        f"/{config.whatsapp_phone_number_id}/messages"
    )
    # El token va en la cabecera, nunca en la URL ni en los logs.
    cabeceras = {"Authorization": f"Bearer {config.whatsapp_token}"}

    variantes = variantes_para_envio(numero)
    # Primero el formato que ya funcionó; si no hay, el escrito en la lista de autorizados.
    conocido = formatos_que_funcionaron.get(numero) or formato_preferido
    if conocido:
        variantes = [conocido] + [v for v in variantes if v != conocido]

    async with httpx.AsyncClient(timeout=TIMEOUT_SEGUNDOS) as cliente:
        for parte in dividir_texto(texto, LARGO_MAXIMO):
            destino_ok = await _enviar_parte(cliente, url, cabeceras, variantes, parte)
            if destino_ok is None:
                return False
            # Ya sabemos qué formato del número acepta Meta: lo usamos para el resto
            # de las partes y lo recordamos para los próximos mensajes.
            variantes = [destino_ok]
            formatos_que_funcionaron[numero] = destino_ok

    return True


# ---------- Descarga de archivos (audios) ----------

TIMEOUT_DESCARGA = 120  # segundos: un audio largo puede tardar en bajar


class ErrorDescarga(Exception):
    """No se pudo descargar un archivo de Meta (o es más grande de lo permitido)."""

    def __init__(self, mensaje: str, muy_grande: bool = False):
        super().__init__(mensaje)
        self.muy_grande = muy_grande


async def descargar_media(config: Configuracion, media_id: str, tamanio_maximo: int) -> tuple[bytes, str]:
    """
    Descarga un archivo que mandó un usuario (por ejemplo una nota de voz).

    Son dos pasos (así funciona la API de Meta):
      1. GET /{media_id}  -> devuelve la URL temporal del archivo, su tipo y su tamaño
      2. GET <url>        -> devuelve el archivo (también con el token en la cabecera)

    Devuelve (contenido, tipo_mime).
    """
    cabeceras = {"Authorization": f"Bearer {config.whatsapp_token}"}
    url_info = f"https://graph.facebook.com/{config.graph_api_version}/{media_id}"

    async with httpx.AsyncClient(timeout=TIMEOUT_DESCARGA, follow_redirects=True) as cliente:
        respuesta = await cliente.get(url_info, headers=cabeceras)
        if not respuesta.is_success:
            error = _leer_error(respuesta)
            raise ErrorDescarga(f"Meta no dio la URL del archivo: HTTP {respuesta.status_code} {error.get('message')}")

        info = respuesta.json()
        tamanio = int(info.get("file_size") or 0)
        if tamanio > tamanio_maximo:
            raise ErrorDescarga(f"Archivo de {tamanio} bytes (máximo {tamanio_maximo})", muy_grande=True)

        archivo = await cliente.get(info["url"], headers=cabeceras)
        if not archivo.is_success:
            raise ErrorDescarga(f"No se pudo bajar el archivo: HTTP {archivo.status_code}")
        if len(archivo.content) > tamanio_maximo:
            raise ErrorDescarga(f"Archivo de {len(archivo.content)} bytes (máximo {tamanio_maximo})", muy_grande=True)

    log.info("Audio descargado: %.1f MB (%s)", len(archivo.content) / 1_000_000, info.get("mime_type", "?"))
    return archivo.content, info.get("mime_type", "")
