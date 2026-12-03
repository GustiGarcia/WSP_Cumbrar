"""
Transcripción de audios (audio -> texto) con la API de OpenAI.

Se usa OpenAI aunque el proveedor de las respuestas sea Gemini: hace falta
OPENAI_API_KEY. El modelo se elige con TRANSCRIPCION_MODELO.

Primero se pide la transcripción con "quién habló" (response_format="diarized_json"):
la API devuelve segmentos con una etiqueta de hablante (A, B, C...). Si el modelo
no soporta ese formato, se pide la transcripción simple (sin hablantes).

Los audios largos se parten en bloques y se transcriben en paralelo
(ver transcribir_en_bloques y app/partir_audio.py).
"""
import asyncio
import logging
import re
from dataclasses import dataclass, field

import openai
from openai import AsyncOpenAI

from app.ia.base import ErrorCuotaIA
from app.partir_audio import Bloque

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

# Letras para las etiquetas de hablante cuando el audio se parte en bloques
# (cada bloque trae sus propias A, B, C... y hay que distinguirlas).
LETRAS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


class FormatoNoSoportado(Exception):
    """El audio está en un formato que la API no acepta (por ejemplo AMR o AAC sin contenedor)."""


@dataclass
class Segmento:
    """Una intervención: cuándo empieza, qué se dijo y quién lo dijo."""
    inicio: float
    texto: str
    hablante: str = ""     # "" cuando el modelo no separa voces


@dataclass
class Transcripcion:
    texto: str
    con_hablantes: bool      # True si el texto viene separado por "Hablante A:", "Hablante B:"...
    duracion_segundos: float = 0.0
    texto_con_tiempos: str = ""   # igual que texto, con [mm:ss] al principio de cada intervención
    modelo: str = ""
    hablantes_con_nombre: bool = False   # True si "Hablante A" ya se reemplazó por el nombre real
    # True si el audio se transcribió en bloques: las etiquetas de hablante de un bloque
    # no tienen por qué ser la misma persona que las de otro (ver transcribir_en_bloques).
    por_bloques: bool = False
    segmentos: list[Segmento] = field(default_factory=list)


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


def unir_por_hablante(segmentos: list[Segmento], con_tiempos: bool = False) -> str:
    """
    Une los segmentos seguidos del mismo hablante en un solo párrafo:
        Hablante A: hola, ¿cómo están?
        Hablante B: bien, arrancamos...
    Con con_tiempos=True, cada intervención empieza con su minuto: "[01:15] Hablante B: ..."
    """
    bloques: list[list] = []   # [hablante, texto, inicio]
    for segmento in segmentos:
        texto = (segmento.texto or "").strip()
        if not texto:
            continue
        hablante = segmento.hablante or ""
        if bloques and bloques[-1][0] == hablante:
            bloques[-1][1] += " " + texto
        else:
            bloques.append([hablante, texto, float(segmento.inicio or 0)])

    lineas = []
    for hablante, texto, inicio in bloques:
        tiempo = f"[{formato_tiempo(inicio)}] " if con_tiempos else ""
        quien = f"Hablante {hablante}: " if hablante else ""
        lineas.append(f"{tiempo}{quien}{texto}")
    return "\n".join(lineas)


def armar_transcripcion(segmentos: list[Segmento], duracion: float, modelo: str,
                        por_bloques: bool = False) -> Transcripcion:
    """Arma la Transcripcion (texto plano y texto con tiempos) a partir de los segmentos."""
    con_hablantes = any(s.hablante for s in segmentos)
    return Transcripcion(
        texto=unir_por_hablante(segmentos),
        con_hablantes=con_hablantes,
        duracion_segundos=duracion,
        texto_con_tiempos=unir_por_hablante(segmentos, con_tiempos=True),
        modelo=modelo,
        por_bloques=por_bloques,
        segmentos=segmentos,
    )


def etiqueta_valida(hablante: str) -> str:
    """
    Deja la etiqueta del hablante si tiene sentido (A, B, C...) y la descarta si no.
    En los cortes entre bloques, el modelo a veces devuelve etiquetas raras como "@"
    para un pedazo de frase suelto: mejor mostrar la frase sin hablante que inventar uno.
    """
    hablante = (hablante or "").strip()
    return hablante if re.fullmatch(r"[A-Za-z][A-Za-z0-9 ]*", hablante) else ""


def _segmentos_de(respuesta) -> list[Segmento]:
    """Pasa los segmentos que devuelve OpenAI a los nuestros."""
    return [
        Segmento(inicio=float(getattr(s, "start", 0) or 0), texto=s.text or "",
                 hablante=etiqueta_valida(s.speaker))
        for s in (getattr(respuesta, "segments", None) or [])
    ]


async def transcribir_segmentos(api_key: str, modelo: str, audio: bytes,
                                extension: str) -> tuple[list[Segmento], float]:
    """
    Transcribe un audio y devuelve (segmentos, duración en segundos).
    Si el modelo no separa voces, devuelve un único segmento sin hablante.
    """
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
        duracion = float(getattr(respuesta, "duration", 0) or 0)
        segmentos = _segmentos_de(respuesta)
        if segmentos:
            return segmentos, duracion
        texto = (getattr(respuesta, "text", "") or "").strip()
        return ([Segmento(0.0, texto)] if texto else []), duracion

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
    return ([Segmento(0.0, texto)] if texto else []), duracion


async def transcribir(api_key: str, modelo: str, audio: bytes, extension: str) -> Transcripcion:
    """Transcribe el audio entero, de una sola vez."""
    segmentos, duracion = await transcribir_segmentos(api_key, modelo, audio, extension)
    return armar_transcripcion(segmentos, duracion, modelo)


def renombrar_hablantes(segmentos: list[Segmento], numero_bloque: int) -> list[Segmento]:
    """
    Cada bloque viene con sus propias etiquetas A, B, C... y no tienen por qué ser
    la misma persona que las del bloque anterior. Para no mezclar a dos personas,
    las del bloque 2 pasan a ser A2, B2...; las del bloque 3, A3, B3... y así.
    (En el bloque 1 se dejan como están.)
    """
    if numero_bloque == 0:
        return segmentos
    return [
        Segmento(s.inicio, s.texto, f"{s.hablante}{numero_bloque + 1}" if s.hablante else "")
        for s in segmentos
    ]


async def transcribir_en_bloques(api_key: str, modelo: str, bloques: list[Bloque], extension: str,
                                 en_paralelo: int = 3) -> Transcripcion:
    """
    Transcribe los bloques en paralelo y los une en una sola transcripción.

    en_paralelo: cuántos bloques a la vez (de a muchos, OpenAI puede rechazar por
    exceso de pedidos por minuto).

    Ojo: las etiquetas de hablante son por bloque (ver renombrar_hablantes). Después,
    la identificación de hablantes puede unificarlas por nombre (app/hablantes.py).
    """
    permiso = asyncio.Semaphore(en_paralelo)

    async def uno(numero: int, bloque: Bloque) -> tuple[list[Segmento], float]:
        async with permiso:
            segmentos, duracion = await transcribir_segmentos(api_key, modelo, bloque.contenido, extension)
            # Los tiempos vienen desde el inicio del bloque: les sumamos dónde empieza el bloque.
            corridos = [
                Segmento(s.inicio + bloque.desde_segundo, s.texto, s.hablante)
                for s in renombrar_hablantes(segmentos, numero)
            ]
            return corridos, duracion

    resultados = await asyncio.gather(*(uno(n, b) for n, b in enumerate(bloques)))

    segmentos = [s for parte, _ in resultados for s in parte]
    segmentos.sort(key=lambda s: s.inicio)
    duracion = sum(duracion for _, duracion in resultados)
    return armar_transcripcion(segmentos, duracion, modelo, por_bloques=len(bloques) > 1)
