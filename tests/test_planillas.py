"""
Tests de /planilla: la IA devuelve los datos en JSON y el bot arma el Excel.
"""
import asyncio
import io
import json
from datetime import date, datetime

import pytest
from openpyxl import load_workbook

import app.planillas as planillas
from app.config import Configuracion
from app.enrutador import buscar_por_comando, es_comando_libre
from app.ia.base import RespuestaIA

JSON_OBJETIVOS = json.dumps({
    "titulo": "Objetivos Q1 — Acomat",
    "nota": "Las metas son de ejemplo.",
    "hojas": [{
        "nombre": "Objetivos",
        "columnas": ["Objetivo", "Indicador", "Meta", "Avance", "Fecha límite"],
        "filas": [
            ["Más seguidores", "Seguidores IG", 1500, "15%", "2027-03-31"],
            ["Más consultas", "Formularios", 40, "0%", "2027-03-31"],
        ],
    }],
}, ensure_ascii=False)


@pytest.fixture(autouse=True)
def registro_limpio(monkeypatch):
    monkeypatch.setattr(planillas, "_registro", planillas.RegistroPlanillas())


class ProveedorFalso:
    nombre = "falso"

    def __init__(self, texto=JSON_OBJETIVOS):
        self.texto = texto
        self.consultas = []

    async def responder(self, pregunta, instrucciones, busqueda_web=True, historial=None, imagenes=None):
        self.consultas.append((pregunta, instrucciones, busqueda_web))
        return RespuestaIA(texto=self.texto)


def abrir(contenido: bytes):
    return load_workbook(io.BytesIO(contenido))


# ---------- Leer el JSON ----------

def test_lee_el_json_aunque_venga_con_texto_alrededor():
    planilla = planillas.leer_planilla("Acá va:\n```json\n" + JSON_OBJETIVOS + "\n```")
    assert planilla.titulo == "Objetivos Q1 — Acomat"
    hoja = planilla.hojas[0]
    assert hoja.columnas[2] == "Meta"
    assert hoja.filas[0][2] == 1500 and hoja.filas[0][4] == date(2027, 3, 31)


def test_sin_json_valido_devuelve_none():
    assert planillas.leer_planilla("no sé") is None
    assert planillas.leer_planilla('{"hojas": "no"}') is None
    assert planillas.leer_planilla('{"hojas": [{"nombre": "x", "columnas": []}]}') is None


def test_completa_o_recorta_las_filas_y_acepta_diccionarios():
    planilla = planillas.leer_planilla(json.dumps({"hojas": [{
        "nombre": "T", "columnas": ["A", "B"],
        "filas": [["1"], ["1", "2", "3"], {"B": "solo b"}, "basura"],
    }]}))
    assert planilla.hojas[0].filas == [["1", ""], ["1", "2"], ["", "solo b"]]


def test_respeta_los_limites():
    columnas = [f"C{i}" for i in range(40)]
    datos = {"hojas": [{"nombre": "x", "columnas": columnas, "filas": [[1] * 40] * 900}] * 8}
    planilla = planillas.leer_planilla(json.dumps(datos))
    assert len(planilla.hojas) == planillas.MAXIMO_HOJAS
    assert len(planilla.hojas[0].columnas) == planillas.MAXIMO_COLUMNAS
    assert len(planilla.hojas[0].filas) == planillas.MAXIMO_FILAS


def test_nombres_de_hoja_validos_y_sin_repetir():
    datos = {"hojas": [{"nombre": "Plan: enero/febrero " + "x" * 40, "columnas": ["A"]},
                       {"nombre": "Plan: enero/febrero " + "x" * 40, "columnas": ["A"]},
                       {"nombre": "", "columnas": ["A"]}]}
    nombres = [h.nombre for h in planillas.leer_planilla(json.dumps(datos)).hojas]
    assert all(len(n) <= 31 and ":" not in n and "/" not in n for n in nombres)
    assert len(set(nombres)) == 3 and nombres[2] == "Hoja 3"


# ---------- El Excel ----------

def test_arma_el_excel_con_formato():
    libro = abrir(planillas.crear_xlsx(planillas.leer_planilla(JSON_OBJETIVOS)))
    ws = libro["Objetivos"]
    assert [c.value for c in ws[1]] == ["Objetivo", "Indicador", "Meta", "Avance", "Fecha límite"]
    assert ws["A1"].font.bold
    assert ws.freeze_panes == "A2"
    assert ws.auto_filter.ref == "A1:E3"
    assert ws["C2"].value == 1500                                   # número, no texto
    assert ws["D2"].value == 0.15 and ws["D2"].number_format == "0%"
    assert isinstance(ws["E2"].value, datetime) and ws["E2"].number_format == "DD/MM/YYYY"


def test_no_escribe_formulas():
    planilla = planillas.leer_planilla(json.dumps({"hojas": [{"nombre": "x", "columnas": ["A"],
                                                              "filas": [["=HYPERLINK(\"http://malo\")"]]}]}))
    ws = abrir(planillas.crear_xlsx(planilla))["x"]
    assert ws["A2"].data_type == "s"


def test_nombre_de_archivo():
    assert planillas.nombre_de_archivo("Objetivos Q1 — Acomat", date(2026, 12, 3)) == "objetivos_q1_acomat_2026-12-03.xlsx"
    assert planillas.nombre_de_archivo("¿?", date(2026, 12, 3)) == "planilla_2026-12-03.xlsx"


# ---------- El comando ----------

def test_planilla_es_un_comando_que_usa_ia():
    eleccion = buscar_por_comando("/excel plan de contenidos", {})
    assert eleccion.como == "planilla" and eleccion.consulta == "plan de contenidos"
    assert not es_comando_libre("/planilla algo")         # cuenta para el tope diario


def test_sin_pedido_ni_respuesta_anterior_explica_como_usarlo():
    proveedor = ProveedorFalso()
    texto, archivo = asyncio.run(planillas.responder_planilla("", "549", "", proveedor))
    assert texto == planillas.MENSAJE_USO and archivo is None and proveedor.consultas == []


def test_arma_la_planilla_y_la_manda():
    proveedor = ProveedorFalso()
    texto, archivo = asyncio.run(planillas.responder_planilla("objetivos Acomat", "549", "", proveedor))
    assert "Objetivos Q1 — Acomat" in texto and "2 filas" in texto
    assert archivo.nombre.endswith(".xlsx") and archivo.mime == planillas.MIME_XLSX
    assert abrir(archivo.contenido)["Objetivos"]["A2"].value == "Más seguidores"
    pregunta, instrucciones, busqueda_web = proveedor.consultas[0]
    assert busqueda_web is False and "JSON" in instrucciones


def test_sin_pedido_usa_la_ultima_respuesta():
    proveedor = ProveedorFalso()
    asyncio.run(planillas.responder_planilla("", "549", "1. Post lunes\n2. Reel jueves", proveedor))
    pregunta = proveedor.consultas[0][0]
    assert "ÚLTIMA RESPUESTA DEL ASISTENTE" in pregunta and "Reel jueves" in pregunta


def test_un_segundo_pedido_recibe_la_planilla_anterior():
    proveedor = ProveedorFalso()
    asyncio.run(planillas.responder_planilla("objetivos", "549", "", proveedor))
    asyncio.run(planillas.responder_planilla("agregale presupuesto", "549", "", proveedor))
    assert "PLANILLA ANTERIOR" in proveedor.consultas[1][0] and "Más seguidores" in proveedor.consultas[1][0]
    # Otra persona no ve esa planilla
    asyncio.run(planillas.responder_planilla("algo", "otro", "", proveedor))
    assert "PLANILLA ANTERIOR" not in proveedor.consultas[2][0]


def test_si_la_ia_no_devuelve_json_avisa():
    texto, archivo = asyncio.run(planillas.responder_planilla("x", "549", "", ProveedorFalso("perdón, no puedo")))
    assert texto == planillas.MENSAJE_NO_SALIO and archivo is None


def test_el_procesador_manda_el_excel_y_anota_el_consumo(monkeypatch):
    from app import procesador
    config = Configuracion(_env_file=None, whatsapp_token="t", whatsapp_phone_number_id="1",
                           whatsapp_verify_token="v", modo_respuesta="ia", proveedor_ia="openai",
                           openai_api_key="k", archivo_ficha="")
    respuesta = asyncio.run(procesador.generar_respuesta_ia("/planilla objetivos", config, "549-proc",
                                                            proveedor=ProveedorFalso()))
    assert len(respuesta.adjuntos) == 1 and respuesta.adjuntos[0].nombre.endswith(".xlsx")
    assert respuesta.consumo.skill == "planilla"
