"""
Confirmar antes de actuar.

Regla del proyecto: **todo lo que salga para afuera se confirma primero**. El bot
no manda, no agenda y no escribe en ningún lado por su cuenta: prepara la acción,
muestra lo que va a hacer y espera un "sí".

Cómo funciona:

    1. Alguien pide algo que sale para afuera (por ahora, reenviarle un texto a
       otra persona de la consultora).
    2. En vez de hacerlo, se guarda una AccionPendiente para ese número y se le
       contesta qué va a pasar.
    3. El mensaje siguiente de esa persona se lee como respuesta:
         "sí", "dale", "ok"   -> se ejecuta
         "no", "cancelá"      -> se descarta
         cualquier otra cosa  -> se descarta y el mensaje sigue su camino normal
    4. Si pasan MINUTOS_PARA_CONFIRMAR sin respuesta, la acción se vence sola.

Las acciones pendientes viven **en RAM a propósito**, a diferencia de la memoria
de conversación. Si el bot se reinicia, se pierden: es preferible que alguien
tenga que volver a pedir algo a que el bot ejecute, media hora después y tras un
reinicio, algo que la persona ya dio por cancelado.

Ante la duda, NO se actúa: cualquier respuesta que no sea claramente un sí o un
no cancela lo pendiente.
"""
import logging
import time
import unicodedata
from dataclasses import dataclass, field
from typing import Callable

log = logging.getLogger(__name__)

MINUTOS_PARA_CONFIRMAR = 10

# Respuestas que cuentan como sí o como no. Se comparan con el mensaje ENTERO
# (ya limpio), no como "contiene": si no, "no sé si mandarlo" contaría como "no".
CONFIRMACIONES = {
    "si", "sí", "ok", "oka", "okey", "dale", "dale si", "si dale", "confirmo", "confirmado",
    "listo", "sip", "obvio", "hacelo", "mandalo", "mandala", "perfecto", "va", "vale", "correcto",
    "si por favor", "ok gracias", "de una",
}
RECHAZOS = {
    "no", "nop", "nope", "cancelar", "cancela", "cancelá", "cancelalo", "cancelado",
    "mejor no", "no gracias", "olvidalo", "olvidate", "dejalo", "deja", "dejá", "pará", "para",
    "no mandes", "no lo mandes", "todavia no", "todavía no",
}

MENSAJE_CANCELADO = "Listo, no lo hice."
MENSAJE_CANCELADO_POR_OTRO = "_Cancelé lo que estaba esperando que confirmes._"
MENSAJE_VENCIDO = ("Ya pasó demasiado tiempo desde que te lo pregunté, así que no lo hice. "
                   "Si todavía lo querés, pedímelo de nuevo.")


@dataclass
class AccionPendiente:
    """Algo que el bot va a hacer recién cuando la persona lo confirme."""
    tipo: str                       # "reenviar", y en el futuro "agendar", "registrar"...
    descripcion: str                # lo que se le muestra a la persona antes de confirmar
    datos: dict = field(default_factory=dict)   # lo que la acción necesita para ejecutarse
    momento: float = 0.0            # cuándo se pidió la confirmación


def limpiar(texto: str) -> str:
    """"  ¡Sí, dale!  " -> "si dale". Sin acentos, sin signos y en minúsculas."""
    sin_acentos = "".join(letra for letra in unicodedata.normalize("NFD", texto or "")
                          if unicodedata.category(letra) != "Mn")
    solo_letras = "".join(letra if letra.isalnum() or letra.isspace() else " " for letra in sin_acentos)
    return " ".join(solo_letras.lower().split())


def leer_respuesta(texto: str) -> str:
    """Devuelve "si", "no" u "otra" según lo que haya contestado la persona."""
    limpio = limpiar(texto)
    # Solo se toman como respuesta los mensajes cortos: "sí" es una respuesta,
    # "si querés después vemos lo del informe" es otro mensaje.
    if not limpio or len(limpio.split()) > 3:
        return "otra"
    if limpio in {limpiar(opcion) for opcion in CONFIRMACIONES}:
        return "si"
    if limpio in {limpiar(opcion) for opcion in RECHAZOS}:
        return "no"
    return "otra"


class RegistroPendientes:
    """Una acción pendiente por número, que se vence sola."""

    def __init__(self, minutos: float = MINUTOS_PARA_CONFIRMAR,
                 reloj: Callable[[], float] = time.monotonic):
        self.segundos = minutos * 60
        self._reloj = reloj                      # se puede reemplazar en los tests
        self._pendientes: dict[str, AccionPendiente] = {}

    def guardar(self, numero: str, accion: AccionPendiente) -> None:
        accion.momento = self._reloj()
        self._pendientes[numero] = accion
        log.info("PENDIENTE de confirmar para %s: %s", numero, accion.tipo)

    def obtener(self, numero: str) -> AccionPendiente | None:
        """La acción pendiente de ese número, o None si no hay o ya venció."""
        accion = self._pendientes.get(numero)
        if accion is None:
            return None
        if self._reloj() - accion.momento > self.segundos:
            del self._pendientes[numero]
            log.info("La confirmación de %s venció sin respuesta (%s)", numero, accion.tipo)
            return None
        return accion

    def vencida(self, numero: str) -> bool:
        """True si había una acción y se venció justo ahora (para poder avisarlo)."""
        accion = self._pendientes.get(numero)
        return accion is not None and self._reloj() - accion.momento > self.segundos

    def olvidar(self, numero: str) -> None:
        self._pendientes.pop(numero, None)
