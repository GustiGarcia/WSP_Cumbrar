"""
Tests de /nombres: rehacer el acta del último audio con los nombres de cada hablante.
No se llama a la IA: /nombres solo reemplaza etiquetas y vuelve a armar el Word.
"""
import asyncio
import io
from datetime import date, datetime

import pytest
from docx import Document

import app.audio as audio
from app.config import Configuracion
from app.enrutador import buscar_por_comando, es_comando_libre
from app.ia.transcripcion import Transcripcion
from app.tareas import Tarea
from app.ultimo_audio import AudioReciente, RegistroAudios, registro_audios

ORIGINAL = Transcripcion(
    "Hablante A: Arrancamos.\nHablante B: Yo mando el informe.",
    True, 660.0,
    texto_con_tiempos="[00:00] Hablante A: Arrancamos.\n[00:05] Hablante B: Yo mando el informe.",
)
CONFIG = Configuracion(_env_file=None, whatsapp_token="t", whatsapp_phone_number_id="1", whatsapp_verify_token="v")


@pytest.fixture(autouse=True)
def registro_limpio():
    registro_audios.cache_clear()
    yield
    registro_audios.cache_clear()


def guardar_audio(nombres_ia=None, resumen="*Participantes:* Hablante A y Hablante B.",
                  tareas=None, numero="549"):
    registro_audios().guardar(numero, AudioReciente(
        transcripcion=ORIGINAL, resumen=resumen,
        tareas=tareas or [Tarea("Mandar el informe", "Hablante B", date(2026, 12, 4))],
        nombres=dict(nombres_ia or {}), nombres_ia=dict(nombres_ia or {}),
        fecha=datetime(2026, 12, 2, 16, 37),
    ))


def textos_del_acta(respuesta):
    acta = respuesta.adjuntos[0]
    return [p.text for p in Document(io.BytesIO(acta.contenido)).paragraphs]


# ---------- Leer lo que escribe la persona ----------

def test_lee_las_formas_habituales():
    assert audio.leer_asignaciones("A=Laura, B=Martín") == {"A": "Laura", "B": "Martín"}
    assert audio.leer_asignaciones("a: Laura; Hablante b = Martín Gómez") == {"A": "Laura", "B": "Martín Gómez"}
    assert audio.leer_asignaciones("A2=Sofía\nC=Juan") == {"A2": "Sofía", "C": "Juan"}


def test_lo_que_no_se_entiende_se_ignora():
    assert audio.leer_asignaciones("Laura y Martín") == {}
    assert audio.leer_asignaciones("") == {}


# ---------- El comando ----------

def test_nombres_es_un_comando_que_no_gasta_ia():
    eleccion = buscar_por_comando("/nombres A=Laura", {})
    assert eleccion.como == "nombres" and eleccion.consulta == "A=Laura"
    assert es_comando_libre("/nombres A=Laura")


def test_sin_asignaciones_explica_como_usarlo():
    guardar_audio()
    assert audio.rehacer_con_nombres("", "549", CONFIG).texto == audio.MENSAJE_NOMBRES_USO


def test_sin_audio_reciente_avisa():
    assert audio.rehacer_con_nombres("A=Laura", "549", CONFIG).texto == audio.MENSAJE_SIN_AUDIO


def test_cada_persona_tiene_su_propio_audio():
    guardar_audio(numero="549-otra")
    assert audio.rehacer_con_nombres("A=Laura", "549", CONFIG).texto == audio.MENSAJE_SIN_AUDIO


# ---------- Rehacer el acta ----------

def test_rehace_el_acta_con_los_nombres():
    guardar_audio()
    respuesta = audio.rehacer_con_nombres("A=Laura, B=Martín", "549", CONFIG)

    assert "A = Laura, B = Martín" in respuesta.texto
    assert len(respuesta.adjuntos) == 1 and respuesta.adjuntos[0].nombre.endswith(".docx")
    textos = textos_del_acta(respuesta)
    assert "[00:00] Laura: Arrancamos." in textos
    assert "[00:05] Martín: Yo mando el informe." in textos
    assert not any("Hablante" in t for t in textos)                    # ni en el resumen ni en las tareas
    assert any("Participantes: Laura y Martín." in t for t in textos)
    # Las tareas van en una tabla: el responsable también tiene que tener el nombre
    acta = Document(io.BytesIO(respuesta.adjuntos[0].contenido))
    filas = [[celda.text for celda in fila.cells] for tabla in acta.tables for fila in tabla.rows]
    assert ["Mandar el informe", "Martín", "vie 04/12"] in filas


def test_avisa_las_letras_que_no_estan_y_las_que_faltan():
    guardar_audio()
    respuesta = audio.rehacer_con_nombres("A=Laura, Z=Nadie", "549", CONFIG)
    assert "No encontré en la reunión: Z" in respuesta.texto
    assert "Siguen sin nombre: B" in respuesta.texto


def test_si_ninguna_letra_existe_no_rehace_nada():
    guardar_audio()
    respuesta = audio.rehacer_con_nombres("Z=Nadie", "549", CONFIG)
    assert respuesta.adjuntos == [] and "Los que hay son: A, B" in respuesta.texto


def test_un_segundo_nombres_suma_a_lo_anterior():
    guardar_audio()
    audio.rehacer_con_nombres("A=Laura", "549", CONFIG)
    respuesta = audio.rehacer_con_nombres("B=Martín", "549", CONFIG)
    textos = textos_del_acta(respuesta)
    assert "[00:00] Laura: Arrancamos." in textos and "[00:05] Martín: Yo mando el informe." in textos


def test_corrige_un_nombre_que_la_ia_puso_mal():
    # La IA dijo A=Laura, pero en realidad era Sofía
    guardar_audio(nombres_ia={"A": "Laura"}, resumen="*Participantes:* Laura y Hablante B.")
    respuesta = audio.rehacer_con_nombres("A=Sofía", "549", CONFIG)
    textos = textos_del_acta(respuesta)
    assert "[00:00] Sofía: Arrancamos." in textos
    assert any("Participantes: Sofía y Hablante B." in t for t in textos)
    assert not any("Laura" in t for t in textos)


# ---------- El audio se guarda al procesarlo ----------

def test_el_registro_olvida_los_audios_viejos():
    class Reloj:
        ahora = 0.0
        def __call__(self):
            return self.ahora

    reloj = Reloj()
    registro = RegistroAudios(horas=6, reloj=reloj)
    registro.guardar("549", AudioReciente(ORIGINAL, "resumen"))
    reloj.ahora = 5 * 3600
    assert registro.obtener("549") is not None
    reloj.ahora = 7 * 3600
    assert registro.obtener("549") is None


def test_procesar_un_audio_lo_deja_listo_para_nombres(monkeypatch):
    from app.ia.base import RespuestaIA
    from app.meta_parser import MensajeEntrante

    async def descargar(config, media_id, tamanio_maximo):
        return b"audio", "audio/ogg"

    async def transcribir_falso(api_key, modelo, datos, extension, terminos=None):
        return ORIGINAL

    class Proveedor:
        nombre = "falso"

        async def responder(self, pregunta, instrucciones, busqueda_web=True, historial=None, imagenes=None):
            return RespuestaIA(texto="{}" if "JSON" in instrucciones else "*Resumen de reunión*")

    async def avisar(texto):
        pass

    monkeypatch.setattr(audio, "descargar_media", descargar)
    monkeypatch.setattr(audio, "transcribir", transcribir_falso)
    config = Configuracion(_env_file=None, whatsapp_token="t", whatsapp_phone_number_id="1",
                           whatsapp_verify_token="v", modo_respuesta="ia", proveedor_ia="openai",
                           openai_api_key="k", extraer_tareas=False, archivo_glosario="")
    mensaje = MensajeEntrante(id="w", numero="549", nombre="", texto="", tipo="audio", media_id="M", mime="audio/ogg")

    respuesta = asyncio.run(audio.responder_audio(mensaje, config, lambda: Proveedor(), avisar))

    guardado = registro_audios().obtener("549")
    assert guardado is not None and guardado.transcripcion.texto == ORIGINAL.texto
    assert "/nombres A=Laura, B=Martín" in respuesta.texto      # le avisa cómo ponerle nombres
