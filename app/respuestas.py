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
class Consumo:
    """Lo que costó responder este mensaje (se anota en el registro de uso)."""
    tipo: str = "texto"            # "texto" o "audio"
    skill: str = ""                # con qué skill se respondió
    tokens_entrada: int = 0
    tokens_salida: int = 0
    segundos_audio: float = 0.0


@dataclass
class Respuesta:
    texto: str                                             # el mensaje que se envía
    adjuntos: list[Adjunto] = field(default_factory=list)   # el acta, el calendario...
    consumo: Consumo | None = None                          # None cuando no se usó la IA
