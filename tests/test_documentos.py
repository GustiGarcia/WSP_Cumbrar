"""Tests del acta de reunión en Word (.docx)."""
import asyncio
import io
from datetime import datetime

from docx import Document

from app.documentos import MIME_DOCX, agregar_texto_con_formato, crear_acta_docx
from app.ia.transcripcion import Transcripcion

RESUMEN = "\n".join([
    "*Resumen de reunión*",
    "*Participantes:* Laura y Martín.",
    "*Tareas:*",
    "- Enviar la propuesta — Martín — viernes",
    "_Nota en cursiva_",
])
TRANSCRIPCION = Transcripcion(
    "Hablante A: Hola", True, 75.0,
    texto_con_tiempos="[00:00] Hablante A: Hola, soy Laura.\n[01:05] Hablante B: Soy Martín.",
)


def abrir(contenido: bytes):
    return Document(io.BytesIO(contenido))


def test_el_acta_tiene_titulo_resumen_y_transcripcion():
    doc = abrir(crear_acta_docx(RESUMEN, TRANSCRIPCION, datetime(2026, 11, 20, 18, 45), "1 min"))
    textos = [p.text for p in doc.paragraphs]

    assert textos[0] == "Acta de reunión"
    assert "Fecha: 20/11/2026 18:45    Duración: 1 min" in textos
    assert "Resumen" in textos and "Transcripción completa" in textos
    assert "Resumen de reunión" not in textos            # no repite el título
    assert "Tareas" in textos                            # "*Tareas:*" pasa a subtítulo
    assert "[00:00] Hablante A: Hola, soy Laura." in textos


def test_formato_de_whatsapp_pasa_a_word():
    doc = abrir(crear_acta_docx(RESUMEN, TRANSCRIPCION))
    participantes = next(p for p in doc.paragraphs if p.text.startswith("Participantes:"))
    assert participantes.runs[0].bold and participantes.runs[0].text == "Participantes:"
    viñeta = next(p for p in doc.paragraphs if p.text.startswith("Enviar la propuesta"))
    assert viñeta.style.name == "List Bullet"
    cursiva = next(p for p in doc.paragraphs if p.text == "Nota en cursiva")
    assert cursiva.runs[0].italic


def test_en_la_transcripcion_el_hablante_va_en_negrita():
    doc = abrir(crear_acta_docx(RESUMEN, TRANSCRIPCION))
    linea = next(p for p in doc.paragraphs if p.text.startswith("[01:05]"))
    tiempo, hablante, dicho = linea.runs
    assert hablante.text == "Hablante B: " and hablante.bold
    assert dicho.text == "Soy Martín." and not dicho.bold


def test_texto_sin_formato_queda_igual():
    doc = Document()
    p = doc.add_paragraph()
    agregar_texto_con_formato(p, "Texto común con 3*4 = 12")
    assert p.text == "Texto común con 3*4 = 12"


def test_el_flujo_de_audio_adjunta_el_word_por_defecto(monkeypatch):
    import app.audio as audio
    from app.config import Configuracion
    from app.ia.base import RespuestaIA
    from app.meta_parser import MensajeEntrante

    async def descargar(config, media_id, tamanio_maximo):
        return b"audio", "audio/ogg"

    async def transcribir_falso(api_key, modelo, datos, extension, terminos=None):
        return TRANSCRIPCION

    class Proveedor:
        nombre = "falso"

        async def responder(self, pregunta, instrucciones, busqueda_web=True, historial=None, imagenes=None):
            return RespuestaIA(texto=RESUMEN, pidio_busqueda=False, busco_en_web=False)

    async def avisar(texto):
        pass

    monkeypatch.setattr(audio, "descargar_media", descargar)
    monkeypatch.setattr(audio, "transcribir", transcribir_falso)
    config = Configuracion(_env_file=None, whatsapp_token="t", whatsapp_phone_number_id="1",
                           whatsapp_verify_token="v", modo_respuesta="ia", proveedor_ia="openai", openai_api_key="k")
    mensaje = MensajeEntrante(id="w", numero="549", nombre="", texto="", tipo="audio", media_id="M", mime="audio/ogg")

    r = asyncio.run(audio.responder_audio(mensaje, config, lambda: Proveedor(), avisar))

    assert r.adjuntos[0].mime == MIME_DOCX
    assert r.adjuntos[0].nombre.startswith("acta_reunion_") and r.adjuntos[0].nombre.endswith(".docx")
    assert "Acta de reunión" in [p.text for p in abrir(r.adjuntos[0].contenido).paragraphs]


def test_la_transcripcion_con_nombres_reales_mantiene_el_formato():
    t = Transcripcion("Laura: Hola", True, 75.0, texto_con_tiempos="[01:05] Laura: Hola, arrancamos.",
                      hablantes_con_nombre=True)
    doc = abrir(crear_acta_docx(RESUMEN, t))
    linea = next(p for p in doc.paragraphs if p.text.startswith("[01:05]"))
    tiempo, hablante, dicho = linea.runs
    assert hablante.text == "Laura: " and hablante.bold and dicho.text == "Hola, arrancamos."
    # Con los nombres puestos no va la nota de "aparecen como A, B, C..."
    assert not any("aparecen como A, B" in p.text for p in doc.paragraphs)


def test_una_frase_con_coma_no_se_toma_como_hablante():
    t = Transcripcion("x", False, 0, texto_con_tiempos="Hola, esto es: una prueba")
    doc = abrir(crear_acta_docx(RESUMEN, t))
    linea = next(p for p in doc.paragraphs if p.text.startswith("Hola, esto"))
    assert len(linea.runs) == 1 and not linea.runs[0].bold


# ---------- Una sola sección de tareas ----------

RESUMEN_CON_TAREAS = (
    "*Resumen de reunión*\n\n"
    "*Participantes:* Laura y Martín.\n\n"
    "*Temas tratados:*\n- La propuesta para Acomat.\n\n"
    "*Tareas:*\n- Mandar la propuesta — Martín — viernes\n\n"
    "*Próximos pasos:* Martín manda la propuesta."
)


def titulos(datos):
    return [p.text for p in abrir(datos).paragraphs if p.style.name.startswith("Heading")]


def test_con_tabla_de_tareas_la_seccion_del_resumen_no_se_repite():
    from datetime import date
    from app.tareas import Tarea
    t = Transcripcion("Laura: Hola", True, 60.0, texto_con_tiempos="[00:00] Laura: Hola")
    datos = crear_acta_docx(RESUMEN_CON_TAREAS, t, tareas=[Tarea("Mandar la propuesta", "Martín", date(2026, 12, 5))])

    assert titulos(datos).count("Tareas") == 1          # antes aparecía dos veces
    textos = [p.text for p in abrir(datos).paragraphs]
    assert "Mandar la propuesta — Martín — viernes" not in textos   # la viñeta del resumen no está
    assert "La propuesta para Acomat." in textos        # el resto del resumen sí
    assert any("Próximos pasos" in texto for texto in textos)       # y lo que venía después también


def test_sin_tabla_de_tareas_queda_la_seccion_del_resumen():
    t = Transcripcion("Laura: Hola", True, 60.0, texto_con_tiempos="[00:00] Laura: Hola")
    datos = crear_acta_docx(RESUMEN_CON_TAREAS, t)

    assert "Tareas" in titulos(datos)
    assert "Mandar la propuesta — Martín — viernes" in [p.text for p in abrir(datos).paragraphs]
