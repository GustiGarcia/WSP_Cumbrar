"""
Memoria de conversación: recuerda los últimos mensajes de cada persona.

Sin memoria, cada mensaje se responde por separado: si una skill pregunta algo
("¿a qué tipo de cliente apuntan?") y la persona contesta, esa respuesta llega
"suelta" y el bot no sabe a qué se refiere.

Con memoria, por cada número se guarda:
    - la skill de la conversación (para seguir con la misma),
    - los últimos mensajes (usuario y bot), para pasárselos a la IA como contexto.

La conversación se olvida a los MEMORIA_MINUTOS sin mensajes, con /nuevo o al
cambiar de tema con un comando.

Hay dos formas de guardarla, con la misma interfaz:

    MemoriaConversaciones  en RAM. Se pierde al reiniciar el bot, pero el texto de
                           las conversaciones NUNCA toca el disco.
    MemoriaEnDisco         en un archivo SQLite. Sobrevive al reinicio y la comparten
                           varios procesos, pero el texto queda escrito en la PC.

Se elige con MEMORIA_EN_DISCO en el .env (ver crear_memoria más abajo). La de disco
borra sola lo vencido en cada consulta, así el archivo no se convierte en un
historial de todo lo que se habló.
"""
import json
import logging
import sqlite3
import time
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable

from app.ia.base import Turno

log = logging.getLogger(__name__)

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


# --- La misma memoria, pero guardada en un archivo ---

ESQUEMA = """
CREATE TABLE IF NOT EXISTS conversaciones (
    numero     TEXT PRIMARY KEY,
    skill      TEXT NOT NULL,
    historial  TEXT NOT NULL,          -- los turnos, como JSON
    ultimo_uso TEXT NOT NULL           -- fecha y hora, para saber cuándo vence
);
"""


class MemoriaEnDisco:
    """
    Igual que MemoriaConversaciones, pero en un archivo SQLite: la conversación
    sobrevive a reiniciar el bot y la comparten todos los procesos.

    Se usa la hora del reloj (no un contador interno) porque tiene que seguir
    valiendo después de un reinicio. En cada consulta se borra lo vencido, así el
    archivo no se convierte en un historial de todo lo que se habló.

    Si la base falla, el bot responde igual: se avisa en el log y se sigue como si
    no hubiera conversación anterior. Perder el contexto molesta; quedarse sin
    respuesta es peor.
    """

    def __init__(self, archivo: str, minutos: float = 30, maximo_mensajes: int = 10,
                 reloj: Callable[[], datetime] = datetime.now):
        self.archivo = Path(archivo)
        self.minutos = minutos
        self.maximo_mensajes = maximo_mensajes
        self._reloj = reloj                      # se puede reemplazar en los tests
        self.archivo.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._conectar()) as conexion:
            conexion.executescript(ESQUEMA)

    def _conectar(self) -> sqlite3.Connection:
        return sqlite3.connect(self.archivo, timeout=5)

    def _borrar_vencidas(self, conexion: sqlite3.Connection) -> None:
        """Saca del archivo todo lo que ya pasó MEMORIA_MINUTOS sin usarse."""
        limite = self._reloj() - timedelta(minutes=self.minutos)
        conexion.execute("DELETE FROM conversaciones WHERE ultimo_uso < ?", (limite.isoformat(),))

    def obtener(self, numero: str) -> Conversacion | None:
        """La conversación activa de ese número, o None si no hay o ya venció."""
        try:
            with closing(self._conectar()) as conexion, conexion:
                self._borrar_vencidas(conexion)
                fila = conexion.execute(
                    "SELECT skill, historial FROM conversaciones WHERE numero = ?", (numero,)
                ).fetchone()
        except sqlite3.Error:
            log.exception("No se pudo leer la memoria de %s: se sigue sin conversación anterior", numero)
            return None

        if fila is None:
            return None
        skill, historial = fila
        try:
            turnos = [Turno(t["rol"], t["texto"]) for t in json.loads(historial)]
        except (ValueError, KeyError, TypeError):
            log.warning("Memoria ilegible para %s: se empieza de cero", numero)
            return None
        return Conversacion(skill=skill, historial=turnos)

    def guardar(self, numero: str, skill: str, pregunta: str, respuesta: str) -> None:
        """Agrega un intercambio (pregunta + respuesta) a la conversación de ese número."""
        conversacion = self.obtener(numero)
        if conversacion is None or conversacion.skill != skill:
            conversacion = Conversacion(skill=skill)       # tema nuevo: empieza de cero

        historial = conversacion.historial + [
            Turno("usuario", pregunta[:MAXIMO_CARACTERES_POR_MENSAJE]),
            Turno("asistente", respuesta[:MAXIMO_CARACTERES_POR_MENSAJE]),
        ]
        historial = historial[-self.maximo_mensajes:]      # solo los últimos N mensajes
        como_json = json.dumps([{"rol": t.rol, "texto": t.texto} for t in historial], ensure_ascii=False)

        try:
            with closing(self._conectar()) as conexion, conexion:
                conexion.execute(
                    "INSERT INTO conversaciones (numero, skill, historial, ultimo_uso)"
                    " VALUES (?, ?, ?, ?)"
                    " ON CONFLICT(numero) DO UPDATE SET skill=excluded.skill,"
                    " historial=excluded.historial, ultimo_uso=excluded.ultimo_uso",
                    (numero, skill, como_json, self._reloj().isoformat()),
                )
        except sqlite3.Error:
            log.exception("No se pudo guardar la memoria de %s (la respuesta se manda igual)", numero)

    def olvidar(self, numero: str) -> None:
        try:
            with closing(self._conectar()) as conexion, conexion:
                conexion.execute("DELETE FROM conversaciones WHERE numero = ?", (numero,))
        except sqlite3.Error:
            log.exception("No se pudo borrar la memoria de %s", numero)
