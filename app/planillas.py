"""
/planilla: arma un Excel (.xlsx) con lo que se pida y lo manda por WhatsApp.

    /planilla objetivos del trimestre para Acomat, con indicador y meta
    /planilla plan de contenidos de diciembre
    /planilla                      -> pasa a Excel la última respuesta del bot
    /planilla agregale una columna de presupuesto   -> cambia la última planilla

Cómo funciona:
    1. La IA NO arma el archivo: devuelve solo los datos en JSON
       ({"titulo", "hojas": [{"nombre", "columnas", "filas"}], "nota"}).
    2. Acá se validan (límites de hojas, filas, columnas y largo de cada celda).
    3. Con openpyxl se arma el .xlsx con formato: encabezado en negrita, filtros,
       primera fila fija, ancho de columnas, fechas como fechas y números como números.

Así el formato es siempre el mismo y la IA no puede meter nada raro en el archivo:
las celdas que empiezan con "=" se guardan como texto, nunca como fórmulas.

Como contexto, la IA recibe la última respuesta del bot y la última planilla
de esa persona (se recuerda en RAM unas horas), para poder decir "pasá esto a
Excel" o "agregale una columna" sin repetir todo.
"""
import io
import json
import logging
import re
import time
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app.ia.base import ProveedorIA, con_fecha_de_hoy
from app.respuestas import Adjunto

log = logging.getLogger(__name__)

MIME_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MAXIMO_HOJAS = 5
MAXIMO_FILAS = 500
MAXIMO_COLUMNAS = 20
LARGO_MAXIMO_CELDA = 1000
LARGO_MAXIMO_TITULO = 100
ANCHO_MAXIMO_COLUMNA = 50
CARACTERES_DE_CONTEXTO = 8000         # de la respuesta anterior que se le pasa a la IA
HORAS_RECORDAR = 6

MENSAJE_USO = (
    "📊 */planilla* arma un Excel con lo que me pidas. Por ejemplo:\n"
    "• /planilla objetivos del trimestre para Acomat, con indicador y meta\n"
    "• /planilla plan de contenidos de diciembre: fecha, red, formato y tema\n\n"
    "Si lo mandás solo (/planilla) paso a Excel mi última respuesta, "
    "pero ahora no tengo ninguna reciente."
)
MENSAJE_NO_SALIO = (
    "No pude armar la planilla con eso 😕. Probá decirme qué columnas querés, "
    "por ejemplo: /planilla tareas de la semana con responsable, fecha y estado"
)

INSTRUCCIONES = """Sos el asistente de una consultora de marketing digital. Tu tarea es armar los DATOS de una planilla de Excel.

Respondé SOLO con un JSON, sin texto antes ni después, con esta forma:
{"titulo": "Título corto", "hojas": [{"nombre": "Nombre de la hoja", "columnas": ["Col 1", "Col 2"], "filas": [["valor", 10], ["valor", 20]]}], "nota": "una frase opcional para quien la pidió"}

Reglas:
- Cada fila tiene exactamente un valor por columna, en el mismo orden. Si no hay dato, poné "".
- Fechas en formato AAAA-MM-DD. Números como números (1500, no "1.500"). Porcentajes como "15%".
- No uses fórmulas.
- Usá una sola hoja salvo que el pedido tenga partes claramente distintas (máximo 5 hojas).
- Columnas claras y útiles para trabajar: si son objetivos, incluí indicador, meta, responsable y fecha; si son tareas, responsable, fecha y estado.
- No inventes datos concretos de clientes (cifras reales, nombres de personas). Si faltan, dejá la celda vacía o poné un ejemplo marcado como "(ejemplo)".
- Si te paso una PLANILLA ANTERIOR y el pedido es cambiarla (agregar, quitar, corregir), devolvé la planilla completa ya modificada.
- Si te paso la ÚLTIMA RESPUESTA DEL ASISTENTE y el pedido se refiere a ella ("esto", "lo anterior", o no hay pedido), pasá su contenido a la planilla. Si el pedido es sobre otra cosa, ignorala.
- Escribí en español rioplatense."""


@dataclass
class Hoja:
    nombre: str
    columnas: list[str]
    filas: list[list] = field(default_factory=list)


@dataclass
class Planilla:
    titulo: str
    hojas: list[Hoja]
    nota: str = ""

    def a_json(self) -> str:
        """Para volver a pasársela a la IA cuando se pide un cambio."""
        return json.dumps({"titulo": self.titulo, "nota": self.nota,
                           "hojas": [{"nombre": h.nombre, "columnas": h.columnas,
                                      "filas": [[_para_json(v) for v in f] for f in h.filas]}
                                     for h in self.hojas]}, ensure_ascii=False)


def _para_json(valor):
    return valor.isoformat() if isinstance(valor, (date, datetime)) else valor


# ---------- Leer lo que devuelve la IA ----------

def _texto(valor: object, largo: int) -> str:
    if valor is None:
        return ""
    return " ".join(str(valor).split())[:largo]


def _celda(valor: object):
    """Lo que viene en el JSON -> lo que se escribe en la celda."""
    if isinstance(valor, bool):
        return "Sí" if valor else "No"
    if isinstance(valor, (int, float)):
        return valor
    if isinstance(valor, (list, dict)):
        valor = ", ".join(map(str, valor)) if isinstance(valor, list) else json.dumps(valor, ensure_ascii=False)
    texto = str(valor or "").strip()[:LARGO_MAXIMO_CELDA]
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", texto):
        try:
            return date.fromisoformat(texto)
        except ValueError:
            return texto
    return texto


NO_VALIDOS_EN_HOJA = re.compile(r"[\[\]:*?/\\]")


def _nombre_de_hoja(nombre: str, usados: set[str], numero: int) -> str:
    """Excel: hasta 31 caracteres, sin []:*?/\\ y sin repetir."""
    base = NO_VALIDOS_EN_HOJA.sub(" ", nombre).strip()[:31] or f"Hoja {numero}"
    candidato, n = base, 2
    while candidato.lower() in usados:
        sufijo = f" ({n})"
        candidato, n = base[:31 - len(sufijo)] + sufijo, n + 1
    usados.add(candidato.lower())
    return candidato


def leer_planilla(respuesta: str) -> Planilla | None:
    """
    Saca la planilla del JSON de la IA. Tolera ```json ... ``` o texto alrededor.
    Si no hay ninguna hoja con columnas, devuelve None.
    """
    bloque = re.search(r"\{.*\}", respuesta or "", re.S)
    if not bloque:
        return None
    try:
        datos = json.loads(bloque.group(0))
    except ValueError:
        log.info("La IA no devolvió un JSON válido de planilla")
        return None
    if not isinstance(datos, dict) or not isinstance(datos.get("hojas"), list):
        return None

    hojas, usados = [], set()
    for numero, cruda in enumerate(datos["hojas"][:MAXIMO_HOJAS], start=1):
        if not isinstance(cruda, dict) or not isinstance(cruda.get("columnas"), list):
            continue
        columnas = [_texto(c, 100) for c in cruda["columnas"][:MAXIMO_COLUMNAS]]
        if not any(columnas):
            continue
        columnas = [c or f"Columna {i}" for i, c in enumerate(columnas, start=1)]
        filas = []
        for fila in (cruda.get("filas") or [])[:MAXIMO_FILAS]:
            if isinstance(fila, dict):              # a veces viene {"Columna": valor}
                fila = [fila.get(c, "") for c in columnas]
            if not isinstance(fila, list):
                continue
            # Exactamente una celda por columna: se completa o se recorta.
            fila = (fila + [""] * len(columnas))[:len(columnas)]
            filas.append([_celda(v) for v in fila])
        hojas.append(Hoja(_nombre_de_hoja(_texto(cruda.get("nombre"), 60), usados, numero), columnas, filas))

    if not hojas:
        return None
    titulo = _texto(datos.get("titulo"), LARGO_MAXIMO_TITULO) or hojas[0].nombre
    return Planilla(titulo, hojas, _texto(datos.get("nota"), 300))


# ---------- Armar el Excel ----------

ENCABEZADO_FUENTE = Font(bold=True, color="FFFFFF")
ENCABEZADO_FONDO = PatternFill("solid", fgColor="1F4E78")
PORCENTAJE = re.compile(r"(-?\d+(?:[.,]\d+)?)\s*%")


def _escribir(celda, valor) -> None:
    if isinstance(valor, str):
        porcentaje = PORCENTAJE.fullmatch(valor)
        if porcentaje:
            celda.value = float(porcentaje.group(1).replace(",", ".")) / 100
            celda.number_format = "0%" if float(porcentaje.group(1).replace(",", ".")).is_integer() else "0.0%"
            return
        celda.value = valor
        # openpyxl toma como fórmula todo lo que empieza con "=": lo forzamos a texto.
        if valor.startswith("="):
            celda.data_type = "s"
        if len(valor) > ANCHO_MAXIMO_COLUMNA:
            celda.alignment = Alignment(wrap_text=True, vertical="top")
        return
    celda.value = valor
    if isinstance(valor, date):
        celda.number_format = "DD/MM/YYYY"


def _largo_a_lo_ancho(valor) -> int:
    if isinstance(valor, date):
        return 10
    return len(str(valor)) if valor is not None else 0


def crear_xlsx(planilla: Planilla) -> bytes:
    libro = Workbook()
    libro.remove(libro.active)
    for hoja in planilla.hojas:
        ws = libro.create_sheet(hoja.nombre)
        ws.append(hoja.columnas)
        for celda in ws[1]:
            celda.font = ENCABEZADO_FUENTE
            celda.fill = ENCABEZADO_FONDO
            celda.alignment = Alignment(vertical="center", wrap_text=True)
        for numero_fila, fila in enumerate(hoja.filas, start=2):
            for numero_columna, valor in enumerate(fila, start=1):
                _escribir(ws.cell(row=numero_fila, column=numero_columna), valor)

        ws.freeze_panes = "A2"           # el encabezado queda fijo al bajar
        ultima = get_column_letter(len(hoja.columnas))
        ws.auto_filter.ref = f"A1:{ultima}{max(len(hoja.filas) + 1, 1)}"
        for numero_columna, titulo in enumerate(hoja.columnas, start=1):
            largos = [len(titulo)] + [_largo_a_lo_ancho(f[numero_columna - 1]) for f in hoja.filas]
            ws.column_dimensions[get_column_letter(numero_columna)].width = min(max(largos) + 3, ANCHO_MAXIMO_COLUMNA)

    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()


def nombre_de_archivo(titulo: str, hoy: date | None = None) -> str:
    """'Objetivos Q1 — Acomat' -> 'objetivos_q1_acomat_2026-12-03.xlsx'"""
    sin_tildes = unicodedata.normalize("NFKD", titulo).encode("ascii", "ignore").decode()
    base = re.sub(r"[^a-z0-9]+", "_", sin_tildes.lower()).strip("_")[:50] or "planilla"
    return f"{base}_{(hoy or date.today()).isoformat()}.xlsx"


# ---------- La última planilla de cada persona ----------

class RegistroPlanillas:
    """Solo en RAM y por unas horas, como la conversación y el último audio."""

    def __init__(self, horas: float = HORAS_RECORDAR, reloj=time.monotonic):
        self.segundos = horas * 3600
        self._reloj = reloj
        self._planillas: dict[str, tuple[float, Planilla]] = {}

    def guardar(self, numero: str, planilla: Planilla) -> None:
        self._planillas[numero] = (self._reloj(), planilla)

    def obtener(self, numero: str) -> Planilla | None:
        guardada = self._planillas.get(numero)
        if not guardada:
            return None
        if self._reloj() - guardada[0] > self.segundos:
            del self._planillas[numero]
            return None
        return guardada[1]


_registro = RegistroPlanillas()


def registro_planillas() -> RegistroPlanillas:
    return _registro


# ---------- El comando ----------

def armar_consulta(pedido: str, ultima_respuesta: str, anterior: Planilla | None) -> str:
    partes = [f"PEDIDO: {pedido or '(sin pedido: pasá a planilla la última respuesta del asistente)'}"]
    if anterior:
        partes.append(f"PLANILLA ANTERIOR:\n{anterior.a_json()[:CARACTERES_DE_CONTEXTO]}")
    if ultima_respuesta:
        partes.append(f"ÚLTIMA RESPUESTA DEL ASISTENTE:\n{ultima_respuesta[:CARACTERES_DE_CONTEXTO]}")
    return "\n\n".join(partes)


def texto_de_respuesta(planilla: Planilla) -> str:
    filas = sum(len(h.filas) for h in planilla.hojas)
    detalle = f"{filas} fila{'s' if filas != 1 else ''}"
    if len(planilla.hojas) > 1:
        detalle = f"{len(planilla.hojas)} hojas, {detalle}"
    lineas = [f"📊 *{planilla.titulo}* ({detalle})"]
    if planilla.nota:
        lineas.append(planilla.nota)
    lineas.append("\nPara cambiarla: /planilla agregale una columna de presupuesto (o lo que necesites)")
    return "\n".join(lineas)


async def responder_planilla(pedido: str, numero: str, ultima_respuesta: str,
                             proveedor: ProveedorIA, ficha: str = "") -> tuple[str, Adjunto | None]:
    """Devuelve (texto para WhatsApp, archivo .xlsx o None si no se pudo)."""
    registro = registro_planillas()
    anterior = registro.obtener(numero)
    if not pedido and not ultima_respuesta:
        return MENSAJE_USO, None

    instrucciones = INSTRUCCIONES
    if ficha:
        instrucciones += f"\n\nDatos de la consultora (contexto):\n{ficha}"
    respuesta = await proveedor.responder(armar_consulta(pedido, ultima_respuesta, anterior),
                                          con_fecha_de_hoy(instrucciones), busqueda_web=False)
    planilla = leer_planilla(respuesta.texto)
    if not planilla:
        return MENSAJE_NO_SALIO, None

    registro.guardar(numero, planilla)
    log.info("Planilla '%s': %d hojas, %d filas", planilla.titulo, len(planilla.hojas),
             sum(len(h.filas) for h in planilla.hojas))
    adjunto = Adjunto(nombre=nombre_de_archivo(planilla.titulo), contenido=crear_xlsx(planilla),
                      mime=MIME_XLSX, leyenda=f"📊 {planilla.titulo}")
    return texto_de_respuesta(planilla), adjunto
