"""
Tests de las imágenes: parseo del webhook, armado de la consulta con la foto
adentro y respuesta. Nada llama a Meta ni a la IA de verdad.
"""
import asyncio
import base64

import pytest

import app.imagenes as imagenes
from app.config import Configuracion
from app.ia.base import Imagen, RespuestaIA
from app.ia.openai_api import armar_entrada, contenido_del_pedido
from app.meta_parser import MensajeEntrante, extraer_mensajes
from tests.ejemplos import payload_texto

FOTO = b"\xff\xd8\xff\xe0 bytes de una foto"   # arranca como un JPEG


# ---------- Parseo del webhook ----------

def payload_imagen_con(mime="image/jpeg", caption=None, tipo="image", filename=None):
    payload = payload_texto(mensaje_id="wamid.IMG")
    msg = payload["entry"][0]["changes"][0]["value"]["messages"][0]
    del msg["text"]
    msg["type"] = tipo
    datos = {"id": "MEDIA_IMG", "mime_type": mime}
    if caption is not None:
        datos["caption"] = caption
    if filename is not None:
        datos["filename"] = filename
    msg[tipo] = datos
    return payload


def test_una_foto_se_reconoce_como_imagen():
    m = extraer_mensajes(payload_imagen_con())[0]
    assert (m.tipo, m.media_id, m.mime) == ("imagen", "MEDIA_IMG", "image/jpeg")


def test_la_leyenda_de_la_foto_es_el_pedido():
    m = extraer_mensajes(payload_imagen_con(caption="¿cuánto es el total?"))[0]
    assert m.texto == "¿cuánto es el total?"


def test_una_foto_adjuntada_como_documento_tambien_vale():
    m = extraer_mensajes(payload_imagen_con(tipo="document", mime="image/png", filename="pizarron.png"))[0]
    assert (m.tipo, m.nombre_archivo) == ("imagen", "pizarron.png")


def test_un_formato_de_imagen_que_no_sirve_se_ignora():
    # GIF y otros no los aceptan los modelos: mejor ignorarlo que fallar después.
    assert extraer_mensajes(payload_imagen_con(mime="image/gif")) == []


def test_el_tipo_se_limpia_y_lo_raro_cae_en_jpeg():
    assert imagenes.mime_aceptado("image/png") == "image/png"
    assert imagenes.mime_aceptado("image/jpeg; charset=binary") == "image/jpeg"
    assert imagenes.mime_aceptado("") == "image/jpeg"
    assert imagenes.mime_aceptado("application/octet-stream") == "image/jpeg"


# ---------- Cómo viaja la imagen en la consulta a OpenAI ----------

def test_sin_imagenes_la_consulta_es_el_texto_solo():
    assert armar_entrada("hola", None) == "hola"
    assert contenido_del_pedido("hola", None) == "hola"


def test_con_imagen_la_consulta_lleva_el_texto_y_la_foto_en_base64():
    partes = contenido_del_pedido("¿qué dice?", [Imagen(FOTO, "image/png")])
    assert partes[0] == {"type": "input_text", "text": "¿qué dice?"}
    # La foto va dentro de la propia URL ("data URL"): no hay que subirla a ningún lado.
    esperado = "data:image/png;base64," + base64.b64encode(FOTO).decode("ascii")
    assert partes[1] == {"type": "input_image", "image_url": esperado}


def test_con_imagen_e_historial_la_foto_va_en_el_ultimo_mensaje():
    from app.ia.base import Turno
    entrada = armar_entrada("¿y ahora?", [Turno("usuario", "antes")], [Imagen(FOTO, "image/jpeg")])
    assert entrada[0] == {"role": "user", "content": "antes"}
    assert entrada[-1]["role"] == "user"
    assert entrada[-1]["content"][1]["type"] == "input_image"


# ---------- Flujo completo ----------

def config(**cambios):
    valores = dict(_env_file=None, whatsapp_token="t", whatsapp_phone_number_id="1",
                   whatsapp_verify_token="v", modo_respuesta="ia", proveedor_ia="openai",
                   openai_api_key="k", carpeta_skills="skills")
    valores.update(cambios)
    return Configuracion(**valores)


def mensaje_imagen(texto="", mime="image/jpeg"):
    return MensajeEntrante(id="w", numero="549", nombre="", texto=texto, tipo="imagen",
                           media_id="M", mime=mime)


class ProveedorFalso:
    nombre = "falso"

    def __init__(self, error=None):
        self.recibido = None
        self.error = error

    async def responder(self, pregunta, instrucciones, busqueda_web=True, historial=None, imagenes=None):
        if self.error:
            raise self.error
        self.recibido = (pregunta, imagenes, busqueda_web)
        return RespuestaIA(texto="*Qué es:* una factura")


@pytest.fixture
def flujo(monkeypatch):
    async def descargar(config, media_id, tamanio_maximo):
        return FOTO, "image/jpeg"

    monkeypatch.setattr(imagenes, "descargar_media", descargar)
    avisos, proveedor = [], ProveedorFalso()

    async def avisar(texto):
        avisos.append(texto)

    return avisos, proveedor, avisar


def responder(flujo, mensaje=None, proveedor=None, **cambios):
    _, falso, avisar = flujo
    return asyncio.run(imagenes.responder_imagen(mensaje or mensaje_imagen(), config(**cambios),
                                                 lambda: proveedor or falso, avisar))


def test_avisa_manda_la_foto_y_responde(flujo):
    avisos, proveedor, _ = flujo
    r = responder(flujo, mensaje_imagen("¿cuánto es el total?"))

    assert avisos == [imagenes.MENSAJE_RECIBIDO]
    assert r.texto.startswith("🖼️")
    assert "una factura" in r.texto

    pedido, fotos, busqueda_web = proveedor.recibido
    assert pedido == "¿cuánto es el total?"
    assert fotos[0].contenido == FOTO and fotos[0].mime == "image/jpeg"
    assert busqueda_web is False


def test_sin_leyenda_se_describe_y_se_transcribe(flujo):
    _, proveedor, _ = flujo
    responder(flujo)
    assert proveedor.recibido[0] == imagenes.CONSULTA_POR_DEFECTO


def test_el_consumo_queda_marcado_como_imagen(flujo):
    r = responder(flujo)
    assert r.consumo.tipo == "imagen" and r.consumo.skill == "imagen"


def test_una_imagen_muy_grande_no_se_procesa(flujo, monkeypatch):
    async def descargar_grande(config, media_id, tamanio_maximo):
        error = imagenes.ErrorDescarga("muy grande")
        error.muy_grande = True
        raise error

    monkeypatch.setattr(imagenes, "descargar_media", descargar_grande)
    assert responder(flujo).texto == imagenes.MENSAJE_MUY_GRANDE


def test_sin_modo_ia_avisa_y_no_descarga(flujo):
    avisos = flujo[0]
    r = responder(flujo, modo_respuesta="eco")
    assert r.texto == imagenes.MENSAJE_SIN_MODO_IA and avisos == []


def test_si_el_modelo_no_tiene_vision_se_explica(flujo):
    roto = ProveedorFalso(error=RuntimeError("400: This model does not support image inputs"))
    r = responder(flujo, proveedor=roto)
    assert r.texto == imagenes.MENSAJE_SIN_VISION


def test_otros_errores_no_se_disfrazan_de_falta_de_vision(flujo):
    # Un error que no tiene nada que ver se deja pasar, para que lo maneje el procesador
    # y el usuario reciba el mensaje de error que corresponde.
    roto = ProveedorFalso(error=RuntimeError("se cayó la red"))
    with pytest.raises(RuntimeError):
        responder(flujo, proveedor=roto)


def test_reconoce_los_errores_de_vision_de_cualquier_proveedor():
    assert imagenes.es_error_de_vision(RuntimeError("400: This model does not support image inputs"))
    assert imagenes.es_error_de_vision(RuntimeError("El modelo no admite imágenes"))
    assert imagenes.es_error_de_vision(RuntimeError("unsupported image format"))
    assert not imagenes.es_error_de_vision(RuntimeError("connection reset"))


def test_un_error_de_formato_no_se_confunde_con_falta_de_vision():
    # Pasó de verdad: un error de formato listaba "image_generation_call" entre los
    # valores válidos, y con una búsqueda por la palabra "image" quedaba tapado.
    error = RuntimeError("Invalid value: 'input_text'. Supported values are: 'image_generation_call', "
                         "'message', 'reasoning'.")
    assert not imagenes.es_error_de_vision(error)
