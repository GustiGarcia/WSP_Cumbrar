"""
Partir un audio largo en bloques, con ffmpeg.

Transcribir una reunión de 10 minutos de una sola vez tarda varios minutos.
Partiéndola en bloques de unos pocos minutos y transcribiéndolos en paralelo,
el tiempo baja casi a la duración de un bloque.

ffmpeg viene instalado en la imagen de Docker (ver Dockerfile). Si no está
(por ejemplo, corriendo el bot con Python local), estas funciones avisan y el
bot manda el audio entero, como antes.

El audio no se guarda: los archivos temporales se borran al terminar.
"""
import asyncio
import logging
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)

TIMEOUT_FFMPEG = 300  # segundos; cortar un audio es rápido, pero no lo dejamos colgado


@dataclass
class Bloque:
    """Un pedazo del audio y en qué segundo del audio original empieza."""
    desde_segundo: float
    contenido: bytes


class ErrorFfmpeg(Exception):
    """No se pudo partir el audio (ffmpeg falta o falló)."""


def hay_ffmpeg() -> bool:
    return shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None


async def _correr(programa: str, *argumentos: str) -> bytes:
    """Ejecuta ffmpeg/ffprobe y devuelve su salida. Si falla, larga ErrorFfmpeg."""
    proceso = await asyncio.create_subprocess_exec(
        programa, *argumentos,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    try:
        salida, error = await asyncio.wait_for(proceso.communicate(), timeout=TIMEOUT_FFMPEG)
    except asyncio.TimeoutError:
        proceso.kill()
        raise ErrorFfmpeg(f"{programa} tardó más de {TIMEOUT_FFMPEG} s")
    if proceso.returncode != 0:
        raise ErrorFfmpeg(f"{programa} falló: {error.decode('utf-8', 'replace')[-300:]}")
    return salida


async def duracion_segundos(archivo: Path) -> float:
    """Cuánto dura el audio, según ffprobe. 0 si no se puede saber."""
    salida = await _correr(
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(archivo),
    )
    try:
        return float(salida.decode().strip())
    except ValueError:
        return 0.0


async def duracion_de(audio: bytes, extension: str) -> float:
    """La duración del audio que llegó por WhatsApp (0 si no hay ffmpeg o falla)."""
    if not hay_ffmpeg():
        return 0.0
    try:
        with tempfile.TemporaryDirectory() as carpeta:
            entrada = Path(carpeta) / f"audio.{extension}"
            entrada.write_bytes(audio)
            return await duracion_segundos(entrada)
    except ErrorFfmpeg as error:
        log.warning("No se pudo medir la duración del audio: %s", error)
        return 0.0


async def partir(audio: bytes, extension: str, segundos_por_bloque: int) -> list[Bloque]:
    """
    Parte el audio en bloques de segundos_por_bloque y los devuelve en orden.

    Se re-codifica a MP3 (en vez de copiar el audio tal cual) para que cada bloque
    sea un archivo válido por sí solo: copiando, los cortes caen en el keyframe más
    cercano y algunos formatos quedan sin encabezado.
    """
    if not hay_ffmpeg():
        raise ErrorFfmpeg("ffmpeg no está instalado")

    with tempfile.TemporaryDirectory() as carpeta:
        ruta = Path(carpeta)
        entrada = ruta / f"audio.{extension}"
        entrada.write_bytes(audio)

        await _correr(
            "ffmpeg", "-v", "error", "-i", str(entrada),
            "-f", "segment", "-segment_time", str(segundos_por_bloque),
            "-reset_timestamps", "1",
            "-ac", "1", "-ar", "16000", "-b:a", "64k",   # mono y 16 kHz: alcanza para voz y pesa poco
            str(ruta / "bloque%03d.mp3"),
        )

        archivos = sorted(ruta.glob("bloque*.mp3"))
        if not archivos:
            raise ErrorFfmpeg("ffmpeg no generó ningún bloque")

        return [
            Bloque(desde_segundo=numero * segundos_por_bloque, contenido=archivo.read_bytes())
            for numero, archivo in enumerate(archivos)
        ]
