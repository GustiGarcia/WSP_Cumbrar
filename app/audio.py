"""
Audios de reuniones: de una nota de voz de WhatsApp a un resumen (y la transcripción en .txt).

Flujo:
    1. Aviso inmediato: "Recibí el audio, lo estoy procesando..."
    2. Descargar el audio de Meta.
    3. Transcribirlo con OpenAI (con "quién habló" si el modelo lo soporta).
    4. Pasarle la transcripción a la skill de reuniones (SKILL_AUDIO, por defecto "reunion").
    5. Sacar las tareas (EXTRAER_TAREAS) y armar un .ics para agregarlas al calendario.
    6. Devolver el resumen y, según AUDIO_TRANSCRIPCION:
         docx    -> un acta en Word editable: resumen + transcripción completa
         txt     -> la transcripción completa en un .txt (con quién habló y en qué minuto)
         mensaje -> la transcripción pegada debajo del resumen
         no      -> solo el resumen

El audio no se guarda: se procesa en memoria y se descarta.
"""
import logging
import time
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Awaitable, Callable

import openai

from app.config import Configuracion
from app.documentos import MIME_DOCX, crear_acta_docx
from app.hablantes import aplicar_nombres, identificar_hablantes
from app.ia.base import ProveedorIA, formatear_para_whatsapp
from app.ia.transcripcion import FormatoNoSoportado, Transcripcion, extension_del_audio, transcribir
from app.meta_parser import MensajeEntrante
from app.skills import cargar_skills
from app.tareas import MIME_ICS, Tarea, crear_ics, extraer_tareas, texto_tareas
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


@dataclass
class Adjunto:
    """Un archivo para mandar por WhatsApp después del mensaje."""
    nombre: str
    contenido: bytes
    mime: str
    leyenda: str = ""


@dataclass
class RespuestaAudio:
    texto: str                                      # el mensaje (resumen, o un aviso si algo falló)
    adjuntos: list[Adjunto] = field(default_factory=list)  # el acta y el archivo de calendario


def duracion_legible(segundos: float) -> str:
    """45 -> '45 s' ; 125 -> '2 min' ; 3720 -> '1 h 2 min'."""
    if segundos < 60:
        return f"{round(segundos)} s"
    minutos = round(segundos / 60)
    if minutos < 60:
        return f"{minutos} min"
    return f"{minutos // 60} h {minutos % 60} min"


def armar_archivo_transcripcion(transcripcion: Transcripcion, ahora: datetime | None = None) -> Adjunto:
    """El .txt con la transcripción completa: un encabezado y una línea por intervención."""
    ahora = ahora or datetime.now()
    lineas = [
        "Transcripción de reunión",
        f"Fecha: {ahora.strftime('%d/%m/%Y %H:%M')}",
    ]
    if transcripcion.duracion_segundos:
        lineas.append(f"Duración: {duracion_legible(transcripcion.duracion_segundos)}")
    if transcripcion.con_hablantes:
        lineas.append("Hablantes: identificados como A, B, C... (en el resumen aparecen por nombre si se presentaron)")
    if transcripcion.modelo:
        lineas.append(f"Transcripción automática ({transcripcion.modelo}): puede tener errores en nombres propios.")
    lineas += ["-" * 60, "", transcripcion.texto_con_tiempos or transcripcion.texto, ""]

    return Adjunto(
        nombre=f"transcripcion_{ahora.strftime('%Y-%m-%d_%H%M')}.txt",
        # "utf-8-sig" agrega una marca al principio para que el Bloc de notas muestre bien los acentos.
        contenido="\n".join(lineas).encode("utf-8-sig"),
        mime="text/plain",
        leyenda="📄 Transcripción completa",
    )


def armar_acta_word(resumen: str, transcripcion: Transcripcion, ahora: datetime | None = None,
                    tareas: list[Tarea] | None = None) -> Adjunto:
    """El acta de reunión en Word (.docx): resumen + tareas + transcripción, para editar y compartir."""
    ahora = ahora or datetime.now()
    duracion = duracion_legible(transcripcion.duracion_segundos) if transcripcion.duracion_segundos else ""
    return Adjunto(
        nombre=f"acta_reunion_{ahora.strftime('%Y-%m-%d_%H%M')}.docx",
        contenido=crear_acta_docx(resumen, transcripcion, ahora, duracion, tareas),
        mime=MIME_DOCX,
        leyenda="📄 Acta de reunión (Word, editable): resumen + transcripción completa",
    )


def armar_archivo_calendario(tareas: list[Tarea], ahora: datetime | None = None) -> Adjunto | None:
    """
    El .ics con las tareas que tienen fecha, para agregarlas al calendario.
    Devuelve None si ninguna tarea tiene fecha (no hay nada que agendar).
    """
    ahora = ahora or datetime.now()
    contenido = crear_ics(tareas, ahora)
    if not contenido:
        return None
    return Adjunto(
        nombre=f"tareas_{ahora.strftime('%Y-%m-%d_%H%M')}.ics",
        contenido=contenido,
        mime=MIME_ICS,
        leyenda="📅 Tareas para el calendario: tocá el archivo y elegí agregarlas",
    )


async def sacar_tareas(proveedor: ProveedorIA, transcripcion: Transcripcion) -> list[Tarea]:
    """Las tareas de la reunión. Si la IA falla, devuelve [] y el resumen se manda igual."""
    inicio = time.perf_counter()
    try:
        tareas = await extraer_tareas(proveedor, transcripcion.texto)
    except Exception:
        log.exception("No se pudieron extraer las tareas: el resumen se manda sin ellas")
        return []
    log.info("Tareas detectadas en %.1f s: %d (%d con fecha)", time.perf_counter() - inicio,
             len(tareas), sum(1 for tarea in tareas if tarea.fecha))
    return tareas


async def ponerles_nombre(proveedor: ProveedorIA, transcripcion: Transcripcion) -> Transcripcion:
    """
    Reemplaza "Hablante A" por el nombre real en la transcripción, cuando se puede
    deducir de lo que se dice. Si falla, devuelve la transcripción sin cambios.
    """
    inicio = time.perf_counter()
    try:
        nombres = await identificar_hablantes(proveedor, transcripcion.texto)
    except Exception:
        log.exception("No se pudieron identificar los hablantes: quedan como Hablante A, B...")
        return transcripcion
    if not nombres:
        log.info("Hablantes sin identificar: quedan como Hablante A, B...")
        return transcripcion

    log.info("Hablantes identificados en %.1f s: %s", time.perf_counter() - inicio,
             ", ".join(f"{etiqueta}={nombre}" for etiqueta, nombre in nombres.items()))
    return replace(
        transcripcion,
        texto=aplicar_nombres(transcripcion.texto, nombres),
        texto_con_tiempos=aplicar_nombres(transcripcion.texto_con_tiempos, nombres),
        hablantes_con_nombre=True,
    )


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
) -> RespuestaAudio:
    """
    Devuelve el mensaje a enviar y los archivos que van después (el acta y el calendario).
    Los errores esperables se responden con un mensaje claro.
    recordar(skill, pregunta, respuesta): guarda el resumen en la memoria de la conversación,
    así después se puede seguir preguntando sobre esa reunión.
    """
    if config.modo_respuesta != "ia":
        return RespuestaAudio(MENSAJE_SIN_MODO_IA)
    if not config.openai_api_key:
        return RespuestaAudio(MENSAJE_SIN_OPENAI)

    try:
        extension = extension_del_audio(mensaje.mime, mensaje.nombre_archivo)
    except FormatoNoSoportado as error:
        log.warning("%s", error)
        return RespuestaAudio(MENSAJE_FORMATO)

    await avisar(MENSAJE_RECIBIDO)  # el resumen tarda: avisamos que lo recibimos

    # 1) Descargar
    try:
        audio, _ = await descargar_media(config, mensaje.media_id, TAMANIO_MAXIMO)
    except ErrorDescarga as error:
        log.error("Descarga de audio: %s", error)
        return RespuestaAudio(MENSAJE_MUY_GRANDE if error.muy_grande else MENSAJE_DESCARGA)

    # 2) Transcribir
    inicio = time.perf_counter()
    transcripcion = await transcribir_con_respaldo(config, audio, extension)
    del audio  # no se guarda el audio
    log.info("Audio transcripto en %.1f s | %.0f s de audio | hablantes: %s | %d caracteres",
             time.perf_counter() - inicio, transcripcion.duracion_segundos,
             "sí" if transcripcion.con_hablantes else "no", len(transcripcion.texto))
    if not transcripcion.texto.strip():
        return RespuestaAudio(MENSAJE_VACIO)

    proveedor = proveedor_ia()

    # 3) Ponerle nombre a cada hablante ("Hablante A" -> "Laura"), si se puede deducir
    if transcripcion.con_hablantes and config.identificar_hablantes:
        transcripcion = await ponerles_nombre(proveedor, transcripcion)

    # 4) Resumir con la skill de reuniones
    skills = cargar_skills(config.carpeta_skills)
    skill = skills.get(config.skill_audio) or skills.get(config.skill_por_defecto) or next(iter(skills.values()))
    aclaracion = " (separada por hablante)" if transcripcion.con_hablantes else ""
    consulta = f"Transcripción de una reunión grabada en audio{aclaracion}:\n\n{transcripcion.texto}"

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

    # 5) Las tareas de la reunión y el archivo para agregarlas al calendario
    tareas: list[Tarea] = []
    adjuntos: list[Adjunto] = []
    if config.extraer_tareas:
        tareas = await sacar_tareas(proveedor, transcripcion)
        if tareas:
            texto += "\n\n" + texto_tareas(tareas)
            calendario = armar_archivo_calendario(tareas)
            if calendario:
                adjuntos.append(calendario)

    # 6) La transcripción completa, según AUDIO_TRANSCRIPCION (va primero: es el documento principal)
    if config.audio_transcripcion == "mensaje":
        texto += f"\n\n*Transcripción:*\n{transcripcion.texto_con_tiempos or transcripcion.texto}"
    elif config.audio_transcripcion == "docx":
        adjuntos.insert(0, armar_acta_word(formatear_para_whatsapp(respuesta), transcripcion, tareas=tareas))
    elif config.audio_transcripcion in ("txt", "archivo"):
        adjuntos.insert(0, armar_archivo_transcripcion(transcripcion))

    return RespuestaAudio(texto, adjuntos)
