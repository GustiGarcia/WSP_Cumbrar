"""
Lo que el bot contesta a un mensaje: el texto y los archivos que lo acompañan.

Está en su propio módulo porque lo usan los dos caminos (los audios en
app/audio.py y los mensajes de texto en app/procesador.py), y así ninguno de
los dos tiene que importar al otro.
"""
from dataclasses import dataclass, field


@dataclass
class Adjunto:
    """Un archivo para mandar por WhatsApp después del mensaje."""
    nombre: str
    contenido: bytes
    mime: str
    leyenda: str = ""


@dataclass
class Respuesta:
    texto: str                                             # el mensaje que se envía
    adjuntos: list[Adjunto] = field(default_factory=list)   # el acta, el calendario...
