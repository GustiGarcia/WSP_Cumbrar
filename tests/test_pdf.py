"""
Tests de los documentos PDF: parseo del webhook, lectura del archivo y respuesta.
Nada llama a Meta ni a la IA de verdad: todo se simula. Los PDF de prueba se
arman a mano con pdf_minimo(), así los tests no dependen de archivos externos.
"""
import asyncio
import io

import pytest

import app.pdf as pdf
from app.config import Configuracion
from app.ia.base import RespuestaIA
from app.meta_parser import MensajeEntrante, extraer_mensajes
from tests.ejemplos import payload_texto


def pdf_minimo(paginas: list[str]) -> bytes:
    """Un PDF válido escrito a mano, con una línea de texto por página."""
    objetos = ["<< /Type /Catalog /Pages 2 0 R >>"]
    ids = [3 + numero * 2 for numero in range(len(paginas))]
    objetos.append("<< /Type /Pages /Kids [%s] /Count %d >>"
                   % (" ".join(f"{i} 0 R" for i in ids), len(paginas)))
    for numero, texto in enumerate(paginas):
        propio = 3 + numero * 2
        contenido = f"BT /F1 12 Tf 50 700 Td ({texto}) Tj ET"
        objetos.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 "
            f"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >> >> /Contents {propio + 1} 0 R >>")
        objetos.append(f"<< /Length {len(contenido)} >>\nstream\n{contenido}\nendstream")

    salida = io.BytesIO()
    salida.write(b"%PDF-1.4\n")
    posiciones = []
    for numero, cuerpo in enumerate(objetos, start=1):
        posiciones.append(salida.tell())
        salida.write(f"{numero} 0 obj\n{cuerpo}\nendobj\n".encode("latin-1"))
    inicio_xref = salida.tell()
    salida.write(f"xref\n0 {len(objetos) + 1}\n0000000000 65535 f \n".encode())
    for posicion in posiciones:
        salida.write(f"{posicion:010d} 00000 n \n".encode())
    salida.write(f"trailer\n<< /Size {len(objetos) + 1} /Root 1 0 R >>\n"
                 f"startxref\n{inicio_xref}\n%%EOF\n".encode())
    return salida.getvalue()


def pdf_escaneado(paginas: int = 1) -> bytes:
    """Un PDF sin nada de texto adentro: es lo que da un escaneo (son imágenes)."""
    datos = pdf_minimo([""] * paginas)
    return datos.replace(b"BT /F1 12 Tf 50 700 Td () Tj ET", b"")


# ---------- Parseo del webhook ----------

def payload_documento(mime="application/pdf", filename="contrato.pdf", caption=None):
    payload = payload_texto(mensaje_id="wamid.DOC")
    msg = payload["entry"][0]["changes"][0]["value"]["messages"][0]
    del msg["text"]
    msg["type"] = "document"
    msg["document"] = {"id": "MEDIA_PDF", "mime_type": mime, "filename": filename}
    if caption is not None:
        msg["document"]["caption"] = caption
    return payload


def test_un_pdf_se_reconoce_como_documento():
    m = extraer_mensajes(payload_documento())[0]
    assert (m.tipo, m.media_id, m.mime, m.nombre_archivo) == (
        "documento", "MEDIA_PDF", "application/pdf", "contrato.pdf")


def test_la_leyenda_del_archivo_es_el_pedido():
    m = extraer_mensajes(payload_documento(caption="¿qué dice de los plazos?"))[0]
    assert m.texto == "¿qué dice de los plazos?"


def test_un_pdf_sin_leyenda_llega_con_texto_vacio():
    assert extraer_mensajes(payload_documento())[0].texto == ""


def test_se_reconoce_por_la_extension_aunque_el_tipo_venga_raro():
    m = extraer_mensajes(payload_documento(mime="application/octet-stream", filename="informe.PDF"))[0]
    assert m.tipo == "documento"


def test_un_documento_que_no_es_pdf_ni_audio_se_ignora():
    assert extraer_mensajes(payload_documento(mime="application/zip", filename="cosas.zip")) == []


# ---------- Leer el archivo ----------

def test_saca_el_texto_con_las_paginas_numeradas():
    # Las páginas van marcadas para que la IA pueda citar "pág. 2".
    texto, paginas = pdf.leer_texto(pdf_minimo(["Contrato con Acomat", "El plazo es de 90 dias"]))
    assert paginas == 2
    assert "--- Página 1 ---" in texto and "Contrato con Acomat" in texto
    assert "--- Página 2 ---" in texto and "El plazo es de 90 dias" in texto


def test_un_pdf_escaneado_no_tiene_texto():
    texto, paginas = pdf.leer_texto(pdf_escaneado())
    assert texto == "" and paginas == 1


def test_un_archivo_que_no_es_pdf_da_error_claro():
    with pytest.raises(pdf.PdfIlegible):
        pdf.leer_texto(b"esto no es un PDF")


def test_recortar_un_texto_largo():
    assert pdf.recortar("abcdef", 3) == ("abc", True)
    assert pdf.recortar("abc", 3) == ("abc", False)


# ---------- Flujo completo ----------

def config(**cambios):
    valores = dict(_env_file=None, whatsapp_token="t", whatsapp_phone_number_id="1",
                   whatsapp_verify_token="v", modo_respuesta="ia", proveedor_ia="openai",
                   openai_api_key="k", carpeta_skills="skills")
    valores.update(cambios)
    return Configuracion(**valores)


def mensaje_documento(texto="", nombre="contrato.pdf"):
    return MensajeEntrante(id="w", numero="549", nombre="", texto=texto, tipo="documento",
                           media_id="M", mime="application/pdf", nombre_archivo=nombre)


class ProveedorFalso:
    nombre = "falso"

    def __init__(self, error=None):
        self.recibido = None
        self.imagenes = []
        self.error = error

    async def responder(self, pregunta, instrucciones, busqueda_web=True, historial=None, imagenes=None):
        if self.error:
            raise self.error
        self.recibido = (pregunta, instrucciones, busqueda_web)
        self.imagenes = imagenes or []
        return RespuestaIA(texto="*Qué es:* un contrato (pág. 1)")


@pytest.fixture
def flujo(monkeypatch):
    """Simula la descarga del PDF; devuelve (avisos, proveedor, avisar, caja)."""
    caja = {"contenido": pdf_minimo(["Contrato con Acomat", "El plazo es de 90 dias"])}

    async def descargar(config, media_id, tamanio_maximo):
        return caja["contenido"], "application/pdf"

    monkeypatch.setattr(pdf, "descargar_media", descargar)
    avisos, proveedor = [], ProveedorFalso()

    async def avisar(texto):
        avisos.append(texto)

    return avisos, proveedor, avisar, caja


def responder(flujo, mensaje=None, **cambios):
    _, proveedor, avisar, _ = flujo
    return asyncio.run(pdf.responder_pdf(mensaje or mensaje_documento(), config(**cambios),
                                         lambda: proveedor, avisar))


def test_avisa_lee_el_pdf_y_responde(flujo):
    avisos, proveedor, _, _ = flujo
    r = responder(flujo, mensaje_documento("¿qué dice de los plazos?"))

    assert avisos == [pdf.MENSAJE_RECIBIDO]
    assert r.texto.startswith("📄 _contrato.pdf (2 páginas)_")
    assert "un contrato (pág. 1)" in r.texto

    pregunta, _, busqueda_web = proveedor.recibido
    assert "Pedido de la persona: ¿qué dice de los plazos?" in pregunta
    assert "El plazo es de 90 dias" in pregunta        # el contenido del PDF va en la consulta
    assert "contrato.pdf (2 páginas)" in pregunta
    assert busqueda_web is False                       # la skill de documentos no busca en la web


def test_sin_leyenda_se_pide_un_resumen(flujo):
    _, proveedor, _, _ = flujo
    responder(flujo)
    assert f"Pedido de la persona: {pdf.CONSULTA_POR_DEFECTO}" in proveedor.recibido[0]


def test_el_consumo_queda_marcado_como_documento(flujo):
    r = responder(flujo)
    assert r.consumo.tipo == "documento" and r.consumo.skill == "documento"


def test_un_pdf_escaneado_se_lee_mirando_las_paginas(flujo):
    # No tiene texto adentro, así que cada página se convierte en imagen.
    _, proveedor, _, caja = flujo
    caja["contenido"] = pdf_escaneado()

    r = responder(flujo, mensaje_documento("¿cuánto hay que pagar?"))

    pregunta, _, _ = proveedor.recibido
    assert "Documento escaneado" in pregunta and "imagen 1 = página 1" in pregunta
    assert len(proveedor.imagenes) == 1 and proveedor.imagenes[0].mime == "image/jpeg"
    assert pdf.AVISO_ESCANEADO in r.texto              # avisa que lo leyó como imágenes
    assert r.consumo.tipo == "documento"


def test_de_un_escaneado_largo_se_mandan_solo_las_primeras_paginas(flujo, monkeypatch):
    monkeypatch.setattr(pdf, "PAGINAS_MAXIMAS_ESCANEADO", 2)
    _, proveedor, _, caja = flujo
    caja["contenido"] = pdf_escaneado(paginas=5)

    responder(flujo)
    assert len(proveedor.imagenes) == 2
    assert "solo se mandan las primeras 2" in proveedor.recibido[0]


def test_si_el_modelo_no_ve_imagenes_se_avisa_del_escaneado(flujo):
    _, _, avisar, caja = flujo
    caja["contenido"] = pdf_escaneado()
    sin_vision = ProveedorFalso(error=RuntimeError("400: model does not support image inputs"))

    r = asyncio.run(pdf.responder_pdf(mensaje_documento(), config(), lambda: sin_vision, avisar))
    assert r.texto == pdf.MENSAJE_ESCANEADO


def test_con_la_opcion_apagada_un_escaneado_no_gasta_consultas(flujo):
    _, proveedor, _, caja = flujo
    caja["contenido"] = pdf_escaneado()

    r = responder(flujo, pdf_escaneado_vision=False)
    assert r.texto == pdf.MENSAJE_ESCANEADO
    assert proveedor.recibido is None                  # no se consultó a la IA


def test_un_pdf_roto_avisa_que_no_se_pudo_abrir(flujo):
    _, _, _, caja = flujo
    caja["contenido"] = b"archivo cualquiera"
    assert responder(flujo).texto == pdf.MENSAJE_ILEGIBLE


def test_un_pdf_muy_grande_no_se_procesa(flujo, monkeypatch):
    async def descargar_grande(config, media_id, tamanio_maximo):
        error = pdf.ErrorDescarga("muy grande")
        error.muy_grande = True
        raise error

    monkeypatch.setattr(pdf, "descargar_media", descargar_grande)
    assert responder(flujo).texto == pdf.MENSAJE_MUY_GRANDE


def test_sin_modo_ia_avisa_y_no_descarga(flujo):
    avisos = flujo[0]
    r = responder(flujo, modo_respuesta="eco")
    assert r.texto == pdf.MENSAJE_SIN_MODO_IA and avisos == []


def test_un_pdf_larguisimo_se_recorta_y_se_avisa(flujo, monkeypatch):
    monkeypatch.setattr(pdf, "CARACTERES_MAXIMOS", 100)
    _, proveedor, _, caja = flujo
    caja["contenido"] = pdf_minimo(["palabra " * 200])

    r = responder(flujo)
    assert "leí los primeros" in r.texto
    assert "el documento es muy largo" in proveedor.recibido[0].lower()


def test_una_sola_pagina_se_dice_en_singular(flujo):
    _, proveedor, _, caja = flujo
    caja["contenido"] = pdf_minimo(["Una sola hoja"])

    r = responder(flujo)
    assert "(1 página)" in r.texto and "1 páginas" not in r.texto
    assert "(1 página)" in proveedor.recibido[0]
