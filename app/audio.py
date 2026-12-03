"""
Audios de reuniones: de una nota de voz de WhatsApp a un resumen (y la transcripción en .txt).

Flujo:
    1. Aviso inmediato: "Recibí el audio, lo estoy procesando..."
    2. Descargar el audio de Meta.
    3. Transcribirlo con OpenAI (con "quién habló" si el modelo lo soporta). Los audios largos
       se parten en bloques y se transcriben en paralelo (ver app/partir_audio.py).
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
import math
import re
import time
from functools import lru_cache
from dataclasses import replace
from datetime import datetime
from typing import Awaitable, Callable

import openai

from app.config import Configuracion
from app.documentos import MIME_DOCX, crear_acta_docx
from app.glosario import Glosario, aplicar_correcciones, correcciones_de
from app.hablantes import aplicar_nombres, identificar_hablantes
from app.ia.base import ProveedorIA, formatear_para_whatsapp
from app.ia.transcripcion import (
    FormatoNoSoportado, Transcripcion, extension_del_audio, transcribir, transcribir_en_bloques,
)
from app.partir_audio import Bloque, ErrorFfmpeg, duracion_de, hay_ffmpeg, partir
from app.meta_parser import MensajeEntrante
from app.respuestas import Adjunto, Consumo, Respuesta
from app.skills import cargar_skills
from app.tareas import Tarea, tareas_y_archivo, texto_tareas
from app.ultimo_audio import AudioReciente, registro_audios
from app.whatsapp_client import ErrorDescarga, descargar_media

log = logging.getLogger(__name__)

TAMANIO_MAXIMO = 25 * 1024 * 1024  # límite de la API de transcripción de OpenAI

MENSAJE_RECIBIDO = "🎙️ Recibí el audio. Lo estoy transcribiendo y resumiendo; puede tardar unos minutos."
# Cuánto tarda la transcripción comparada con lo que dura el audio (medido con el
# modelo que separa voces: 11 min de audio -> unos 5 min), más lo que tarda el resumen.
FACTOR_TRANSCRIPCION = 0.55
SEGUNDOS_RESUMEN = 20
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


async def corregir_con_glosario(proveedor: ProveedorIA, transcripcion: Transcripcion,
                                config: Configuracion) -> Transcripcion:
    """
    Arregla los nombres propios y la jerga mal transcriptos, según data/glosario.txt.
    Si no hay glosario, o algo falla, devuelve la transcripción sin cambios.
    """
    terminos = obtener_glosario(config.archivo_glosario).terminos()
    if not terminos:
        return transcripcion

    inicio = time.perf_counter()
    try:
        correcciones = await correcciones_de(proveedor, transcripcion.texto, terminos)
    except Exception:
        log.exception("No se pudieron corregir los términos del glosario: sigo con la transcripción tal cual")
        return transcripcion
    if not correcciones:
        return transcripcion

    texto, cambios = aplicar_correcciones(transcripcion.texto, correcciones)
    con_tiempos, _ = aplicar_correcciones(transcripcion.texto_con_tiempos, correcciones)
    log.info("Glosario: %d correcciones en %.1f s (%s)", cambios, time.perf_counter() - inicio,
             ", ".join(f"{mal}->{bien}" for mal, bien in list(correcciones.items())[:5]))
    return replace(transcripcion, texto=texto, texto_con_tiempos=con_tiempos)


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
        nombres=nombres,
    )


@lru_cache
def obtener_glosario(ruta: str) -> Glosario:
    """Un solo glosario por archivo (se relee solo cuando el archivo cambia)."""
    return Glosario(ruta)


def aviso_recibido(duracion: float, config: Configuracion) -> str:
    """El primer mensaje, con la duración del audio y cuánto va a tardar (si se pudo medir)."""
    if not duracion:
        return MENSAJE_RECIBIDO

    estimado = estimacion_segundos(duracion, config)
    return (f"🎙️ Recibí el audio ({duracion_legible(duracion)}). "
            f"Te mando el resumen y el acta en unos {duracion_legible(estimado)}.")


def estimacion_segundos(duracion: float, config: Configuracion) -> float:
    """
    Cuánto va a tardar. Si el audio se parte, los bloques van en paralelo: lo que
    manda es cuántas tandas hacen falta, no la duración total.
    """
    if config.audio_partir_desde_segundos and duracion > config.audio_partir_desde_segundos:
        bloques = math.ceil(duracion / config.audio_bloque_segundos)
        tandas = math.ceil(bloques / max(1, config.audio_bloques_en_paralelo))
        audio_por_tanda = tandas * config.audio_bloque_segundos
    else:
        audio_por_tanda = duracion
    return audio_por_tanda * FACTOR_TRANSCRIPCION + SEGUNDOS_RESUMEN


async def transcribir_audio(config: Configuracion, audio: bytes, extension: str,
                            duracion: float) -> Transcripcion:
    """
    Transcribe el audio: entero si es corto, o partido en bloques y en paralelo si es largo.
    Si no se puede partir (falta ffmpeg o falla), manda el audio entero.
    """
    hay_que_partir = (
        config.audio_partir_desde_segundos
        and duracion > config.audio_partir_desde_segundos
        and hay_ffmpeg()
    )
    if hay_que_partir:
        try:
            bloques = await partir(audio, extension, config.audio_bloque_segundos)
            log.info("Audio partido en %d bloques de %d s: se transcriben de a %d",
                     len(bloques), config.audio_bloque_segundos, config.audio_bloques_en_paralelo)
            return await transcribir_con_respaldo(
                config, bloques=bloques, extension="mp3",   # partir() devuelve los bloques en MP3
            )
        except ErrorFfmpeg as error:
            log.warning("No se pudo partir el audio (%s): lo mando entero", error)

    return await transcribir_con_respaldo(config, audio=audio, extension=extension)


async def transcribir_con_respaldo(config: Configuracion, audio: bytes | None = None,
                                   bloques: list[Bloque] | None = None,
                                   extension: str = "") -> Transcripcion:
    """Usa TRANSCRIPCION_MODELO; si ese modelo ya no existe o no anda, prueba con el de respaldo."""
    terminos = obtener_glosario(config.archivo_glosario).terminos()

    async def con(modelo: str) -> Transcripcion:
        if bloques is not None:
            return await transcribir_en_bloques(config.openai_api_key, modelo, bloques, extension,
                                                en_paralelo=config.audio_bloques_en_paralelo,
                                                terminos=terminos)
        return await transcribir(config.openai_api_key, modelo, audio, extension, terminos)

    try:
        return await con(config.transcripcion_modelo)
    except (openai.NotFoundError, openai.BadRequestError) as error:
        respaldo = config.transcripcion_modelo_respaldo
        if not respaldo or respaldo == config.transcripcion_modelo:
            raise
        log.warning("Falló el modelo de transcripción %s (%s): uso %s",
                    config.transcripcion_modelo, getattr(error, "message", error), respaldo)
        return await con(respaldo)


async def responder_audio(
    mensaje: MensajeEntrante,
    config: Configuracion,
    proveedor_ia: Callable[[], ProveedorIA],
    avisar: Callable[[str], Awaitable[object]],
    recordar: Callable[[str, str, str], None] | None = None,
) -> Respuesta:
    """
    Devuelve el mensaje a enviar y los archivos que van después (el acta y el calendario).
    Los errores esperables se responden con un mensaje claro.
    recordar(skill, pregunta, respuesta): guarda el resumen en la memoria de la conversación,
    así después se puede seguir preguntando sobre esa reunión.
    """
    if config.modo_respuesta != "ia":
        return Respuesta(MENSAJE_SIN_MODO_IA)
    if not config.openai_api_key:
        return Respuesta(MENSAJE_SIN_OPENAI)

    try:
        extension = extension_del_audio(mensaje.mime, mensaje.nombre_archivo)
    except FormatoNoSoportado as error:
        log.warning("%s", error)
        return Respuesta(MENSAJE_FORMATO)

    # 1) Descargar (antes del aviso: así el aviso ya dice cuánto dura y cuánto va a tardar)
    try:
        audio, _ = await descargar_media(config, mensaje.media_id, TAMANIO_MAXIMO)
    except ErrorDescarga as error:
        log.error("Descarga de audio: %s", error)
        await avisar(MENSAJE_RECIBIDO)
        return Respuesta(MENSAJE_MUY_GRANDE if error.muy_grande else MENSAJE_DESCARGA)

    duracion = await duracion_de(audio, extension)
    await avisar(aviso_recibido(duracion, config))  # el resumen tarda: avisamos qué esperar

    # 2) Transcribir (los audios largos, partidos en bloques y en paralelo)
    inicio = time.perf_counter()
    transcripcion = await transcribir_audio(config, audio, extension, duracion)
    del audio  # no se guarda el audio
    log.info("Audio transcripto en %.1f s | %.0f s de audio | hablantes: %s | %d caracteres",
             time.perf_counter() - inicio, transcripcion.duracion_segundos,
             "sí" if transcripcion.con_hablantes else "no", len(transcripcion.texto))
    if not transcripcion.texto.strip():
        return Respuesta(MENSAJE_VACIO)

    proveedor = proveedor_ia()

    # 3) Corregir los nombres propios y la jerga con el glosario ("clip-up" -> "ClickUp")
    transcripcion = await corregir_con_glosario(proveedor, transcripcion, config)

    # 4) Ponerle nombre a cada hablante ("Hablante A" -> "Laura"), si se puede deducir.
    #    Se guarda la versión sin nombres: con /nombres se puede corregir después.
    sin_nombres = transcripcion
    if transcripcion.con_hablantes and config.identificar_hablantes:
        transcripcion = await ponerles_nombre(proveedor, transcripcion)

    # 5) Resumir con la skill de reuniones
    skills = cargar_skills(config.carpeta_skills, config.archivo_ficha)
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

    # 6) Las tareas de la reunión y el archivo para agregarlas al calendario
    tareas: list[Tarea] = []
    adjuntos: list[Adjunto] = []
    if config.extraer_tareas:
        tareas, calendario = await tareas_y_archivo(proveedor, transcripcion.texto, config.tareas_archivo_ics)
        if tareas:
            texto += "\n\n" + texto_tareas(tareas)
        if calendario:
            adjuntos.append(calendario)

    # 7) La transcripción completa, según AUDIO_TRANSCRIPCION (va primero: es el documento principal)
    if config.audio_transcripcion == "mensaje":
        texto += f"\n\n*Transcripción:*\n{transcripcion.texto_con_tiempos or transcripcion.texto}"
    elif config.audio_transcripcion == "docx":
        adjuntos.insert(0, armar_acta_word(formatear_para_whatsapp(respuesta), transcripcion, tareas=tareas))
    elif config.audio_transcripcion in ("txt", "archivo"):
        adjuntos.insert(0, armar_archivo_transcripcion(transcripcion))

    # 8) Guardar el audio (sin el audio: solo el texto) para poder rehacer el acta con /nombres
    if transcripcion.con_hablantes:
        registro_audios().guardar(mensaje.numero, AudioReciente(
            transcripcion=sin_nombres,
            resumen=formatear_para_whatsapp(respuesta),
            tareas=tareas,
            nombres=dict(transcripcion.nombres),
            nombres_ia=dict(transcripcion.nombres),
        ))
        if not transcripcion.hablantes_con_nombre:
            texto += ("\n\n_No pude saber quién es cada hablante. Si querés el acta con nombres, "
                      "mandame por ejemplo:_ /nombres A=Laura, B=Martín")

    # Los tokens los suma el procesador (envuelve el proveedor): acá va lo del audio.
    return Respuesta(texto, adjuntos,
                     Consumo("audio", skill.nombre, segundos_audio=transcripcion.duracion_segundos))


# ---------- /nombres: rehacer el acta del último audio con los nombres reales ----------

MENSAJE_NOMBRES_USO = (
    "Decime quién es cada hablante del último audio, por ejemplo:\n"
    "/nombres A=Laura, B=Martín\n"
    "(las letras son las que aparecen en el acta: Hablante A, Hablante B...)"
)
MENSAJE_SIN_AUDIO = (
    "No tengo un audio reciente tuyo para ponerle nombres. "
    "Mandame la nota de voz de la reunión y después usá /nombres."
)

# "A=Laura", "A: Laura", "Hablante A = Laura", "B2=Martín"
PATRON_ASIGNACION = re.compile(
    r"(?:hablante\s+)?([A-Za-z]\d{0,2})\s*[=:]\s*([^,;\n=:]+)", re.IGNORECASE
)


def leer_asignaciones(texto: str) -> dict[str, str]:
    """'A=Laura, B: Martín' -> {"A": "Laura", "B": "Martín"}. Lo que no se entiende, se ignora."""
    nombres = {}
    for etiqueta, nombre in PATRON_ASIGNACION.findall(texto or ""):
        nombre = nombre.strip()
        if nombre and len(nombre) <= 40:
            nombres[etiqueta.upper()] = nombre
    return nombres


def etiquetas_de(texto: str) -> set[str]:
    """Las etiquetas de hablante que aparecen en la transcripción: {"A", "B", "A2"...}."""
    return set(re.findall(r"\bHablante ([A-Z]\d{0,2})\b", texto))


def rehacer_con_nombres(pedido: str, numero: str, config: Configuracion) -> Respuesta:
    """
    /nombres A=Laura, B=Martín: rehace el acta del último audio con esos nombres.
    No consulta a la IA: solo reemplaza las etiquetas y vuelve a armar el Word.
    Los nombres nuevos pisan a los que había puesto la IA para esa misma letra.
    """
    nuevos = leer_asignaciones(pedido)
    if not nuevos:
        return Respuesta(MENSAJE_NOMBRES_USO)

    audio = registro_audios().obtener(numero)
    if audio is None:
        return Respuesta(MENSAJE_SIN_AUDIO)

    original = audio.transcripcion
    existentes = etiquetas_de(original.texto)
    desconocidas = sorted(set(nuevos) - existentes)
    validos = {etiqueta: nombre for etiqueta, nombre in nuevos.items() if etiqueta in existentes}
    if not validos:
        return Respuesta(f"En el último audio no hay hablantes {', '.join(desconocidas)}. "
                         f"Los que hay son: {', '.join(sorted(existentes)) or 'ninguno'}.")

    nombres = {**audio.nombres, **validos}          # lo nuevo pisa lo que había puesto la IA
    audio.nombres = nombres                          # así un segundo /nombres suma, no empieza de cero

    transcripcion = replace(
        original,
        texto=aplicar_nombres(original.texto, nombres),
        texto_con_tiempos=aplicar_nombres(original.texto_con_tiempos, nombres),
        hablantes_con_nombre=True,
        nombres=nombres,
    )
    # El resumen y las tareas se armaron con lo que había: se les cambian las etiquetas que quedaron
    # ("Hablante D") y, si la IA se había equivocado, el nombre que había puesto para esa letra.
    resumen = cambiar_nombres(audio.resumen, nombres, audio.nombres_ia)
    tareas = [replace(t, responsable=cambiar_nombres(t.responsable, nombres, audio.nombres_ia))
              for t in audio.tareas]

    acta = armar_acta_word(resumen, transcripcion, ahora=audio.fecha, tareas=tareas)
    lista = ", ".join(f"{etiqueta} = {nombre}" for etiqueta, nombre in sorted(validos.items()))
    texto = f"✏️ Listo, rehice el acta con los nombres: {lista}."
    if desconocidas:
        texto += f"\n_No encontré en la reunión: {', '.join(desconocidas)}._"
    faltan = sorted(existentes - set(nombres))
    if faltan:
        texto += f"\n_Siguen sin nombre: {', '.join(faltan)}._"
    log.info("/nombres: acta rehecha con %s", lista)
    return Respuesta(texto, [acta])


def cambiar_nombres(texto: str, nombres: dict[str, str], previos: dict[str, str]) -> str:
    """
    Cambia en un texto ya armado (el resumen, el responsable de una tarea):
    - "Hablante A" por el nombre nuevo;
    - el nombre que había puesto la IA para esa letra, si ahora es otro.
    """
    texto = aplicar_nombres(texto, nombres)
    for etiqueta, anterior in previos.items():
        nuevo = nombres.get(etiqueta)
        if nuevo and anterior and nuevo != anterior:
            texto = re.sub(rf"\b{re.escape(anterior)}\b", nuevo, texto)
    return texto
