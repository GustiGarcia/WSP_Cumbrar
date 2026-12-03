"""
Tests de los audios: parseo, descarga, transcripción y resumen.
Nada llama a Meta ni a OpenAI de verdad: todo se simula.
"""
import asyncio
import io
import json
from datetime import date, timedelta
from types import SimpleNamespace as Obj

import httpx
import openai
import pytest

import app.audio as audio
import app.whatsapp_client as wc
from app.config import Configuracion
from app.ia.base import RespuestaIA
from app.ia.transcripcion import (
    FormatoNoSoportado, Segmento, Transcripcion, extension_del_audio, transcribir, unir_por_hablante,
)
from app.meta_parser import MensajeEntrante, extraer_mensajes
from tests.ejemplos import payload_texto


# ---------- Parseo del webhook ----------

def payload_con(tipo, datos):
    payload = payload_texto(mensaje_id="wamid.AUDIO")
    msg = payload["entry"][0]["changes"][0]["value"]["messages"][0]
    del msg["text"]
    msg["type"] = tipo
    msg[tipo] = datos
    return payload


def test_nota_de_voz_se_reconoce_como_audio():
    m = extraer_mensajes(payload_con("audio", {"id": "MEDIA1", "mime_type": "audio/ogg; codecs=opus", "voice": True}))[0]
    assert (m.tipo, m.media_id, m.mime, m.texto) == ("audio", "MEDIA1", "audio/ogg; codecs=opus", "")


def test_archivo_de_audio_enviado_como_documento():
    m = extraer_mensajes(payload_con("document", {"id": "MEDIA2", "mime_type": "audio/mp4", "filename": "reunion.m4a"}))[0]
    assert (m.tipo, m.nombre_archivo) == ("audio", "reunion.m4a")


def test_documento_que_no_es_audio_no_se_toma_como_audio():
    # Un .zip no es audio ni PDF: se ignora. (El PDF se maneja aparte: ver test_pdf.py)
    assert extraer_mensajes(payload_con("document", {"id": "M3", "mime_type": "application/zip", "filename": "a.zip"})) == []


# ---------- Formato del archivo ----------

def test_extension_segun_tipo_o_nombre():
    assert extension_del_audio("audio/ogg; codecs=opus") == "ogg"
    assert extension_del_audio("audio/mpeg") == "mp3"
    assert extension_del_audio("audio/mp4") == "m4a"
    assert extension_del_audio("application/octet-stream", "grabacion.WAV") == "wav"
    assert extension_del_audio("", "nota.opus") == "ogg"


def test_formato_no_soportado():
    with pytest.raises(FormatoNoSoportado):
        extension_del_audio("audio/amr")


# ---------- Transcripción ----------

def segmento(hablante, texto, inicio=0.0):
    """Un segmento ya convertido (el que usan unir_por_hablante y los bloques)."""
    return Segmento(inicio=inicio, texto=texto, hablante=hablante)


def segmento_openai(hablante, texto, inicio=0.0):
    """Lo que devuelve la API de OpenAI, antes de convertirlo."""
    return Obj(speaker=hablante, text=texto, start=inicio)


def test_une_segmentos_seguidos_del_mismo_hablante():
    texto = unir_por_hablante([segmento("A", "Hola."), segmento("A", "Arrancamos."), segmento("B", "Dale."), segmento("A", " ")])
    assert texto == "Hablante A: Hola. Arrancamos.\nHablante B: Dale."


def cliente_falso(monkeypatch, resultados, pedidos):
    """Reemplaza AsyncOpenAI en el módulo de transcripción por uno que devuelve 'resultados' en orden."""
    pendientes = list(resultados)

    async def create(**kwargs):
        pedidos.append(kwargs)
        r = pendientes.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    monkeypatch.setattr("app.ia.transcripcion.AsyncOpenAI",
                        lambda api_key: Obj(audio=Obj(transcriptions=Obj(create=create))))


def error_400():
    pedido = httpx.Request("POST", "https://api.openai.com/v1/audio/transcriptions")
    return openai.BadRequestError("formato no compatible", response=httpx.Response(400, request=pedido),
                                  body={"error": {"message": "formato no compatible"}})


def test_transcribe_con_hablantes(monkeypatch):
    pedidos = []
    respuesta = Obj(segments=[segmento_openai("A", "Hola"), segmento_openai("B", "Chau")],
                    text="Hola Chau", duration=65.0)
    cliente_falso(monkeypatch, [respuesta], pedidos)

    t = asyncio.run(transcribir("k", "modelo-x", b"audio", "ogg"))

    assert (t.texto, t.con_hablantes, t.duracion_segundos, t.modelo) == (
        "Hablante A: Hola\nHablante B: Chau", True, 65.0, "modelo-x")
    assert t.texto_con_tiempos.startswith("[00:00] Hablante A: Hola")
    assert pedidos[0]["response_format"] == "diarized_json"
    assert pedidos[0]["chunking_strategy"] == "auto"
    assert pedidos[0]["file"] == ("audio.ogg", b"audio")


def test_si_el_modelo_no_separa_hablantes_pide_la_transcripcion_simple(monkeypatch):
    pedidos = []
    cliente_falso(monkeypatch, [error_400(), Obj(text="Texto simple")], pedidos)

    t = asyncio.run(transcribir("k", "gpt-transcribe", b"audio", "mp3"))

    assert (t.texto, t.con_hablantes) == ("Texto simple", False)
    assert "response_format" not in pedidos[1]


# ---------- Descarga desde Meta ----------

def config(**cambios):
    valores = dict(_env_file=None, whatsapp_token="t", whatsapp_phone_number_id="1", whatsapp_verify_token="v",
                   modo_respuesta="ia", proveedor_ia="openai", openai_api_key="k")
    valores.update(cambios)
    return Configuracion(**valores)


def meta_falsa(monkeypatch, tamanio=10):
    pedidos = []

    def responder(request):
        pedidos.append(str(request.url))
        if request.url.host == "graph.facebook.com":
            return httpx.Response(200, json={"url": "https://cdn.meta.test/archivo", "mime_type": "audio/ogg", "file_size": tamanio})
        return httpx.Response(200, content=b"x" * tamanio)

    real = httpx.AsyncClient
    monkeypatch.setattr(wc.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(responder), **kw))
    return pedidos


def test_descarga_en_dos_pasos(monkeypatch):
    pedidos = meta_falsa(monkeypatch, tamanio=10)
    contenido, mime = asyncio.run(wc.descargar_media(config(), "MEDIA1", tamanio_maximo=100))
    assert (contenido, mime) == (b"x" * 10, "audio/ogg")
    assert pedidos[0].endswith("/MEDIA1") and pedidos[1] == "https://cdn.meta.test/archivo"


def test_archivo_muy_grande_no_se_descarga(monkeypatch):
    pedidos = meta_falsa(monkeypatch, tamanio=500)
    with pytest.raises(wc.ErrorDescarga) as error:
        asyncio.run(wc.descargar_media(config(), "MEDIA1", tamanio_maximo=100))
    assert error.value.muy_grande
    assert len(pedidos) == 1  # no bajó el archivo


# ---------- Flujo completo: aviso + transcripción + resumen ----------

class ProveedorFalso:
    nombre = "falso"

    def __init__(self):
        self.recibido = None

    async def responder(self, pregunta, instrucciones, busqueda_web=True, historial=None, imagenes=None):
        self.recibido = (pregunta, busqueda_web)
        return RespuestaIA(texto="*Resumen de reunión*", pidio_busqueda=busqueda_web, busco_en_web=False)


def mensaje_audio(mime="audio/ogg; codecs=opus"):
    return MensajeEntrante(id="w", numero="549", nombre="", texto="", tipo="audio", media_id="M", mime=mime)


@pytest.fixture
def flujo(monkeypatch):
    """Simula descarga y transcripción; devuelve (avisos, proveedor)."""
    async def descargar(config, media_id, tamanio_maximo):
        return b"audio", "audio/ogg"

    async def transcribir_falso(api_key, modelo, datos, extension, terminos=None):
        return Transcripcion("Hablante A: soy Laura\nHablante B: soy Martín", True, 125.0,
                             texto_con_tiempos="[00:00] Hablante A: soy Laura\n[01:05] Hablante B: soy Martín",
                             modelo="modelo-x")

    monkeypatch.setattr(audio, "descargar_media", descargar)
    monkeypatch.setattr(audio, "transcribir", transcribir_falso)
    avisos, proveedor = [], ProveedorFalso()

    async def avisar(texto):
        avisos.append(texto)

    return avisos, proveedor, avisar


def responder(flujo, mensaje=None, **cambios):
    _, proveedor, avisar = flujo
    cambios.setdefault("extraer_tareas", False)  # las tareas se prueban aparte, con su propio proveedor
    return asyncio.run(audio.responder_audio(mensaje or mensaje_audio(), config(**cambios), lambda: proveedor, avisar))


def test_audio_avisa_transcribe_resume_y_adjunta_el_txt(flujo):
    avisos, proveedor, _ = flujo
    r = responder(flujo, audio_transcripcion="txt")

    assert avisos == [audio.MENSAJE_RECIBIDO]
    assert r.texto.startswith("🎙️ _Audio de 2 min_")
    assert "*Resumen de reunión*" in r.texto
    pregunta, busqueda_web = proveedor.recibido
    assert "Hablante A: soy Laura" in pregunta and "separada por hablante" in pregunta
    assert "[00:00]" not in pregunta                  # a la IA va sin tiempos (gasta menos)
    assert busqueda_web is False                      # la skill de reuniones no busca en la web

    adjunto = r.adjuntos[0]
    assert adjunto.mime == "text/plain" and adjunto.nombre.startswith("transcripcion_") and adjunto.nombre.endswith(".txt")
    contenido = adjunto.contenido.decode("utf-8-sig")
    assert "[01:05] Hablante B: soy Martín" in contenido
    assert "Duración: 2 min" in contenido


def test_transcripcion_pegada_en_el_mensaje(flujo):
    r = responder(flujo, audio_transcripcion="mensaje")
    assert "*Transcripción:*\n[00:00] Hablante A: soy Laura" in r.texto and r.adjuntos == []


def test_solo_el_resumen(flujo):
    r = responder(flujo, audio_transcripcion="no")
    assert "Transcripción" not in r.texto and r.adjuntos == []


def test_formato_no_soportado_responde_sin_descargar(flujo):
    avisos = flujo[0]
    r = responder(flujo, mensaje=mensaje_audio("audio/amr"))
    assert r.texto == audio.MENSAJE_FORMATO and r.adjuntos == [] and avisos == []


def test_sin_clave_de_openai_avisa(flujo):
    r = responder(flujo, proveedor_ia="gemini", gemini_api_key="g", openai_api_key="")
    assert r.texto == audio.MENSAJE_SIN_OPENAI


def test_en_modo_eco_no_transcribe(flujo):
    assert responder(flujo, modo_respuesta="eco").texto == audio.MENSAJE_SIN_MODO_IA


def test_archivo_de_transcripcion_con_encabezado():
    from datetime import datetime
    t = Transcripcion("Hola", True, 3720, texto_con_tiempos="[00:00] Hablante A: Hola", modelo="m")
    adjunto = audio.armar_archivo_transcripcion(t, ahora=datetime(2026, 11, 20, 18, 45))
    assert adjunto.nombre == "transcripcion_2026-11-20_1845.txt"
    contenido = adjunto.contenido.decode("utf-8-sig")
    assert contenido.startswith("Transcripción de reunión\nFecha: 20/11/2026 18:45\nDuración: 1 h 2 min")
    assert "[00:00] Hablante A: Hola" in contenido
    assert adjunto.contenido.startswith(b"\xef\xbb\xbf")   # marca UTF-8 para que se vean los acentos


def test_si_el_modelo_principal_no_existe_usa_el_de_respaldo(monkeypatch):
    usados = []

    async def transcribir_falso(api_key, modelo, datos, extension, terminos=None):
        usados.append(modelo)
        if modelo == "viejo":
            pedido = httpx.Request("POST", "https://api.openai.com/v1/audio/transcriptions")
            raise openai.NotFoundError("modelo dado de baja", response=httpx.Response(404, request=pedido), body=None)
        return Transcripcion("texto", False)

    monkeypatch.setattr(audio, "transcribir", transcribir_falso)
    t = asyncio.run(audio.transcribir_con_respaldo(
        config(transcripcion_modelo="viejo", transcripcion_modelo_respaldo="nuevo"), audio=b"a", extension="ogg"))
    assert usados == ["viejo", "nuevo"] and t.texto == "texto"


def test_duracion_legible():
    assert audio.duracion_legible(15.4) == "15 s"
    assert audio.duracion_legible(125) == "2 min"
    assert audio.duracion_legible(3720) == "1 h 2 min"


# ---------- Transcripción con tiempos ----------

def test_tiempos_al_principio_de_cada_intervencion():
    from app.ia.transcripcion import formato_tiempo
    segmentos = [segmento("A", "Hola.", 0.0), segmento("A", "Sigo.", 4.0), segmento("B", "Dale.", 75.2)]
    assert unir_por_hablante(segmentos, con_tiempos=True) == "[00:00] Hablante A: Hola. Sigo.\n[01:15] Hablante B: Dale."
    assert formato_tiempo(3725) == "1:02:05"


# ---------- Envío de documentos ----------

def test_sube_el_archivo_y_lo_manda_como_documento(monkeypatch):
    pedidos = []

    def responder_meta(request):
        pedidos.append(request)
        if request.url.path.endswith("/media"):
            return httpx.Response(200, json={"id": "MEDIA_TXT"})
        return httpx.Response(200, json={"messages": [{"id": "wamid.DOC"}]})

    real = httpx.AsyncClient
    monkeypatch.setattr(wc.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(responder_meta), **kw))
    wc.formatos_que_funcionaron.clear()

    ok = asyncio.run(wc.enviar_documento(config(), "5492613469521", b"hola", "transcripcion.txt", "text/plain", "Leyenda"))

    assert ok
    subida, envio = pedidos
    assert subida.url.path.endswith("/media") and b"transcripcion.txt" in subida.content
    cuerpo = json.loads(envio.content)
    assert cuerpo["type"] == "document"
    assert cuerpo["document"] == {"id": "MEDIA_TXT", "filename": "transcripcion.txt", "caption": "Leyenda"}
    assert cuerpo["to"] == "5492613469521"


# ---------- Tareas de la reunión y archivo de calendario ----------

EN_TRES_DIAS = (date.today() + timedelta(days=3)).isoformat()


class ProveedorConTareas:
    """Responde según para qué se lo llame: resumen, hablantes o tareas."""
    nombre = "falso"

    async def responder(self, pregunta, instrucciones, busqueda_web=True, historial=None, imagenes=None):
        if "tareas pendientes" in instrucciones:
            return RespuestaIA(texto='[{"titulo": "Mandar la propuesta", "responsable": "Martín",'
                                     f' "fecha": "{EN_TRES_DIAS}"}}]')
        if "nombres de las personas" in instrucciones:
            return RespuestaIA(texto="{}")
        return RespuestaIA(texto="*Resumen de reunión*")


def responder_con(flujo, proveedor, **cambios):
    _, _, avisar = flujo
    return asyncio.run(audio.responder_audio(mensaje_audio(), config(**cambios), lambda: proveedor, avisar))


def test_el_audio_suma_las_tareas_con_su_link_al_calendario(flujo):
    r = responder_con(flujo, ProveedorConTareas(), extraer_tareas=True, audio_transcripcion="docx")

    assert "*📅 Tareas detectadas*" in r.texto
    assert "1. Martín — Mandar la propuesta" in r.texto
    assert "https://calendar.google.com" in r.texto      # el link es lo que funciona en el teléfono

    # Por defecto no se adjunta el .ics: WhatsApp lo muestra como un texto.
    assert [a.nombre.endswith(".docx") for a in r.adjuntos] == [True]


def test_con_tareas_archivo_ics_se_adjunta_tambien_el_archivo(flujo):
    r = responder_con(flujo, ProveedorConTareas(), extraer_tareas=True,
                      audio_transcripcion="docx", tareas_archivo_ics=True)

    nombres = [a.nombre for a in r.adjuntos]
    assert nombres[0].startswith("acta_reunion_") and nombres[0].endswith(".docx")  # el acta va primero
    assert nombres[1].startswith("tareas_") and nombres[1].endswith(".ics")
    assert b"BEGIN:VCALENDAR" in r.adjuntos[1].contenido
    # Meta no acepta text/calendar al subir: el archivo se declara como texto (ver app/tareas.py).
    assert r.adjuntos[1].mime == "text/plain"


def test_las_tareas_tambien_van_en_el_acta_de_word(flujo):
    from docx import Document
    r = responder_con(flujo, ProveedorConTareas(), extraer_tareas=True, audio_transcripcion="docx")

    documento = Document(io.BytesIO(r.adjuntos[0].contenido))
    assert "Tareas" in [p.text for p in documento.paragraphs]
    filas = [[c.text for c in fila.cells] for fila in documento.tables[0].rows]
    assert filas[0] == ["Tarea", "Responsable", "Para cuándo"]
    assert filas[1][0] == "Mandar la propuesta" and filas[1][1] == "Martín"


def test_si_falla_la_extraccion_de_tareas_el_resumen_se_manda_igual(flujo):
    class ProveedorQueFallaEnTareas:
        nombre = "falso"

        async def responder(self, pregunta, instrucciones, busqueda_web=True, historial=None, imagenes=None):
            if "tareas pendientes" in instrucciones:
                raise RuntimeError("se agotó la cuota")
            return RespuestaIA(texto="*Resumen de reunión*")

    r = responder_con(flujo, ProveedorQueFallaEnTareas(), extraer_tareas=True, audio_transcripcion="no")
    assert "*Resumen de reunión*" in r.texto
    assert "Tareas detectadas" not in r.texto and r.adjuntos == []
