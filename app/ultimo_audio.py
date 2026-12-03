"""
El último audio de cada persona, para poder rehacer el acta después.

Cuando en una reunión nadie se presenta, la transcripción queda con "Hablante A",
"Hablante B"... Con /nombres A=Laura, B=Martín la persona le dice al bot quién era
quién, y el bot rehace el acta del último audio con esos nombres.

Para eso se guarda, por número:
    - la transcripción ORIGINAL, antes de ponerle nombres (así un nombre que puso
      la IA se puede corregir: /nombres A=Sofía pisa el "A=Laura" de la IA);
    - los nombres que ya tiene (los de la IA y los que se fueron corrigiendo);
    - el resumen y las tareas, para volver a armar el acta completa.

Se guarda solo en memoria (RAM), como la conversación: se olvida a las HORAS_RECORDAR
o si se reinicia el bot. El audio en sí nunca se guarda.
"""
import time
from dataclasses import dataclass, field
from datetime import datetime
from functools import lru_cache
from typing import Callable

from app.ia.transcripcion import Transcripcion
from app.tareas import Tarea

HORAS_RECORDAR = 6


@dataclass
class AudioReciente:
    transcripcion: Transcripcion          # sin nombres puestos: con "Hablante A", "Hablante B"...
    resumen: str                          # el resumen tal como se mandó (formato WhatsApp)
    tareas: list[Tarea] = field(default_factory=list)
    nombres: dict[str, str] = field(default_factory=dict)   # {"A": "Laura"}: los que ya tiene
    # Los que puso la IA al procesar el audio: con esos se armaron el resumen y las tareas,
    # así que hay que saberlos para corregirlos si /nombres dice otra cosa.
    nombres_ia: dict[str, str] = field(default_factory=dict)
    fecha: datetime = field(default_factory=datetime.now)
    guardado: float = 0.0


class RegistroAudios:
    def __init__(self, horas: float = HORAS_RECORDAR, reloj: Callable[[], float] = time.monotonic):
        self.segundos = horas * 3600
        self._reloj = reloj                     # se puede reemplazar en los tests
        self._audios: dict[str, AudioReciente] = {}

    def guardar(self, numero: str, audio: AudioReciente) -> None:
        audio.guardado = self._reloj()
        self._audios[numero] = audio

    def obtener(self, numero: str) -> AudioReciente | None:
        audio = self._audios.get(numero)
        if audio is None:
            return None
        if self._reloj() - audio.guardado > self.segundos:
            del self._audios[numero]
            return None
        return audio


@lru_cache
def registro_audios() -> RegistroAudios:
    """Un solo registro para todo el bot."""
    return RegistroAudios()
