"""Tests del parseo del JSON de Meta."""
from app.meta_parser import extraer_mensajes
from tests.ejemplos import payload_estado, payload_imagen, payload_texto


def test_extrae_mensaje_de_texto():
    mensajes = extraer_mensajes(payload_texto(texto="hola bot"))

    assert len(mensajes) == 1
    m = mensajes[0]
    assert m.id == "wamid.TEST1"
    assert m.numero == "5491112345678"
    assert m.nombre == "Ana"
    assert m.texto == "hola bot"


def test_ignora_notificaciones_de_estado():
    assert extraer_mensajes(payload_estado()) == []


def test_ignora_mensajes_que_no_son_texto():
    assert extraer_mensajes(payload_imagen()) == []


def test_saca_espacios_y_ignora_texto_vacio():
    assert extraer_mensajes(payload_texto(texto="  hola  "))[0].texto == "hola"
    assert extraer_mensajes(payload_texto(texto="   ")) == []


def test_varios_mensajes_en_un_mismo_webhook():
    payload = payload_texto(texto="uno", mensaje_id="wamid.A")
    value = payload["entry"][0]["changes"][0]["value"]
    otro = dict(value["messages"][0], id="wamid.B", text={"body": "dos"})
    value["messages"].append(otro)

    textos = [m.texto for m in extraer_mensajes(payload)]
    assert textos == ["uno", "dos"]


def test_nombre_vacio_si_no_viene_contacto():
    payload = payload_texto()
    del payload["entry"][0]["changes"][0]["value"]["contacts"]
    assert extraer_mensajes(payload)[0].nombre == ""


def test_json_con_forma_inesperada_no_explota():
    assert extraer_mensajes({}) == []
    assert extraer_mensajes({"object": "page", "entry": []}) == []
    assert extraer_mensajes([]) == []
    assert extraer_mensajes({"object": "whatsapp_business_account", "entry": [{}]}) == []
