"""
Tests de las rutas del webhook (sin llamar a Meta de verdad).

- La configuración se reemplaza por una de prueba (dependency_overrides).
- procesar_mensaje se reemplaza por una función falsa que solo anota
  qué mensajes recibió, así no se envía nada a la Graph API.
"""
import json

import pytest
from fastapi.testclient import TestClient

import app.main as main
from app.config import Configuracion, obtener_configuracion
from app.seguridad import calcular_firma
from tests.ejemplos import payload_estado, payload_texto

RUTA = "/webhook/whatsapp"


def config_de_prueba(**cambios) -> Configuracion:
    valores = dict(
        whatsapp_token="token-falso",
        whatsapp_phone_number_id="123",
        whatsapp_verify_token="mi-verify-token",
        verificar_firma=False,
        meta_app_secret="",
    )
    valores.update(cambios)
    return Configuracion(**valores)


@pytest.fixture
def procesados(monkeypatch):
    """Reemplaza procesar_mensaje y devuelve la lista de mensajes que recibió."""
    lista = []

    async def procesar_falso(mensaje, config):
        lista.append(mensaje)

    monkeypatch.setattr(main, "procesar_mensaje", procesar_falso)
    return lista


@pytest.fixture
def cliente():
    # Ojo: se pasa una lambda sin parámetros. Si pasáramos config_de_prueba
    # directamente, FastAPI tomaría su **cambios como un parámetro del pedido.
    main.app.dependency_overrides[obtener_configuracion] = lambda: config_de_prueba()
    yield TestClient(main.app)
    main.app.dependency_overrides.clear()


# ---------- GET: verificación ----------

def test_verificacion_correcta_devuelve_el_challenge(cliente):
    r = cliente.get(RUTA, params={
        "hub.mode": "subscribe", "hub.verify_token": "mi-verify-token", "hub.challenge": "12345",
    })
    assert r.status_code == 200
    assert r.text == "12345"


def test_verificacion_con_token_incorrecto_da_403(cliente):
    r = cliente.get(RUTA, params={
        "hub.mode": "subscribe", "hub.verify_token": "otro", "hub.challenge": "12345",
    })
    assert r.status_code == 403


# ---------- POST: mensajes ----------

def test_mensaje_de_texto_se_procesa(cliente, procesados):
    r = cliente.post(RUTA, json=payload_texto(texto="hola", mensaje_id="wamid.W1"))
    assert r.status_code == 200
    assert [m.texto for m in procesados] == ["hola"]


def test_estado_responde_200_y_no_procesa_nada(cliente, procesados):
    r = cliente.post(RUTA, json=payload_estado())
    assert r.status_code == 200
    assert procesados == []


def test_mensaje_duplicado_se_procesa_una_sola_vez(cliente, procesados):
    payload = payload_texto(mensaje_id="wamid.DUP")
    cliente.post(RUTA, json=payload)
    cliente.post(RUTA, json=payload)  # Meta reintenta el mismo mensaje
    assert len(procesados) == 1


def test_cuerpo_que_no_es_json_da_400(cliente, procesados):
    r = cliente.post(RUTA, content=b"esto no es json")
    assert r.status_code == 400


# ---------- POST con verificación de firma activada ----------

def test_firma_activada_sin_firma_da_401(cliente, procesados):
    main.app.dependency_overrides[obtener_configuracion] = lambda: config_de_prueba(
        verificar_firma=True, meta_app_secret="secreto"
    )
    r = cliente.post(RUTA, json=payload_texto(mensaje_id="wamid.F1"))
    assert r.status_code == 401
    assert procesados == []


def test_firma_activada_con_firma_correcta_da_200(cliente, procesados):
    main.app.dependency_overrides[obtener_configuracion] = lambda: config_de_prueba(
        verificar_firma=True, meta_app_secret="secreto"
    )
    cuerpo = json.dumps(payload_texto(mensaje_id="wamid.F2")).encode()
    firma = "sha256=" + calcular_firma(cuerpo, "secreto")

    r = cliente.post(RUTA, content=cuerpo, headers={
        "X-Hub-Signature-256": firma, "Content-Type": "application/json",
    })
    assert r.status_code == 200
    assert len(procesados) == 1


# ---------- Configuración ----------

def test_configuracion_sin_token_falla_con_mensaje_claro():
    with pytest.raises(ValueError, match="WHATSAPP_TOKEN"):
        Configuracion(_env_file=None, whatsapp_token="",
                      whatsapp_phone_number_id="1", whatsapp_verify_token="x")
