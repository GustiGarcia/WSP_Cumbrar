"""
Tareas de la reunión: de la transcripción a un archivo de calendario (.ics).

Después de resumir el audio, se le hace a la IA una segunda consulta corta que
devuelve las tareas en formato de datos (JSON), no en prosa:

    [{"titulo": "Mandar la propuesta a Acomat", "responsable": "Martín",
      "fecha": "2026-11-28", "hora": null}]

Con esas tareas se arman tres cosas:
    - la lista que se manda por WhatsApp,
    - una tabla en el acta de Word,
    - un archivo .ics que la persona toca en WhatsApp y se agrega a su calendario
      (Google Calendar, Outlook, el de iPhone: el .ics es un formato estándar,
      así que no hace falta conectar el bot a ningún calendario en particular).

El bot NUNCA crea eventos por su cuenta: manda el archivo y la persona decide.

Las fechas habladas ("el viernes", "la semana que viene") las resuelve la IA, a
la que se le dice qué día es hoy. Como se puede equivocar, el mensaje de WhatsApp
muestra la fecha de cada tarea para que se pueda revisar antes de agendarla.
"""
import json
import logging
import re
import time
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlencode

from app.ia.base import ProveedorIA, hoy_legible
from app.respuestas import Adjunto

log = logging.getLogger(__name__)

# El tipo real de un .ics es "text/calendar", pero Meta no lo acepta al subir
# documentos (error 100: "Received file of type 'text/calendar'"). El mismo archivo
# declarado como "text/plain" sí lo acepta, y el teléfono decide con qué app abrirlo
# por la extensión .ics. Comprobado contra la Graph API el 20/11/2026.
MIME_ICS = "text/plain"

# Las tareas se reparten por toda la reunión, así que se manda bastante texto,
# pero con un tope para no gastar de más en reuniones muy largas.
CARACTERES_PARA_TAREAS = 20000
MAXIMO_TAREAS = 20
LARGO_MAXIMO_TITULO = 200
LARGO_MAXIMO_RESPONSABLE = 60

# Una fecha fuera de esta ventana es casi siempre un error de la IA (un año mal
# puesto, por ejemplo), así que se descarta y la tarea queda "sin fecha".
DIAS_HACIA_ATRAS = 1
DIAS_HACIA_ADELANTE = 365

DIAS_CORTOS = ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")

# Para los links de Google Calendar. La zona horaria se manda explícita para que
# un evento con hora no se corra si el teléfono está en otra zona.
URL_GOOGLE_CALENDAR = "https://calendar.google.com/calendar/render"
ZONA_HORARIA = "America/Argentina/Buenos_Aires"

SIN_VALOR = ("", "?", "null", "none", "no mencionado", "no mencionada",
             "sin responsable", "sin fecha", "desconocido", "equipo todo")

INSTRUCCIONES = """Extraé las tareas pendientes de una transcripción de reunión.

Hoy es {hoy_legible}.

Respondé únicamente con un array JSON. Cada tarea es un objeto con esta forma:
{{"titulo": "Mandar la propuesta a Acomat", "responsable": "Martín", "fecha": "2026-11-28", "hora": null}}

- "titulo": qué hay que hacer, en una sola línea y empezando con un verbo.
- "responsable": el nombre de quien se comprometió, tal como aparece en el texto. null si no se dice.
- "fecha": la fecha límite en formato AAAA-MM-DD. Si en la reunión dicen "el viernes",
  "mañana" o "la semana que viene", calculala a partir de la fecha de hoy. null si no se menciona.
- "hora": "HH:MM" solo si dicen una hora concreta. null si no.

Reglas:
- Solo tareas que alguien se comprometió a hacer. Ignorá ideas sueltas, comentarios
  y lo que ya está hecho.
- No inventes responsables ni fechas: si no están en el texto, poné null.
- Una tarea por objeto, sin repetir.
- Si no hay ninguna tarea, respondé [].

No agregues explicaciones ni ningún otro texto."""


@dataclass
class Tarea:
    """Una tarea de la reunión. responsable, fecha y hora pueden faltar."""
    titulo: str
    responsable: str = ""
    fecha: date | None = None
    hora: str = ""          # "HH:MM"; vacío = la tarea es para todo el día


def instrucciones_para(hoy: date) -> str:
    """Las instrucciones con la fecha de hoy, para que la IA resuelva 'el viernes'."""
    return INSTRUCCIONES.format(hoy_legible=hoy_legible(hoy))


def _texto_limpio(valor: object, largo_maximo: int) -> str:
    """Pasa un valor del JSON a texto, o a "" si no dice nada útil."""
    texto = str(valor or "").strip()
    if texto.lower() in SIN_VALOR or len(texto) > largo_maximo:
        return ""
    return texto


def _leer_fecha(valor: object, hoy: date) -> date | None:
    """Convierte "2026-11-28" a una fecha. Descarta lo que no tenga sentido."""
    texto = _texto_limpio(valor, 10)
    if not texto:
        return None
    try:
        fecha = date.fromisoformat(texto)
    except ValueError:
        log.info("Fecha de tarea descartada (formato raro): %r", texto)
        return None
    if not (hoy - timedelta(days=DIAS_HACIA_ATRAS) <= fecha <= hoy + timedelta(days=DIAS_HACIA_ADELANTE)):
        log.info("Fecha de tarea descartada (muy lejos de hoy): %s", fecha)
        return None
    return fecha


def _leer_hora(valor: object) -> str:
    """Acepta "15:00" o "15"; devuelve "15:00" o "" si no se entiende."""
    texto = _texto_limpio(valor, 8)
    partes = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?", texto)
    if not partes:
        return ""
    hora, minutos = int(partes.group(1)), int(partes.group(2) or 0)
    if hora > 23 or minutos > 59:
        return ""
    return f"{hora:02d}:{minutos:02d}"


def leer_tareas(respuesta: str, hoy: date) -> list[Tarea]:
    """
    Saca la lista de tareas de la respuesta de la IA.
    Tolera que venga envuelta en ```json ... ``` o con texto alrededor.
    Si algo no se entiende, se descarta esa tarea (no se corta todo).
    """
    bloque = re.search(r"\[.*\]", respuesta or "", re.S)
    if not bloque:
        return []
    try:
        datos = json.loads(bloque.group(0))
    except ValueError:
        log.info("La IA no devolvió un JSON válido de tareas")
        return []
    if not isinstance(datos, list):
        return []

    tareas = []
    for fila in datos[:MAXIMO_TAREAS]:
        if not isinstance(fila, dict):
            continue
        titulo = _texto_limpio(fila.get("titulo"), LARGO_MAXIMO_TITULO)
        if not titulo:
            continue
        tareas.append(Tarea(
            titulo=titulo,
            responsable=_texto_limpio(fila.get("responsable"), LARGO_MAXIMO_RESPONSABLE),
            fecha=_leer_fecha(fila.get("fecha"), hoy),
            hora=_leer_hora(fila.get("hora")),
        ))
    return tareas


async def extraer_tareas(proveedor: ProveedorIA, texto: str, hoy: date | None = None) -> list[Tarea]:
    """Devuelve las tareas de la reunión. Si algo falla, devuelve [] (el resumen igual se manda)."""
    hoy = hoy or date.today()
    respuesta = await proveedor.responder(
        texto[:CARACTERES_PARA_TAREAS], instrucciones_para(hoy), busqueda_web=False,
    )
    return leer_tareas(respuesta.texto, hoy)


# ---------- Mostrar las tareas ----------

def fecha_legible(fecha: date | None, hora: str = "") -> str:
    """None -> "sin fecha" ; 2026-11-28 -> "vie 28/11" ; con hora -> "vie 28/11 15:00"."""
    if fecha is None:
        return "sin fecha"
    texto = f"{DIAS_CORTOS[fecha.weekday()]} {fecha.strftime('%d/%m')}"
    return f"{texto} {hora}" if hora else texto


def _intervalo(tarea: Tarea) -> str:
    """El "desde/hasta" de un evento: con hora dura 1 hora; sin hora, todo el día."""
    if tarea.hora:
        inicio = datetime.combine(tarea.fecha, datetime.strptime(tarea.hora, "%H:%M").time())
        return f"{inicio:%Y%m%dT%H%M%S}/{inicio + timedelta(hours=1):%Y%m%dT%H%M%S}"
    return f"{tarea.fecha:%Y%m%d}/{tarea.fecha + timedelta(days=1):%Y%m%d}"


def enlace_calendario(tarea: Tarea) -> str:
    """
    Un link que abre Google Calendar con el evento ya cargado: la persona solo
    toca "Guardar". Es la forma que funciona en el teléfono, porque WhatsApp
    muestra un archivo .ics adjunto como si fuera un texto (comprobado).
    No hace falta conectar el bot a ningún calendario: es una URL armada a mano.
    """
    if not tarea.fecha:
        return ""
    parametros = {
        "action": "TEMPLATE",
        "text": tarea.titulo,
        "dates": _intervalo(tarea),
        "ctz": ZONA_HORARIA,
    }
    if tarea.responsable:
        parametros["details"] = f"Responsable: {tarea.responsable}"
    # safe="/": la barra que separa inicio y fin de "dates" va tal cual, como en el formato de Google.
    return f"{URL_GOOGLE_CALENDAR}?{urlencode(parametros, safe='/')}"


def texto_tareas(tareas: list[Tarea], con_enlaces: bool = True) -> str:
    """El bloque de tareas que se agrega al mensaje de WhatsApp."""
    if not tareas:
        return ""
    con_fecha = sum(1 for tarea in tareas if tarea.fecha)

    lineas = ["*📅 Tareas detectadas*"]
    if con_enlaces and con_fecha:
        lineas.append("_Tocá el link de cada una para agregarla al calendario._")
    lineas.append("")

    for numero, tarea in enumerate(tareas, start=1):
        quien = f"{tarea.responsable} — " if tarea.responsable else ""
        lineas.append(f"{numero}. {quien}{tarea.titulo} — _{fecha_legible(tarea.fecha, tarea.hora)}_")
        if con_enlaces and tarea.fecha:
            lineas.append(enlace_calendario(tarea))

    if not con_fecha:
        lineas.append("")
        lineas.append("_Ninguna tiene fecha, así que no hay nada para agendar._")
    return "\n".join(lineas)


# ---------- Archivo de calendario (.ics) ----------
# Formato iCalendar (RFC 5545): texto con una línea por campo, líneas separadas
# por \r\n y de 75 bytes como máximo. Se escribe a mano para no agregar
# dependencias: son pocas líneas y así se ve lo que hace.

def _escapar(texto: str) -> str:
    """En iCalendar hay que escapar la barra, el punto y coma, la coma y el salto de línea."""
    return (texto.replace("\\", "\\\\").replace(";", "\\;")
                 .replace(",", "\\,").replace("\n", "\\n"))


def _plegar(linea: str) -> str:
    """Corta una línea larga en varias de 75 bytes; las siguientes empiezan con un espacio."""
    partes: list[str] = []
    actual: list[str] = []
    largo, limite = 0, 75
    for caracter in linea:
        bytes_caracter = len(caracter.encode("utf-8"))
        if largo + bytes_caracter > limite:
            partes.append("".join(actual))
            actual, largo = [caracter], bytes_caracter + 1  # +1: el espacio de continuación
        else:
            actual.append(caracter)
            largo += bytes_caracter
    partes.append("".join(actual))
    return "\r\n ".join(partes)


def _sello_utc(ahora: datetime) -> str:
    """DTSTAMP tiene que ir en UTC (termina en Z). Una hora sin zona se toma como local."""
    return ahora.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _evento(tarea: Tarea, sello: str) -> list[str]:
    """Las líneas de un VEVENT (un evento del calendario) para una tarea."""
    lineas = [
        "BEGIN:VEVENT",
        f"UID:{uuid.uuid4()}@due-asistente",
        f"DTSTAMP:{sello}",
        f"SUMMARY:{_escapar(tarea.titulo)}",
    ]
    if tarea.hora:
        # Sin zona horaria: cada calendario lo muestra en la hora local (es lo que queremos).
        inicio = datetime.combine(tarea.fecha, datetime.strptime(tarea.hora, "%H:%M").time())
        lineas.append(f"DTSTART:{inicio.strftime('%Y%m%dT%H%M%S')}")
        lineas.append(f"DTEND:{(inicio + timedelta(hours=1)).strftime('%Y%m%dT%H%M%S')}")
    else:
        # Evento de todo el día: DTEND es el día siguiente (así lo pide el formato).
        lineas.append(f"DTSTART;VALUE=DATE:{tarea.fecha.strftime('%Y%m%d')}")
        lineas.append(f"DTEND;VALUE=DATE:{(tarea.fecha + timedelta(days=1)).strftime('%Y%m%d')}")

    descripcion = [f"Responsable: {tarea.responsable}"] if tarea.responsable else []
    descripcion.append("Tarea detectada automáticamente en una reunión. Revisar antes de darla por cierta.")
    lineas.append(f"DESCRIPTION:{_escapar(chr(10).join(descripcion))}")
    lineas.append("END:VEVENT")
    return lineas


def crear_ics(tareas: list[Tarea], ahora: datetime | None = None) -> bytes:
    """
    Devuelve el archivo .ics con las tareas que tienen fecha.
    Si ninguna tiene fecha, devuelve b"" (no hay nada que agendar).
    """
    ahora = ahora or datetime.now()
    con_fecha = [tarea for tarea in tareas if tarea.fecha]
    if not con_fecha:
        return b""

    lineas = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//DuE Consultora//Asistente de WhatsApp//ES",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
    ]
    sello = _sello_utc(ahora)
    for tarea in con_fecha:
        lineas += _evento(tarea, sello)
    lineas.append("END:VCALENDAR")

    return ("\r\n".join(_plegar(linea) for linea in lineas) + "\r\n").encode("utf-8")


def armar_archivo_calendario(tareas: list[Tarea], ahora: datetime | None = None) -> Adjunto | None:
    """
    El .ics listo para mandar por WhatsApp, con las tareas que tienen fecha.
    Devuelve None si ninguna tiene fecha (no hay nada que agendar).
    """
    ahora = ahora or datetime.now()
    contenido = crear_ics(tareas, ahora)
    if not contenido:
        return None
    return Adjunto(
        nombre=f"tareas_{ahora.strftime('%Y-%m-%d_%H%M')}.ics",
        contenido=contenido,
        mime=MIME_ICS,
        leyenda="📅 Las mismas tareas como archivo de calendario, para importarlas en la computadora "
                "(Google Calendar u Outlook → Importar). En el teléfono conviene usar los links.",
    )


async def tareas_y_archivo(proveedor: ProveedorIA, texto: str, con_archivo: bool = False,
                           ahora: datetime | None = None) -> tuple[list[Tarea], Adjunto | None]:
    """
    Las tareas de la reunión y, si se pide, el .ics para importarlas en la computadora.
    Es lo que usan los dos caminos (audio y texto).
    Si la IA falla, devuelve ([], None) y la respuesta se manda igual.
    """
    inicio = time.perf_counter()
    try:
        tareas = await extraer_tareas(proveedor, texto)
    except Exception:
        log.exception("No se pudieron extraer las tareas: la respuesta se manda sin ellas")
        return [], None

    log.info("Tareas detectadas en %.1f s: %d (%d con fecha)", time.perf_counter() - inicio,
             len(tareas), sum(1 for tarea in tareas if tarea.fecha))
    return tareas, (armar_archivo_calendario(tareas, ahora) if con_archivo else None)
