"""
Registro de uso: cuántas consultas hace cada persona y cuántos tokens gasta.

Sirve para dos cosas:

    1. Poner un **tope diario** por persona (LIMITE_CONSULTAS_DIA), así nadie
       puede gastar la cuenta de la IA sin querer (o queriendo).
    2. Saber **cuánto cuesta de verdad** el bot, con datos y no con estimaciones:
       el comando /uso muestra el resumen del día.

Se guarda en un archivo SQLite (ARCHIVO_USO, por defecto registro/uso.sqlite).
Es una base de datos de un solo archivo que ya viene con Python: no hay que
instalar ni levantar nada. A diferencia de la memoria de conversación, esto
**sobrevive al reinicio**, porque es justamente lo que hay que poder mirar
después.

Qué NO se guarda: ni el texto de los mensajes ni las respuestas. Solo el número,
la skill, la fecha y los números del consumo.
"""
import logging
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from app.ia.base import ProveedorIA, RespuestaIA

log = logging.getLogger(__name__)

ESQUEMA = """
CREATE TABLE IF NOT EXISTS uso (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha          TEXT    NOT NULL,          -- "2026-11-25", para agrupar por día
    momento        TEXT    NOT NULL,          -- fecha y hora, para mirar en detalle
    numero         TEXT    NOT NULL,
    skill          TEXT    NOT NULL,
    tipo           TEXT    NOT NULL,          -- "texto" o "audio"
    tokens_entrada INTEGER NOT NULL DEFAULT 0,
    tokens_salida  INTEGER NOT NULL DEFAULT 0,
    segundos_audio REAL    NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_uso_fecha_numero ON uso (fecha, numero);
"""


@dataclass
class Resumen:
    """Lo consumido en un día (por una persona o por todo el bot)."""
    consultas: int = 0
    audios: int = 0
    tokens_entrada: int = 0
    tokens_salida: int = 0
    segundos_audio: float = 0.0

    @property
    def tokens(self) -> int:
        return self.tokens_entrada + self.tokens_salida


class RegistroUso:
    """
    Guarda y consulta el uso. Abre una conexión por operación: son pocas
    consultas por mensaje y así no hay que preocuparse por los hilos
    (las tareas en segundo plano de FastAPI no corren todas en el mismo).
    """

    def __init__(self, archivo: str):
        self.archivo = Path(archivo)
        self.archivo.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._conectar()) as conexion:
            conexion.executescript(ESQUEMA)

    def _conectar(self) -> sqlite3.Connection:
        # timeout: si otra consulta está escribiendo, espera en vez de fallar.
        return sqlite3.connect(self.archivo, timeout=5)

    def registrar(self, numero: str, skill: str, tipo: str = "texto",
                  tokens_entrada: int = 0, tokens_salida: int = 0,
                  segundos_audio: float = 0.0, momento: datetime | None = None) -> None:
        """Anota una consulta. Si falla, se avisa en el log y no se corta la respuesta."""
        momento = momento or datetime.now()
        try:
            with closing(self._conectar()) as conexion, conexion:
                conexion.execute(
                    "INSERT INTO uso (fecha, momento, numero, skill, tipo, tokens_entrada,"
                    " tokens_salida, segundos_audio) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (momento.date().isoformat(), momento.isoformat(timespec="seconds"), numero,
                     skill, tipo, tokens_entrada, tokens_salida, segundos_audio),
                )
        except sqlite3.Error:
            log.exception("No se pudo registrar el uso de %s (la respuesta se manda igual)", numero)

    def consultas_del_dia(self, numero: str, dia: date | None = None) -> int:
        """Cuántas consultas hizo esa persona hoy (es lo que mira el tope)."""
        dia = dia or date.today()
        try:
            with closing(self._conectar()) as conexion:
                fila = conexion.execute(
                    "SELECT COUNT(*) FROM uso WHERE fecha = ? AND numero = ?",
                    (dia.isoformat(), numero),
                ).fetchone()
            return fila[0] if fila else 0
        except sqlite3.Error:
            # Si no se puede leer, NO se bloquea a nadie: es mejor dejar pasar
            # una consulta de más que dejar el bot sin responder.
            log.exception("No se pudo leer el uso de %s: no se aplica el tope", numero)
            return 0

    def resumen_del_dia(self, numero: str | None = None, dia: date | None = None) -> Resumen:
        """El resumen del día. Con numero=None, de todo el bot."""
        dia = dia or date.today()
        condicion, parametros = "fecha = ?", [dia.isoformat()]
        if numero:
            condicion += " AND numero = ?"
            parametros.append(numero)
        try:
            with closing(self._conectar()) as conexion:
                fila = conexion.execute(
                    "SELECT COUNT(*), COALESCE(SUM(tipo = 'audio'), 0), COALESCE(SUM(tokens_entrada), 0),"
                    " COALESCE(SUM(tokens_salida), 0), COALESCE(SUM(segundos_audio), 0)"
                    f" FROM uso WHERE {condicion}", parametros,
                ).fetchone()
        except sqlite3.Error:
            log.exception("No se pudo leer el resumen de uso")
            return Resumen()
        return Resumen(consultas=fila[0], audios=fila[1], tokens_entrada=fila[2],
                       tokens_salida=fila[3], segundos_audio=fila[4])


class ProveedorContado:
    """
    Envuelve un proveedor de IA y suma los tokens de TODAS las consultas que se
    hacen para un mensaje: elegir la skill, identificar hablantes, resumir y
    sacar las tareas. Si se contara solo la consulta principal, el costo del día
    quedaría muy por debajo del real (en un audio, la de las tareas es casi igual
    de grande que la del resumen).

    Es un "decorador": por fuera se usa igual que un proveedor, así que no hay que
    tocar ninguna de las funciones que lo reciben.
    """

    def __init__(self, proveedor: ProveedorIA):
        self.proveedor = proveedor
        self.tokens_entrada = 0
        self.tokens_salida = 0
        self.consultas = 0

    @property
    def nombre(self) -> str:
        return self.proveedor.nombre

    async def responder(self, pregunta: str, instrucciones: str, busqueda_web: bool = True,
                        historial=None) -> RespuestaIA:
        respuesta = await self.proveedor.responder(pregunta, instrucciones,
                                                   busqueda_web=busqueda_web, historial=historial)
        self.tokens_entrada += respuesta.tokens_entrada
        self.tokens_salida += respuesta.tokens_salida
        self.consultas += 1
        return respuesta


def costo_estimado(resumen: Resumen, precio_entrada: float, precio_salida: float,
                   precio_audio_minuto: float) -> float:
    """
    Costo aproximado en dólares. Los precios se cargan en el .env porque cambian
    seguido y dependen del modelo: los de tokens son por millón, el del audio por minuto.
    Con los precios en 0 (lo que viene por defecto) devuelve 0 y no se muestra nada.
    """
    return (resumen.tokens_entrada / 1_000_000 * precio_entrada
            + resumen.tokens_salida / 1_000_000 * precio_salida
            + resumen.segundos_audio / 60 * precio_audio_minuto)


def texto_resumen(mio: Resumen, total: Resumen, costo: float = 0.0, limite: int = 0) -> str:
    """El mensaje del comando /uso."""
    lineas = ["*📊 Uso de hoy*", ""]
    tope = f" de {limite}" if limite else ""
    lineas.append(f"*Vos:* {mio.consultas}{tope} consultas · {mio.tokens:,} tokens".replace(",", "."))
    if mio.audios:
        lineas.append(f"      {mio.audios} audio(s), {round(mio.segundos_audio / 60)} min")

    lineas.append(f"*Todo el bot:* {total.consultas} consultas · {total.tokens:,} tokens".replace(",", "."))
    if total.audios:
        lineas.append(f"      {total.audios} audio(s), {round(total.segundos_audio / 60)} min")

    if costo:
        lineas += ["", f"_Costo aproximado del día: USD {costo:.2f}_"]
    return "\n".join(lineas)
