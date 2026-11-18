"""
Tests del envío por la Graph API, sin conectarse a Meta.
httpx.MockTransport responde los pedidos con una función nuestra.
"""
import asyncio
import json

import httpx
import pytest

import app.whatsapp_client as wc
from app.config import Configuracion


def config():
    return Configuracion(_env_file=None, whatsapp_token="t",
                         whatsapp_phone_number_id="123", whatsapp_verify_token="v")


@pytest.fixture
def meta_falsa(monkeypatch):
    """
    Simula la Graph API. Devuelve la lista de pedidos recibidos.
    Solo acepta el número SIN 9 (como pasa a veces con números argentinos).
    """
    pedidos = []

    def responder(request: httpx.Request) -> httpx.Response:
        cuerpo = json.loads(request.content)
        pedidos.append(cuerpo)
        if cuerpo["to"].startswith("549"):
            return httpx.Response(400, json={"error": {"code": 131030, "message": "not in allowed list"}})
        return httpx.Response(200, json={"messages": [{"id": "wamid.OK"}]})

    cliente_real = httpx.AsyncClient
    monkeypatch.setattr(
        wc.httpx, "AsyncClient",
        lambda **kw: cliente_real(transport=httpx.MockTransport(responder), **kw),
    )
    return pedidos


# ---------- División de textos largos ----------

def test_texto_corto_no_se_divide():
    assert wc.dividir_texto("hola") == ["hola"]


def test_texto_largo_se_divide_en_saltos_de_linea():
    texto = ("a" * 30 + "\n") * 10
    partes = wc.dividir_texto(texto, largo_maximo=100)
    assert all(len(p) <= 100 for p in partes)
    assert "".join(partes).replace("\n", "") == "a" * 300


def test_palabra_larguisima_se_corta_igual():
    partes = wc.dividir_texto("x" * 250, largo_maximo=100)
    assert [len(p) for p in partes] == [100, 100, 50]


# ---------- Envío con reintento 549 / 54 ----------

def test_reintenta_sin_9_si_meta_devuelve_131030(meta_falsa):
    ok = asyncio.run(wc.enviar_texto(config(), "5491112345678", "hola"))
    assert ok
    assert [p["to"] for p in meta_falsa] == ["5491112345678", "541112345678"]


def test_texto_largo_usa_el_numero_que_funciono_en_todas_las_partes(meta_falsa, monkeypatch):
    monkeypatch.setattr(wc, "LARGO_MAXIMO", 10)
    ok = asyncio.run(wc.enviar_texto(config(), "5491112345678", "uno dos\ntres"))
    assert ok
    # 1 intento fallido + 2 partes enviadas directo al número sin 9
    assert [p["to"] for p in meta_falsa] == ["5491112345678", "541112345678", "541112345678"]


def test_otro_error_no_reintenta(monkeypatch):
    pedidos = []

    def responder(request):
        pedidos.append(request)
        return httpx.Response(401, json={"error": {"code": 190, "message": "token vencido"}})

    cliente_real = httpx.AsyncClient
    monkeypatch.setattr(wc.httpx, "AsyncClient",
                        lambda **kw: cliente_real(transport=httpx.MockTransport(responder), **kw))

    assert asyncio.run(wc.enviar_texto(config(), "5491112345678", "hola")) is False
    assert len(pedidos) == 1
