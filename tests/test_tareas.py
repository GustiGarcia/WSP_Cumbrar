"""
Tests de las tareas de la reunión: leer el JSON de la IA y armar el archivo .ics.
No se llama a ninguna IA de verdad: se le pasa la respuesta ya escrita.
"""
import asyncio
from datetime import date, datetime, timezone

from app.ia.base import RespuestaIA
from app.tareas import (
    Tarea, crear_ics, enlace_calendario, extraer_tareas, fecha_legible, instrucciones_para,
    leer_tareas, texto_tareas,
)

HOY = date(2026, 11, 20)      # un viernes
AHORA = datetime(2026, 11, 20, 15, 30, tzinfo=timezone.utc)


# ---------- Leer la respuesta de la IA ----------

def test_lee_una_tarea_completa():
    tareas = leer_tareas(
        '[{"titulo": "Mandar la propuesta", "responsable": "Martín", "fecha": "2026-11-28", "hora": "15:00"}]',
        HOY,
    )
    assert tareas == [Tarea("Mandar la propuesta", "Martín", date(2026, 11, 28), "15:00")]


def test_lee_tarea_sin_responsable_ni_fecha():
    tareas = leer_tareas('[{"titulo": "Revisar el presupuesto", "responsable": null, "fecha": null}]', HOY)
    assert tareas == [Tarea("Revisar el presupuesto", "", None, "")]


def test_no_mencionado_cuenta_como_vacio():
    tareas = leer_tareas('[{"titulo": "Llamar", "responsable": "No mencionado", "fecha": "No mencionado"}]', HOY)
    assert (tareas[0].responsable, tareas[0].fecha) == ("", None)


def test_tolera_json_envuelto_en_markdown():
    respuesta = 'Acá van:\n```json\n[{"titulo": "Cerrar el contrato"}]\n```\nEso es todo.'
    assert leer_tareas(respuesta, HOY)[0].titulo == "Cerrar el contrato"


def test_respuesta_sin_json_o_vacia_no_rompe():
    assert leer_tareas("No encontré tareas.", HOY) == []
    assert leer_tareas("", HOY) == []
    assert leer_tareas("[]", HOY) == []


def test_json_roto_no_rompe():
    assert leer_tareas('[{"titulo": "Algo",}]', HOY) == []


def test_tarea_sin_titulo_se_descarta():
    tareas = leer_tareas('[{"titulo": "", "responsable": "Ana"}, {"titulo": "Válida"}]', HOY)
    assert [t.titulo for t in tareas] == ["Válida"]


def test_fecha_disparatada_se_descarta():
    # Un año mal puesto por la IA: la tarea queda sin fecha en vez de irse a 2099.
    tareas = leer_tareas('[{"titulo": "X", "fecha": "2099-01-01"}, {"titulo": "Y", "fecha": "el viernes"}]', HOY)
    assert [t.fecha for t in tareas] == [None, None]


def test_hora_suelta_o_invalida():
    tareas = leer_tareas(
        '[{"titulo": "A", "fecha": "2026-11-24", "hora": "9"},'
        ' {"titulo": "B", "fecha": "2026-11-24", "hora": "99:99"}]', HOY)
    assert [t.hora for t in tareas] == ["09:00", ""]


def test_las_instrucciones_le_dicen_que_dia_es_hoy():
    # Sin esto la IA no puede resolver "el viernes" ni "la semana que viene".
    assert "viernes 20/11/2026" in instrucciones_para(HOY)


def test_extraer_tareas_usa_la_ia_sin_busqueda_web():
    llamadas = {}

    class ProveedorFalso:
        nombre = "falso"

        async def responder(self, pregunta, instrucciones, busqueda_web=True, historial=None, imagenes=None):
            llamadas.update(busqueda_web=busqueda_web, instrucciones=instrucciones)
            return RespuestaIA(texto='[{"titulo": "Mandar el acta", "fecha": "2026-11-24"}]')

    tareas = asyncio.run(extraer_tareas(ProveedorFalso(), "transcripción...", HOY))
    assert tareas[0].titulo == "Mandar el acta"
    assert llamadas["busqueda_web"] is False          # no hace falta buscar en Google
    assert "viernes 20/11/2026" in llamadas["instrucciones"]


# ---------- El mensaje de WhatsApp ----------

def test_fecha_legible():
    assert fecha_legible(None) == "sin fecha"
    assert fecha_legible(date(2026, 11, 24)) == "mar 24/11"
    assert fecha_legible(date(2026, 11, 24), "15:00") == "mar 24/11 15:00"


def test_texto_tareas_numera_y_pone_un_link_por_cada_una_con_fecha():
    texto = texto_tareas([
        Tarea("Mandar la propuesta", "Martín", date(2026, 11, 28)),
        Tarea("Revisar el presupuesto"),
    ])
    assert "1. Martín — Mandar la propuesta — _sáb 28/11_" in texto
    assert "2. Revisar el presupuesto — _sin fecha_" in texto
    # Un solo link: la tarea sin fecha no se puede agendar.
    assert texto.count("https://calendar.google.com") == 1


def test_el_link_abre_google_calendar_con_el_evento_cargado():
    # Formato de Google: dates=inicio/fin, con la barra sin codificar.
    enlace = enlace_calendario(Tarea("Mandar la propuesta", "Martín", date(2026, 11, 28)))
    assert enlace.startswith("https://calendar.google.com/calendar/render?action=TEMPLATE")
    assert "text=Mandar+la+propuesta" in enlace
    assert "dates=20261128/20261129" in enlace          # evento de todo el día
    assert "ctz=America/Argentina/Buenos_Aires" in enlace
    assert "Mart%C3%ADn" in enlace                      # el responsable, en los detalles


def test_el_link_de_una_tarea_con_hora_dura_una_hora():
    enlace = enlace_calendario(Tarea("Llamar al proveedor", "", date(2026, 11, 24), "15:00"))
    assert "dates=20261124T150000/20261124T160000" in enlace


def test_una_tarea_sin_fecha_no_tiene_link():
    assert enlace_calendario(Tarea("Pensar el nombre")) == ""


def test_se_pueden_pedir_las_tareas_sin_links():
    texto = texto_tareas([Tarea("Mandar la propuesta", "Martín", date(2026, 11, 28))], con_enlaces=False)
    assert "Mandar la propuesta" in texto and "calendar.google.com" not in texto


def test_sin_tareas_no_hay_bloque():
    assert texto_tareas([]) == ""


def test_si_ninguna_tiene_fecha_se_avisa():
    texto = texto_tareas([Tarea("Pensar el nombre")])
    assert "no hay nada para agendar" in texto and "calendar.google.com" not in texto


# ---------- El archivo .ics ----------

def test_ics_con_un_evento_de_todo_el_dia():
    ics = crear_ics([Tarea("Mandar la propuesta", "Martín", date(2026, 11, 28))], AHORA).decode("utf-8")
    assert ics.startswith("BEGIN:VCALENDAR\r\n")
    assert ics.endswith("END:VCALENDAR\r\n")
    assert "SUMMARY:Mandar la propuesta" in ics
    assert "DTSTART;VALUE=DATE:20261128" in ics
    assert "DTEND;VALUE=DATE:20261129" in ics          # el día siguiente, como pide el formato
    assert "DTSTAMP:20261120T153000Z" in ics           # en UTC
    assert "Responsable: Martín" in ics


def test_ics_con_hora_dura_una_hora():
    ics = crear_ics([Tarea("Llamar al proveedor", "", date(2026, 11, 24), "15:00")], AHORA).decode("utf-8")
    assert "DTSTART:20261124T150000" in ics
    assert "DTEND:20261124T160000" in ics


def test_las_tareas_sin_fecha_no_van_al_calendario():
    tareas = [Tarea("Con fecha", "", date(2026, 11, 24)), Tarea("Sin fecha")]
    ics = crear_ics(tareas, AHORA).decode("utf-8")
    assert ics.count("BEGIN:VEVENT") == 1
    assert "Sin fecha" not in ics


def test_sin_tareas_con_fecha_no_se_arma_archivo():
    assert crear_ics([Tarea("Sin fecha")], AHORA) == b""
    assert crear_ics([], AHORA) == b""


def test_se_escapan_las_comas_y_los_punto_y_coma():
    # En iCalendar la coma y el punto y coma separan campos: van con barra adelante.
    ics = crear_ics([Tarea("Revisar precios, costos; y margen", "", date(2026, 11, 24))], AHORA).decode("utf-8")
    assert "SUMMARY:Revisar precios\\, costos\\; y margen" in ics


def test_las_lineas_largas_se_cortan_en_75_bytes():
    titulo = "Mandar la propuesta revisada al cliente con el detalle de costos y el cronograma completo"
    ics = crear_ics([Tarea(titulo, "", date(2026, 11, 24))], AHORA)
    for linea in ics.split(b"\r\n"):
        assert len(linea) <= 75
    # Al desplegarla (quitar el corte) tiene que volver a quedar el título entero.
    assert titulo in ics.decode("utf-8").replace("\r\n ", "")
