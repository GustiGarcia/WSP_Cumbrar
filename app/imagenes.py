"""
Imágenes: de una foto mandada por WhatsApp a una respuesta.

Sirve para lo que aparece todo el tiempo en una consultora: la foto de un
pizarrón después de una reunión, una factura, la captura de un error, la
tapa de un informe en papel.

Flujo:
    1. Aviso inmediato: "Recibí la imagen, la estoy mirando...".
    2. Descargar la foto de Meta.
    3. Mandársela al modelo junto con el pedido de la leyenda ("pasame esto a
       texto", "¿cuánto es el total?"). Sin leyenda, la describe y transcribe
       lo que se lea.

La foto no se guarda: se procesa en memoria y se descarta.

Hace falta un modelo **con visión**. Los que usamos (gpt-6-luna, Gemini) la
tienen, pero si el modelo configurado no la soporta, la API devuelve un error
400 y el bot lo explica en vez de dejar a la persona sin respuesta.
"""
import logging
import time
from typing import Awaitable, Callable

from app.config import Configuracion
from app.ia.base import Imagen, ProveedorIA, con_fecha_de_hoy, formatear_para_whatsapp
from app.meta_parser import MIMES_IMAGEN, MensajeEntrante
from app.respuestas import Consumo, Respuesta
from app.skills import cargar_skills
from app.whatsapp_client import ErrorDescarga, descargar_media

log = logging.getLogger(__name__)

# WhatsApp ya limita las imágenes a 5 MB; el tope evita bajar algo inesperado.
TAMANIO_MAXIMO = 5 * 1024 * 1024

MENSAJE_RECIBIDO = "🖼️ Recibí la imagen. La estoy mirando."
MENSAJE_SIN_MODO_IA = "Recibí una imagen. Para mirarla, el bot tiene que estar en modo IA (MODO_RESPUESTA=ia)."
MENSAJE_MUY_GRANDE = "La imagen es muy grande (máximo 5 MB). Probá mandarla con menos calidad."
MENSAJE_DESCARGA = "No pude descargar la imagen de WhatsApp. Probá mandarla de nuevo."
MENSAJE_SIN_VISION = (
    "El modelo configurado no puede mirar imágenes. "
    "Avisale al administrador del bot: hay que usar un modelo con visión (OPENAI_MODELO en el .env)."
)
CONSULTA_POR_DEFECTO = "Describí la imagen y transcribí todo el texto que se lea."


def mime_aceptado(mime: str) -> str:
    """
    Devuelve el tipo de imagen, o "image/jpeg" si viene raro.
    WhatsApp manda las fotos como image/jpeg, pero a veces agrega cosas al tipo
    ("image/jpeg; charset=..."), y los modelos quieren el tipo limpio.
    """
    limpio = (mime or "").lower().split(";")[0].strip()
    return limpio if limpio in MIMES_IMAGEN else "image/jpeg"


# Frases, no palabras sueltas: un error de otra cosa puede nombrar "image" de paso
# (pasó de verdad: un error de formato listaba "image_generation_call" entre los
# valores válidos, y se reportó como "el modelo no ve imágenes", tapando el bug).
PISTAS_SIN_VISION = (
    "does not support image", "no support for image", "image input", "image inputs",
    "unsupported image", "not a multimodal", "no admite imágenes", "sin visión",
    "does not support vision", "vision is not supported",
)


def es_error_de_vision(error: Exception) -> bool:
    """True si la API rechazó la consulta porque el modelo no acepta imágenes."""
    texto = str(error).lower()
    return any(pista in texto for pista in PISTAS_SIN_VISION)


async def responder_imagen(
    mensaje: MensajeEntrante,
    config: Configuracion,
    proveedor_ia: Callable[[], ProveedorIA],
    avisar: Callable[[str], Awaitable[object]],
    recordar: Callable[[str, str, str], None] | None = None,
) -> Respuesta:
    """
    Devuelve el mensaje a enviar. Los errores esperables se responden con un
    mensaje claro.
    recordar(skill, pregunta, respuesta): deja la imagen en la memoria de la
    conversación (el texto, no la foto), para poder seguir preguntando.
    """
    if config.modo_respuesta != "ia":
        return Respuesta(MENSAJE_SIN_MODO_IA)

    await avisar(MENSAJE_RECIBIDO)

    # 1) Descargar
    try:
        contenido, mime_descargado = await descargar_media(config, mensaje.media_id, TAMANIO_MAXIMO)
    except ErrorDescarga as error:
        log.error("Descarga de la imagen: %s", error)
        return Respuesta(MENSAJE_MUY_GRANDE if error.muy_grande else MENSAJE_DESCARGA)

    mime = mime_aceptado(mensaje.mime or mime_descargado)
    imagen = Imagen(contenido=contenido, mime=mime)
    log.info("Imagen recibida: %s | %s | %d KB",
             mensaje.nombre_archivo or "sin nombre", mime, len(contenido) // 1024)

    # 2) Preguntarle al modelo, con la leyenda de la foto como pedido
    skills = cargar_skills(config.carpeta_skills, config.archivo_ficha)
    skill = skills.get(config.skill_imagen) or skills.get(config.skill_por_defecto) or next(iter(skills.values()))
    pedido = mensaje.texto.strip() or CONSULTA_POR_DEFECTO

    inicio = time.perf_counter()
    proveedor = proveedor_ia()
    try:
        respuesta = await proveedor.responder(pedido, con_fecha_de_hoy(skill.instrucciones),
                                              busqueda_web=skill.busqueda_web, imagenes=[imagen])
    except Exception as error:
        if not es_error_de_vision(error):
            raise
        log.error("El modelo no aceptó la imagen: %s", error)
        return Respuesta(MENSAJE_SIN_VISION)
    finally:
        del contenido, imagen  # la foto no se guarda

    log.info("SKILL: %s (imagen) | IA (%s) respondió en %.1f s | tokens entrada=%d salida=%d",
             skill.nombre, proveedor.nombre, time.perf_counter() - inicio,
             respuesta.tokens_entrada, respuesta.tokens_salida)

    if recordar:
        # Se guarda el pedido, no la foto: la memoria es de texto.
        recordar(skill.nombre, f"[imagen] {pedido}", respuesta.texto)

    return Respuesta(f"🖼️ {formatear_para_whatsapp(respuesta)}",
                     consumo=Consumo("imagen", skill.nombre))
