"""
Memoria de conversación: recuerda los últimos mensajes de cada persona.

Sin memoria, cada mensaje se responde por separado: si una skill pregunta algo
("¿a qué tipo de cliente apuntan?") y la persona contesta, esa respuesta llega
"suelta" y el bot no sabe a qué se refiere.

Con memoria, por cada número se guarda:
    - la skill de la conversación (para seguir con la misma),
    - los últimos mensajes (usuario y bot), para pasárselos a la IA como contexto.

Se guarda solo en memoria (RAM): se olvida a los MEMORIA_MINUTOS sin mensajes,
con /nuevo, al cambiar de tema con un comando, o si se reinicia el bot.
"""
import time
from dataclasses import dataclass, field
from typing import Callable

from app.ia.base import Turno

# Tope por mensaje guardado, para que el contexto (y el costo) no crezca sin límite.
# Alcanza para la transcripción de una reunión de varios minutos.
MAXIMO_CARACTERES_POR_MENSAJE = 15000


@dataclass
class Conversacion:
    skill: str
    historial: list[Turno] = field(default_factory=list)
    ultimo_uso: float = 0.0


class MemoriaConversaciones:
    def __init__(self, minutos: float = 30, maximo_mensajes: int = 10,
                 reloj: Callable[[], float] = time.monotonic):
        self.segundos = minutos * 60
        self.maximo_mensajes = maximo_mensajes
        self._reloj = reloj                      # se puede reemplazar en los tests
        self._conversaciones: dict[str, Conversacion] = {}

    def obtener(self, numero: str) -> Conversacion | None:
        """La conversación activa de ese número, o None si no hay o ya venció."""
        conversacion = self._conversaciones.get(numero)
        if conversacion is None:
            return None
        if self._reloj() - conversacion.ultimo_uso > self.segundos:
            del self._conversaciones[numero]
            return None
        return conversacion

    def guardar(self, numero: str, skill: str, pregunta: str, respuesta: str) -> None:
        """Agrega un intercambio (pregunta + respuesta) a la conversación de ese número."""
        conversacion = self.obtener(numero)
        if conversacion is None or conversacion.skill != skill:
            conversacion = Conversacion(skill=skill)       # tema nuevo: empieza de cero
            self._conversaciones[numero] = conversacion

        conversacion.historial += [
            Turno("usuario", pregunta[:MAXIMO_CARACTERES_POR_MENSAJE]),
            Turno("asistente", respuesta[:MAXIMO_CARACTERES_POR_MENSAJE]),
        ]
        # Solo los últimos N mensajes (los más viejos se olvidan)
        conversacion.historial = conversacion.historial[-self.maximo_mensajes:]
        conversacion.ultimo_uso = self._reloj()

    def olvidar(self, numero: str) -> None:
        self._conversaciones.pop(numero, None)
