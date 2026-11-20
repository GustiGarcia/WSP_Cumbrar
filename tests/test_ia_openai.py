"""
Tests del proveedor de OpenAI, sin llamar a OpenAI de verdad.
Las respuestas se simulan con SimpleNamespace (objetos con los mismos atributos).
"""
import asyncio
from types import SimpleNamespace as Obj

import httpx
import openai
import pytest

from app.config import Configuracion
from app.ia.base import AVISO_SIN_BUSQUEDA, ErrorCuotaIA, Fuente, markdown_a_whatsapp
from app.ia.fabrica import crear_proveedor, modelo_configurado
from app.ia.openai_api import ProveedorOpenAI, extraer_fuentes, limpiar_url


def cita(url, title="Sitio"):
    return Obj(type="url_citation", url=url, title=title)


def respuesta_openai(texto="Hola", citas=(), tokens=(120, 30)):
    """Imita la respuesta de responses.create: una búsqueda y un mensaje con citas."""
    mensaje = Obj(type="message", content=[Obj(type="output_text", text=texto, annotations=list(citas))])
    return Obj(
        output_text=texto,
        output=[Obj(type="web_search_call"), mensaje],
        usage=Obj(input_tokens=tokens[0], output_tokens=tokens[1]),
    )


def error_openai(clase, status, codigo):
    pedido = httpx.Request("POST", "https://api.openai.com/v1/responses")
    return clase(
        "error de prueba",
        response=httpx.Response(status, request=pedido),
        body={"error": {"code": codigo, "message": "error de prueba"}},
    )


def proveedor_con_resultados(resultados, pedidos):
    """Cada llamada devuelve el siguiente resultado; si es una excepción, la lanza."""
    proveedor = ProveedorOpenAI(api_key="clave-falsa", modelo="modelo-x")
    pendientes = list(resultados)

    async def create_falso(**kwargs):
        pedidos.append(kwargs)
        resultado = pendientes.pop(0)
        if isinstance(resultado, Exception):
            raise resultado
        return resultado

    proveedor._cliente = Obj(responses=Obj(create=create_falso))
    return proveedor


def config(**cambios):
    valores = dict(
        _env_file=None, whatsapp_token="t", whatsapp_phone_number_id="1",
        whatsapp_verify_token="v", modo_respuesta="ia", proveedor_ia="openai",
        openai_api_key="clave-falsa", openai_modelo="gpt-6-luna",
    )
    valores.update(cambios)
    return Configuracion(**valores)


# ---------- Fuentes ----------

def test_extrae_fuentes_de_las_citas_y_limpia_utm():
    r = respuesta_openai(citas=[
        cita("https://a.com/x?utm_source=openai", "A"),
        cita("https://b.com/?id=3&utm_source=openai", "B"),
        cita("https://a.com/x?utm_source=openai", "A"),  # repetida
    ])
    assert extraer_fuentes(r) == [Fuente("A", "https://a.com/x"), Fuente("B", "https://b.com/?id=3")]


def test_sin_citas_no_hay_fuentes():
    assert extraer_fuentes(respuesta_openai()) == []
    assert extraer_fuentes(Obj(output=None)) == []


def test_limpiar_url_deja_igual_si_no_hay_utm():
    assert limpiar_url("https://sitio.com/a?b=1") == "https://sitio.com/a?b=1"


def test_cita_entre_parentesis_se_borra_porque_ya_dice_la_fuente():
    texto = "CUIT 30-1 (Fuente: AFIP) ([afip.gob.ar](https://afip.gob.ar/x?utm_source=openai))"
    assert markdown_a_whatsapp(texto) == "CUIT 30-1 (Fuente: AFIP)"


def test_link_suelto_se_reduce_al_nombre_del_sitio():
    assert markdown_a_whatsapp("ver [acomat.com.ar](https://acomat.com.ar)") == "ver acomat.com.ar"


def test_titulo_de_fuente_en_una_linea_y_acortado():
    from app.ia.base import RespuestaIA, formatear_para_whatsapp
    texto = formatear_para_whatsapp(RespuestaIA(texto="x", fuentes=[Fuente("58\n BOLETIN  " + "A" * 100, "https://b.com")]))
    linea = [l for l in texto.splitlines() if l.startswith("[1]")][0]
    assert "\n" not in linea and "58 BOLETIN" in linea and "...: https://b.com" in linea


# ---------- Respuestas ----------

def test_responde_con_busqueda_fuentes_y_tokens():
    pedidos = []
    proveedor = proveedor_con_resultados([respuesta_openai("Perfil", [cita("https://acme.com", "ACME")])], pedidos)

    r = asyncio.run(proveedor.responder("perfil de ACME", "skill"))

    assert r.texto == "Perfil"
    assert r.fuentes == [Fuente("ACME", "https://acme.com")]
    assert (r.tokens_entrada, r.tokens_salida) == (120, 30)
    assert r.busco_en_web is True
    assert pedidos[0]["model"] == "modelo-x"
    assert pedidos[0]["instructions"] == "skill"
    assert pedidos[0]["tools"][0]["type"] == "web_search"


def test_sin_busqueda_configurada_no_manda_herramientas_y_avisa():
    pedidos = []
    proveedor = proveedor_con_resultados([respuesta_openai("Perfil")], pedidos)
    proveedor.busqueda_web = False

    r = asyncio.run(proveedor.responder("x", "skill"))

    assert r.busco_en_web is False
    assert pedidos[0]["tools"] == []
    assert AVISO_SIN_BUSQUEDA in pedidos[0]["instructions"]


def test_respuesta_vacia_dice_no_encontrado():
    proveedor = proveedor_con_resultados([respuesta_openai(texto="")], [])
    assert asyncio.run(proveedor.responder("x", "y")).texto == "No encontrado."


def test_sin_saldo_avisa_cuota_agotada():
    proveedor = proveedor_con_resultados([error_openai(openai.RateLimitError, 429, "insufficient_quota")], [])
    with pytest.raises(ErrorCuotaIA):
        asyncio.run(proveedor.responder("x", "y"))


def test_si_el_modelo_no_acepta_la_busqueda_responde_sin_busqueda():
    pedidos = []
    proveedor = proveedor_con_resultados(
        [error_openai(openai.BadRequestError, 400, "unsupported_tool"), respuesta_openai("Perfil")], pedidos
    )

    r = asyncio.run(proveedor.responder("x", "skill"))

    assert r.busco_en_web is False
    assert pedidos[1]["tools"] == []
    assert AVISO_SIN_BUSQUEDA in pedidos[1]["instructions"]


# ---------- Fábrica y configuración ----------

def test_fabrica_crea_openai_y_muestra_su_modelo():
    c = config()
    assert crear_proveedor(c).nombre == "openai"
    assert modelo_configurado(c) == "gpt-6-luna"


def test_modo_ia_con_openai_sin_clave_falla_al_cargar():
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        config(openai_api_key="")


def test_el_historial_se_manda_como_conversacion():
    from app.ia.base import Turno
    pedidos = []
    proveedor = proveedor_con_resultados([respuesta_openai("Tres títulos")], pedidos)
    historial = [Turno("usuario", "mejorame el título"), Turno("asistente", "¿A qué cliente apuntan?")]

    asyncio.run(proveedor.responder("marketing digital", "skill", historial=historial))

    assert pedidos[0]["input"] == [
        {"role": "user", "content": "mejorame el título"},
        {"role": "assistant", "content": "¿A qué cliente apuntan?"},
        {"role": "user", "content": "marketing digital"},
    ]


def test_sin_historial_se_manda_solo_la_pregunta():
    pedidos = []
    proveedor = proveedor_con_resultados([respuesta_openai("ok")], pedidos)
    asyncio.run(proveedor.responder("hola", "skill"))
    assert pedidos[0]["input"] == "hola"
