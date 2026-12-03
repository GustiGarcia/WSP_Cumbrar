"""
Tests de lo que hace más legible y más precisa la transcripción:
    - juntar lo que dijo alguien cuando lo interrumpieron con una muletilla
    - el glosario de palabras propias (nombres de clientes, herramientas, jerga)
"""
import asyncio
import os
from types import SimpleNamespace as Obj

import httpx
import openai
import pytest

from app.glosario import (
    MAXIMO_TERMINOS, Glosario, aplicar_correcciones, correcciones_de, leer_correcciones,
    leer_terminos,
)
from app.ia.base import RespuestaIA
from app.ia.transcripcion import Segmento, fusionar_interrupciones, transcribir_segmentos, unir_por_hablante


@pytest.fixture(autouse=True)
def modelos_sin_glosario_vacio(monkeypatch):
    """Cada test arranca sin modelos marcados como que rechazan el glosario."""
    from app.ia import transcripcion
    monkeypatch.setattr(transcripcion, "MODELOS_SIN_GLOSARIO", set())


class ProveedorFalso:
    """Proveedor de IA de mentira: contesta un texto fijo y anota cómo lo llamaron."""
    nombre = "falso"

    def __init__(self, texto="{}", error=None):
        self.texto, self.error, self.llamadas = texto, error, []

    async def responder(self, pregunta, instrucciones, busqueda_web=True, historial=None, imagenes=None):
        self.llamadas.append({"pregunta": pregunta, "busqueda_web": busqueda_web})
        if self.error:
            raise self.error
        return RespuestaIA(texto=self.texto)


# ---------- Juntar lo que se dijo entre interrupciones ----------

def test_una_muletilla_no_corta_el_parrafo():
    # El caso real: D habla, C y A lo interrumpen, y lo de D quedaba en 5 pedazos
    segmentos = [
        Segmento(537.0, "Sí, está", "D"),
        Segmento(537.5, "un poquito más.", "C"),
        Segmento(538.0, "la parte", "D"),
        Segmento(538.5, "Bueno, bueno.", "A"),
        Segmento(539.0, "de control,", "D"),
    ]
    assert unir_por_hablante(fusionar_interrupciones(segmentos)) == (
        "Hablante D: Sí, está [Hablante C: un poquito más.] la parte [Hablante A: Bueno, bueno.] de control,"
    )


def test_un_cambio_de_tema_largo_sigue_siendo_otra_intervencion():
    largo = "No estoy de acuerdo, me parece que conviene esperar a la semana que viene."
    segmentos = [Segmento(0, "Yo decía", "A"), Segmento(1, largo, "B"), Segmento(2, "bueno", "A")]
    lineas = unir_por_hablante(fusionar_interrupciones(segmentos)).splitlines()
    assert len(lineas) == 3 and lineas[1] == f"Hablante B: {largo}"


def test_si_el_que_sigue_es_otro_no_se_fusiona():
    # B interrumpe pero después habla C: B no fue una muletilla dentro de A
    segmentos = [Segmento(0, "Yo decía", "A"), Segmento(1, "claro", "B"), Segmento(2, "Sigo yo", "C")]
    assert len(unir_por_hablante(fusionar_interrupciones(segmentos)).splitlines()) == 3


def test_sin_hablantes_no_se_toca_nada():
    segmentos = [Segmento(0, "hola", ""), Segmento(1, "sí", ""), Segmento(2, "chau", "")]
    assert fusionar_interrupciones(segmentos) == segmentos


def test_la_fusion_no_pierde_lo_que_se_dijo():
    segmentos = [Segmento(0, "uno", "A"), Segmento(1, "dos", "B"), Segmento(2, "tres", "A")]
    texto = unir_por_hablante(fusionar_interrupciones(segmentos))
    assert "uno" in texto and "dos" in texto and "tres" in texto


# ---------- Glosario ----------

def test_lee_los_terminos_sin_comentarios_ni_repetidos():
    lineas = ["# comentario", "", "ClickUp   # la herramienta", "Acomat", "clickup", "x" * 80]
    assert leer_terminos(lineas) == ["ClickUp", "Acomat"]


def test_corta_en_el_maximo():
    assert len(leer_terminos([f"termino{i}" for i in range(MAXIMO_TERMINOS + 20)])) == MAXIMO_TERMINOS


def test_sin_archivo_el_glosario_queda_vacio(tmp_path):
    assert Glosario(str(tmp_path / "no_existe.txt")).terminos() == []
    assert Glosario("").terminos() == []


def test_se_relee_cuando_cambia_el_archivo(tmp_path):
    archivo = tmp_path / "glosario.txt"
    archivo.write_text("Acomat\n", encoding="utf-8")
    glosario = Glosario(str(archivo))
    assert glosario.terminos() == ["Acomat"]

    archivo.write_text("Acomat\nFlorena\n", encoding="utf-8")
    fecha = os.path.getmtime(archivo) + 10      # en Windows dos escrituras seguidas pueden tener la misma fecha
    os.utime(archivo, (fecha, fecha))
    assert glosario.terminos() == ["Acomat", "Florena"]


def test_el_glosario_de_ejemplo_del_proyecto_carga():
    terminos = Glosario("data/glosario.example.txt").terminos()
    assert "ClickUp" in terminos and "DuE Consultora" in terminos


# ---------- El glosario llega a la API ----------

def cliente_falso(monkeypatch, resultados, pedidos):
    pendientes = list(resultados)

    async def create(**kwargs):
        pedidos.append(kwargs)
        resultado = pendientes.pop(0)
        if isinstance(resultado, Exception):
            raise resultado
        return resultado

    monkeypatch.setattr("app.ia.transcripcion.AsyncOpenAI",
                        lambda api_key: Obj(audio=Obj(transcriptions=Obj(create=create))))


def respuesta(texto="Hola"):
    return Obj(segments=[Obj(speaker="A", text=texto, start=0.0)], text=texto, duration=10.0)


def error_400():
    pedido = httpx.Request("POST", "https://api.openai.com/v1/audio/transcriptions")
    return openai.BadRequestError("no soportado", response=httpx.Response(400, request=pedido),
                                  body={"error": {"message": "no soportado"}})


def test_los_terminos_viajan_en_el_pedido(monkeypatch):
    pedidos = []
    cliente_falso(monkeypatch, [respuesta()], pedidos)

    asyncio.run(transcribir_segmentos("k", "modelo-x", b"audio", "ogg", ["ClickUp", "Acomat"]))

    assert pedidos[0]["keywords"] == ["ClickUp", "Acomat"]
    assert pedidos[0]["response_format"] == "diarized_json"


def test_sin_terminos_no_se_manda_el_parametro(monkeypatch):
    pedidos = []
    cliente_falso(monkeypatch, [respuesta()], pedidos)
    asyncio.run(transcribir_segmentos("k", "modelo-x", b"audio", "ogg"))
    assert "keywords" not in pedidos[0]


def test_si_el_modelo_no_acepta_el_glosario_se_transcribe_sin_el(monkeypatch):
    pedidos = []
    cliente_falso(monkeypatch, [error_400(), respuesta("Hola igual")], pedidos)

    segmentos, _ = asyncio.run(transcribir_segmentos("k", "m", b"audio", "ogg", ["ClickUp"]))

    assert segmentos[0].texto == "Hola igual"
    assert "keywords" in pedidos[0] and "keywords" not in pedidos[1]
    assert pedidos[1]["response_format"] == "diarized_json"   # no se perdió la separación de voces


def test_si_tampoco_anda_con_hablantes_se_usa_la_simple(monkeypatch):
    pedidos = []
    cliente_falso(monkeypatch, [error_400(), error_400(), Obj(text="simple", duration=5.0)], pedidos)

    segmentos, duracion = asyncio.run(transcribir_segmentos("k", "m", b"audio", "ogg", ["ClickUp"]))

    assert segmentos[0].texto == "simple" and duracion == 5.0
    assert "response_format" not in pedidos[2]


# ---------- Corregir los términos después de transcribir ----------

def test_lee_el_mapa_de_correcciones():
    assert leer_correcciones('{"clip-up": "ClickUp", "a Comat": "Acomat"}') == {
        "clip-up": "ClickUp", "a Comat": "Acomat"}


def test_descarta_correcciones_que_no_sirven():
    sucio = '{"ClickUp": "ClickUp", "": "Acomat", "x": "", "bien": "' + "y" * 80 + '"}'
    assert leer_correcciones(sucio) == {}


def test_acepta_corregir_solo_las_mayusculas():
    # La mitad de los errores con nombres propios son de mayúsculas
    assert leer_correcciones('{"acomat": "Acomat"}') == {"acomat": "Acomat"}


def test_respuesta_rota_no_corrige_nada():
    assert leer_correcciones("no encontré nada") == {} and leer_correcciones("{roto") == {}


def test_aplica_las_correcciones_sin_romper_otras_palabras():
    texto = "Cargalo en clip-up y avisale a Akomat. El clipupero no se toca."
    corregido, cambios = aplicar_correcciones(texto, {"clip-up": "ClickUp", "Akomat": "Acomat"})
    assert corregido == "Cargalo en ClickUp y avisale a Acomat. El clipupero no se toca."
    assert cambios == 2


def test_la_correccion_no_distingue_mayusculas():
    corregido, cambios = aplicar_correcciones("Clip-Up y clip-up", {"clip-up": "ClickUp"})
    assert corregido == "ClickUp y ClickUp" and cambios == 2


def test_sin_terminos_no_se_consulta_a_la_ia():
    proveedor = ProveedorFalso('{"a": "b"}')
    assert asyncio.run(correcciones_de(proveedor, "texto", [])) == {}
    assert proveedor.llamadas == []


def test_pide_las_correcciones_sin_busqueda_web():
    proveedor = ProveedorFalso('{"clip-up": "ClickUp"}')
    correcciones = asyncio.run(correcciones_de(proveedor, "cargalo en clip-up", ["ClickUp"]))
    assert correcciones == {"clip-up": "ClickUp"}
    assert proveedor.llamadas[0]["busqueda_web"] is False
    assert "ClickUp" in proveedor.llamadas[0]["pregunta"]


# ---------- Dentro del flujo del audio ----------

def test_el_flujo_corrige_la_transcripcion(tmp_path, monkeypatch):
    import app.audio as audio
    from app.config import Configuracion
    from app.ia.transcripcion import Transcripcion

    archivo = tmp_path / "glosario.txt"
    archivo.write_text("ClickUp\n", encoding="utf-8")
    audio.obtener_glosario.cache_clear()

    config = Configuracion(_env_file=None, whatsapp_token="t", whatsapp_phone_number_id="1",
                           whatsapp_verify_token="v", archivo_glosario=str(archivo))
    t = Transcripcion("Cargalo en clip-up.", True, 60.0, texto_con_tiempos="[00:01] Cargalo en clip-up.")

    nueva = asyncio.run(audio.corregir_con_glosario(ProveedorFalso('{"clip-up": "ClickUp"}'), t, config))

    assert nueva.texto == "Cargalo en ClickUp."
    assert nueva.texto_con_tiempos == "[00:01] Cargalo en ClickUp."
    audio.obtener_glosario.cache_clear()


def test_si_la_correccion_falla_la_transcripcion_queda_igual(tmp_path):
    import app.audio as audio
    from app.config import Configuracion
    from app.ia.transcripcion import Transcripcion

    archivo = tmp_path / "glosario.txt"
    archivo.write_text("ClickUp\n", encoding="utf-8")
    audio.obtener_glosario.cache_clear()

    config = Configuracion(_env_file=None, whatsapp_token="t", whatsapp_phone_number_id="1",
                           whatsapp_verify_token="v", archivo_glosario=str(archivo))
    t = Transcripcion("Cargalo en clip-up.", True, 60.0)

    nueva = asyncio.run(audio.corregir_con_glosario(
        ProveedorFalso(error=RuntimeError("se cayó la IA")), t, config))

    assert nueva is t
    audio.obtener_glosario.cache_clear()


def test_si_el_modelo_rechazo_el_glosario_no_se_lo_vuelve_a_mandar(monkeypatch):
    pedidos = []
    cliente_falso(monkeypatch, [error_400(), respuesta("uno"), respuesta("dos")], pedidos)

    asyncio.run(transcribir_segmentos("k", "m", b"audio", "ogg", ["ClickUp"]))
    asyncio.run(transcribir_segmentos("k", "m", b"audio", "ogg", ["ClickUp"]))

    # 1er audio: intento con glosario (rechazado) + sin glosario. 2do audio: directo sin glosario.
    assert len(pedidos) == 3
    assert "keywords" not in pedidos[2]
