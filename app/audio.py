"""
Audios de reuniones: de una nota de voz de WhatsApp a un resumen.

Flujo:
    1. Aviso inmediato: "Recibí el audio, lo estoy procesando..."
    2. Descargar el audio de Meta.
    3. Transcribirlo con OpenAI (con "quién habló" si el modelo lo soporta).
    4. Pasarle la transcripción a la skill de reuniones (SKILL_AUDIO, por defecto "reunion").
    5. Devolver el resumen (y la transcripción, si AUDIO_ENVIAR_TRANSCRIPCION=true).

El audio no se guarda: se procesa en memoria y se descarta.
"""
import logging
import time
from typing import Awaitable, Callable

import openai

from app.config import Configuracion
from app.ia.base import ProveedorIA, formatear_para_whatsapp
from app.ia.transcripcion import FormatoNoSoportado, Transcripcion, extension_del_audio, transcribir
from app.meta_parser import MensajeEntrante
from app.skills import cargar_skills
from app.whatsapp_client import ErrorDescarga, descargar_media

log = logging.getLogger(__name__)

TAMANIO_MAXIMO = 25 * 1024 * 1024  # límite de la API de transcripción de OpenAI

MENSAJE_RECIBIDO = "🎙️ Recibí el audio. Lo estoy transcribiendo y resumiendo; puede tardar unos minutos."
MENSAJE_SIN_MODO_IA = "Recibí un audio. Para transcribirlo, el bot tiene que estar en modo IA (MODO_RESPUESTA=ia)."
MENSAJE_SIN_OPENAI = "Recibí un audio, pero la transcripción no está configurada (falta OPENAI_API_KEY)."
MENSAJE_MUY_GRANDE = "El audio es demasiado largo (máximo 25 MB). Mandalo en partes más cortas."
MENSAJE_FORMATO = "No puedo leer ese formato de audio. Mandalo como nota de voz o como archivo MP3, M4A u OGG."
MENSAJE_DESCARGA = "No pude descargar el audio de WhatsApp. Probá mandarlo de nuevo."
MENSAJE_VACIO = "No pude entender nada en el audio. ¿Se grabó bien?"


def duracion_legible(segundos: float) -> str:
    """45 -> '45 s' ; 125 -> '2 min' ; 3720 -> '1 h 2 min'."""
    if segundos < 60:
        return f"{round(segundos)} s"
    minutos = round(segundos / 60)
    if minutos < 60:
        return f"{minutos} min"
    return f"{minutos // 60} h {minutos % 60} min"


async def transcribir_con_respaldo(config: Configuracion, audio: bytes, extension: str) -> Transcripcion:
    """Usa TRANSCRIPCION_MODELO; si ese modelo ya no existe o no anda, prueba con el de respaldo."""
    try:
        return await transcribir(config.openai_api_key, config.transcripcion_modelo, audio, extension)
    except (openai.NotFoundError, openai.BadRequestError) as error:
        respaldo = config.transcripcion_modelo_respaldo
        if not respaldo or respaldo == config.transcripcion_modelo:
            raise
        log.warning("Falló el modelo de transcripción %s (%s): uso %s",
                    config.transcripcion_modelo, getattr(error, "message", error), respaldo)
        return await transcribir(config.openai_api_key, respaldo, audio, extension)


async def responder_audio(
    mensaje: MensajeEntrante,
    config: Configuracion,
    proveedor_ia: Callable[[], ProveedorIA],
    avisar: Callable[[str], Awaitable[object]],
    recordar: Callable[[str, str, str], None] | None = None,
) -> str:
    """
    Devuelve el texto a enviar. Los errores esperables se responden con un mensaje claro.
    recordar(skill, pregunta, respuesta): guarda el resumen en la memoria de la conversación,
    así después se puede seguir preguntando sobre esa reunión.
    """
    if config.modo_respuesta != "ia":
        return MENSAJE_SIN_MODO_IA
    if not config.openai_api_key:
        return MENSAJE_SIN_OPENAI

    try:
        extension = extension_del_audio(mensaje.mime, mensaje.nombre_archivo)
    except FormatoNoSoportado as error:
        log.warning("%s", error)
        return MENSAJE_FORMATO

    await avisar(MENSAJE_RECIBIDO)  # el resumen tarda: avisamos que lo recibimos

    # 1) Descargar
    try:
        audio, _ = await descargar_media(config, mensaje.media_id, TAMANIO_MAXIMO)
    except ErrorDescarga as error:
        log.error("Descarga de audio: %s", error)
        return MENSAJE_MUY_GRANDE if error.muy_grande else MENSAJE_DESCARGA

    # 2) Transcribir
    inicio = time.perf_counter()
    transcripcion = await transcribir_con_respaldo(config, audio, extension)
    del audio  # no se guarda el audio
    log.info("Audio transcripto en %.1f s | %.0f s de audio | hablantes: %s | %d caracteres",
             time.perf_counter() - inicio, transcripcion.duracion_segundos,
             "sí" if transcripcion.con_hablantes else "no", len(transcripcion.texto))
    if not transcripcion.texto.strip():
        return MENSAJE_VACIO

    # 3) Resumir con la skill de reuniones
    skills = cargar_skills(config.carpeta_skills)
    skill = skills.get(config.skill_audio) or skills.get(config.skill_por_defecto) or next(iter(skills.values()))
    aclaracion = " (separada por hablante: A, B, C...)" if transcripcion.con_hablantes else ""
    consulta = f"Transcripción de una reunión grabada en audio{aclaracion}:\n\n{transcripcion.texto}"

    proveedor = proveedor_ia()
    inicio = time.perf_counter()
    respuesta = await proveedor.responder(consulta, skill.instrucciones, busqueda_web=skill.busqueda_web)
    log.info("SKILL: %s (audio) | IA (%s) respondió en %.1f s | tokens entrada=%d salida=%d",
             skill.nombre, proveedor.nombre, time.perf_counter() - inicio,
             respuesta.tokens_entrada, respuesta.tokens_salida)

    if recordar:
        recordar(skill.nombre, consulta, respuesta.texto)

    texto = formatear_para_whatsapp(respuesta)
    if transcripcion.duracion_segundos:
        texto = f"🎙️ _Audio de {duracion_legible(transcripcion.duracion_segundos)}_\n\n{texto}"
    if config.audio_enviar_transcripcion:
        texto += f"\n\n*Transcripción:*\n{transcripcion.texto}"
    return texto
