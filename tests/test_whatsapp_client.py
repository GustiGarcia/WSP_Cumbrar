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

ERROR_131030 = {"error": {"code": 131030, "message": "Recipient phone number not in allowed list"}}


def config():
    return Configuracion(_env_file=None, whatsapp_token="t",
                         whatsapp_phone_number_id="123", whatsapp_verify_token="v")


@pytest.fixture(autouse=True)
def olvidar_formatos():
    """Cada test arranca sin formatos recordados."""
    wc.formatos_que_funcionaron.clear()
    yield
    wc.formatos_que_funcionaron.clear()


def simular_meta(monkeypatch, acepta: set[str]) -> list[str]:
    """
    Simula la Graph API: solo acepta enviar a los números de 'acepta'
    (como la lista de destinatarios del número de prueba).
    Devuelve la lista de números a los que se intentó enviar.
    """
    intentos = []

    def responder(request: httpx.Request) -> httpx.Response:
        destino = json.loads(request.content)["to"]
        intentos.append(destino)
        if destino in acepta:
            return httpx.Response(200, json={"messages": [{"id": "wamid.OK"}]})
        return httpx.Response(400, json=ERROR_131030)

    cliente_real = httpx.AsyncClient
    monkeypatch.setattr(
        wc.httpx, "AsyncClient",
        lambda **kw: cliente_real(transport=httpx.MockTransport(responder), **kw),
    )
    return intentos


def enviar(numero, texto="hola"):
    return asyncio.run(wc.enviar_texto(config(), numero, texto))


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


# ---------- Envío con reintentos por formato del número ----------

def test_si_acepta_el_numero_tal_cual_no_reintenta(monkeypatch):
    intentos = simular_meta(monkeypatch, acepta={"5491112345678"})
    assert enviar("5491112345678")
    assert intentos == ["5491112345678"]


def test_reintenta_sin_9_si_meta_devuelve_131030(monkeypatch):
    intentos = simular_meta(monkeypatch, acepta={"541112345678"})
    assert enviar("5491112345678")
    assert intentos == ["5491112345678", "541112345678"]


def test_mendoza_si_meta_solo_acepta_el_formato_con_15(monkeypatch):
    # Caso real: número de Mendoza (261) rechazado "con 9" y "sin 9"
    intentos = simular_meta(monkeypatch, acepta={"54261153469521"})
    assert enviar("5492613469521")
    assert intentos == ["5492613469521", "542613469521", "54261513469521", "54261153469521"]


def test_recuerda_el_formato_para_el_proximo_mensaje(monkeypatch):
    intentos = simular_meta(monkeypatch, acepta={"54261153469521"})
    enviar("5492613469521")
    intentos.clear()

    assert enviar("5492613469521", "segundo mensaje")
    assert intentos == ["54261153469521"]  # directo, sin intentos fallidos


def test_texto_largo_usa_el_formato_que_funciono_en_todas_las_partes(monkeypatch):
    intentos = simular_meta(monkeypatch, acepta={"541112345678"})
    monkeypatch.setattr(wc, "LARGO_MAXIMO", 10)
    assert enviar("5491112345678", "uno dos\ntres")
    # 1 intento fallido + 2 partes enviadas directo al número sin 9
    assert intentos == ["5491112345678", "541112345678", "541112345678"]


def test_formato_preferido_de_la_lista_sale_al_primer_intento(monkeypatch):
    intentos = simular_meta(monkeypatch, acepta={"54261153469521"})
    assert asyncio.run(wc.enviar_texto(config(), "5492613469521", "hola", "54261153469521"))
    assert intentos == ["54261153469521"]


def test_si_ningun_formato_sirve_devuelve_false(monkeypatch):
    intentos = simular_meta(monkeypatch, acepta=set())
    assert enviar("5492613469521") is False
    assert len(intentos) == 5  # probó las 5 variantes


def test_otro_error_no_reintenta(monkeypatch):
    intentos = []

    def responder(request):
        intentos.append(request)
        return httpx.Response(401, json={"error": {"code": 190, "message": "token vencido"}})

    cliente_real = httpx.AsyncClient
    monkeypatch.setattr(wc.httpx, "AsyncClient",
                        lambda **kw: cliente_real(transport=httpx.MockTransport(responder), **kw))

    assert enviar("5491112345678") is False
    assert len(intentos) == 1


def test_si_meta_contesta_algo_que_no_es_json_sale_un_error_claro(monkeypatch):
    """
    Un proxy o una caída pueden contestar HTML en vez de JSON. Antes eso
    reventaba con un ValueError suelto, que el procesador mostraba como
    "error inesperado"; ahora sale el ErrorSubida de siempre.
    """
    class RespuestaHTML:
        is_success = False
        status_code = 502
        text = "<html>Bad Gateway</html>"

        def json(self):
            raise ValueError("no es JSON")

    class ClienteFalso:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, *args, **kwargs):
            return RespuestaHTML()

    monkeypatch.setattr(wc.httpx, "AsyncClient", lambda **kwargs: ClienteFalso())

    with pytest.raises(wc.ErrorSubida) as error:
        asyncio.run(wc.subir_media(config(), b"datos", "a.txt", "text/plain"))
    assert "502" in str(error.value)
