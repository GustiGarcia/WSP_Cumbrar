"""
Transcripción de audios (audio -> texto) con la API de OpenAI.

Se usa OpenAI aunque el proveedor de las respuestas sea Gemini: hace falta
OPENAI_API_KEY. El modelo se elige con TRANSCRIPCION_MODELO.

Primero se pide la transcripción con "quién habló" (response_format="diarized_json"):
la API devuelve segmentos con una etiqueta de hablante (A, B, C...). Si el modelo
no soporta ese formato, se pide la transcripción simple (sin hablantes).
"""
import logging
from dataclasses import dataclass

import openai
from openai import AsyncOpenAI

from app.ia.base import ErrorCuotaIA

log = logging.getLogger(__name__)

# Formatos que acepta la API de transcripción de OpenAI.
# WhatsApp manda las notas de voz como "audio/ogg; codecs=opus".
EXTENSION_POR_MIME = {
    "audio/ogg": "ogg",
    "audio/opus": "ogg",
    "audio/mpeg": "mp3",
    "audio/mp3": "mp3",
    "audio/mp4": "m4a",
    "audio/x-m4a": "m4a",
    "audio/m4a": "m4a",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/wave": "wav",
    "audio/webm": "webm",
    "audio/flac": "flac",
    "video/mp4": "mp4",
}
EXTENSIONES_ACEPTADAS = {"ogg", "mp3", "m4a", "mp4", "wav", "webm", "flac", "mpga", "mpeg"}


class FormatoNoSoportado(Exception):
    """El audio está en un formato que la API no acepta (por ejemplo AMR o AAC sin contenedor)."""


@dataclass
class Transcripcion:
    texto: str
    con_hablantes: bool      # True si el texto viene separado por "Hablante A:", "Hablante B:"...
    duracion_segundos: float = 0.0
    texto_con_tiempos: str = ""   # igual que texto, con [mm:ss] al principio de cada intervención
    modelo: str = ""
    hablantes_con_nombre: bool = False   # True si "Hablante A" ya se reemplazó por el nombre real


def formato_tiempo(segundos: float) -> str:
    """75 -> '01:15' ; 3725 -> '1:02:05'."""
    total = int(segundos)
    horas, resto = divmod(total, 3600)
    minutos, segs = divmod(resto, 60)
    return f"{horas}:{minutos:02d}:{segs:02d}" if horas else f"{minutos:02d}:{segs:02d}"


def extension_del_audio(mime: str, nombre_archivo: str = "") -> str:
    """
    Elige la extensión del archivo para mandarlo a la API (la usa para reconocer el formato).
    'audio/ogg; codecs=opus' -> 'ogg'.  Si viene un nombre de archivo, se respeta su extensión.
    """
    if "." in nombre_archivo:
        extension = nombre_archivo.rsplit(".", 1)[1].lower()
        if extension == "opus":
            return "ogg"
        if extension in EXTENSIONES_ACEPTADAS:
            return extension
    tipo = mime.split(";")[0].strip().lower()
    if tipo in EXTENSION_POR_MIME:
        return EXTENSION_POR_MIME[tipo]
    raise FormatoNoSoportado(f"Formato de audio no soportado: {mime or nombre_archivo or 'desconocido'}")


def unir_por_hablante(segmentos, con_tiempos: bool = False) -> str:
    """
    Une los segmentos seguidos del mismo hablante en un solo párrafo:
        Hablante A: hola, ¿cómo están?
        Hablante B: bien, arrancamos...
    Con con_tiempos=True, cada intervención empieza con su minuto: "[01:15] Hablante B: ..."
    """
    bloques: list[list] = []   # [hablante, texto, inicio]
    for segmento in segmentos:
        texto = (segmento.text or "").strip()
        if not texto:
            continue
        hablante = segmento.speaker or "?"
        if bloques and bloques[-1][0] == hablante:
            bloques[-1][1] += " " + texto
        else:
            bloques.append([hablante, texto, float(getattr(segmento, "start", 0) or 0)])
    lineas = []
    for hablante, texto, inicio in bloques:
        tiempo = f"[{formato_tiempo(inicio)}] " if con_tiempos else ""
        lineas.append(f"{tiempo}Hablante {hablante}: {texto}")
    return "\n".join(lineas)


async def transcribir(api_key: str, modelo: str, audio: bytes, extension: str) -> Transcripcion:
    cliente = AsyncOpenAI(api_key=api_key)
    archivo = (f"audio.{extension}", audio)

    try:
        # 1) Con hablantes. chunking_strategy="auto" es obligatorio para audios de más de 30 s.
        respuesta = await cliente.audio.transcriptions.create(
            model=modelo,
            file=archivo,
            response_format="diarized_json",
            chunking_strategy="auto",
        )
        segmentos = getattr(respuesta, "segments", None) or []
        duracion = float(getattr(respuesta, "duration", 0) or 0)
        if segmentos:
            return Transcripcion(
                texto=unir_por_hablante(segmentos),
                con_hablantes=True,
                duracion_segundos=duracion,
                texto_con_tiempos=unir_por_hablante(segmentos, con_tiempos=True),
                modelo=modelo,
            )
        texto = (getattr(respuesta, "text", "") or "").strip()
        return Transcripcion(texto=texto, con_hablantes=False, duracion_segundos=duracion,
                             texto_con_tiempos=texto, modelo=modelo)

    except openai.RateLimitError as error:
        raise ErrorCuotaIA(str(error)) from error
    except openai.BadRequestError as error:
        # El modelo no soporta "quién habló": pedimos la transcripción simple.
        log.warning("Transcripción con hablantes no disponible (%s): pido la simple", error.message)

    try:
        respuesta = await cliente.audio.transcriptions.create(model=modelo, file=archivo)
    except openai.RateLimitError as error:
        raise ErrorCuotaIA(str(error)) from error

    # La transcripción simple no devuelve la duración del audio. Consecuencias:
    # el mensaje no muestra "Audio de X min" y, sobre todo, los minutos de audio
    # NO se suman al costo del día (ver app/uso.py): el gasto queda por debajo
    # del real. Pasa solo cuando el modelo con hablantes falla, así que se avisa.
    duracion = float(getattr(respuesta, "duration", 0) or 0)
    if not duracion:
        log.warning("La transcripción simple no trajo la duración del audio: "
                    "esos minutos no se van a contar en el costo del día")
    texto = (respuesta.text or "").strip()
    return Transcripcion(texto=texto, con_hablantes=False, duracion_segundos=duracion,
                         texto_con_tiempos=texto, modelo=modelo)
