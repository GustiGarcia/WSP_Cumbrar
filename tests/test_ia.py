"""
Tests de la capa de IA, sin llamar a Gemini de verdad.
Las respuestas de Gemini se simulan con SimpleNamespace (objetos "de mentira"
que tienen los mismos atributos que la respuesta real).
"""
import asyncio
from types import SimpleNamespace as Obj

import pytest

from app.config import Configuracion
from app.ia.base import Fuente, RespuestaIA, formatear_para_whatsapp, markdown_a_whatsapp
from app.ia.fabrica import crear_proveedor
from app.ia.gemini import ProveedorGemini, extraer_fuentes


def chunk(uri, title="sitio.com"):
    return Obj(web=Obj(uri=uri, title=title, domain=title))


def respuesta_gemini(texto="Hola", chunks=None, tokens=(100, 20)):
    """Imita la respuesta de generate_content."""
    metadatos = Obj(grounding_chunks=chunks) if chunks is not None else None
    return Obj(
        text=texto,
        candidates=[Obj(grounding_metadata=metadatos)],
        usage_metadata=Obj(prompt_token_count=tokens[0], candidates_token_count=tokens[1]),
    )


def config(**cambios):
    valores = dict(
        _env_file=None, whatsapp_token="t", whatsapp_phone_number_id="1",
        whatsapp_verify_token="v", modo_respuesta="ia", gemini_api_key="clave-falsa",
    )
    valores.update(cambios)
    return Configuracion(**valores)


# ---------- Fuentes ----------

def test_extrae_fuentes_y_elimina_repetidas():
    r = respuesta_gemini(chunks=[chunk("https://a.com", "a.com"), chunk("https://b.com", "b.com"),
                                 chunk("https://a.com", "a.com")])
    assert extraer_fuentes(r) == [Fuente("a.com", "https://a.com"), Fuente("b.com", "https://b.com")]


def test_sin_busqueda_no_hay_fuentes():
    assert extraer_fuentes(respuesta_gemini(chunks=None)) == []
    assert extraer_fuentes(Obj(candidates=None)) == []


# ---------- Formato para WhatsApp ----------

def test_markdown_a_whatsapp():
    assert markdown_a_whatsapp("## Perfil\n**CUIT:** 30-1") == "*Perfil*\n*CUIT:* 30-1"


def test_formato_sin_fuentes_es_solo_el_texto():
    assert formatear_para_whatsapp(RespuestaIA(texto="No encontrado")) == "No encontrado"


def test_formato_con_fuentes_agrega_la_lista_y_respeta_el_maximo():
    fuentes = [Fuente(f"sitio{i}.com", f"https://sitio{i}.com") for i in range(8)]
    texto = formatear_para_whatsapp(RespuestaIA(texto="Dato", fuentes=fuentes))

    assert "*Fuentes web consultadas:*" in texto
    assert "[1] sitio0.com: https://sitio0.com" in texto
    assert "[5] sitio4.com" in texto
    assert "[6]" not in texto  # máximo 5 fuentes


# ---------- Proveedor Gemini (con el cliente simulado) ----------

def proveedor_con_respuesta(respuesta, pedidos):
    proveedor = ProveedorGemini(api_key="clave-falsa", modelo="modelo-x")

    async def generate_content_falso(model, contents, config):
        pedidos.append({"model": model, "contents": contents, "config": config})
        return respuesta

    proveedor._cliente = Obj(aio=Obj(models=Obj(generate_content=generate_content_falso)))
    return proveedor


def test_gemini_responde_con_texto_fuentes_y_tokens():
    pedidos = []
    proveedor = proveedor_con_respuesta(
        respuesta_gemini("Perfil de ACME", [chunk("https://acme.com", "acme.com")]), pedidos
    )
    r = asyncio.run(proveedor.responder("perfil de ACME", "instrucciones de la skill"))

    assert r.texto == "Perfil de ACME"
    assert r.fuentes == [Fuente("acme.com", "https://acme.com")]
    assert (r.tokens_entrada, r.tokens_salida) == (100, 20)
    # Se mandó la skill como instrucciones de sistema y la búsqueda web activada
    assert pedidos[0]["model"] == "modelo-x"
    assert pedidos[0]["config"].system_instruction == "instrucciones de la skill"
    assert pedidos[0]["config"].tools[0].google_search is not None


def test_gemini_respuesta_vacia_dice_no_encontrado():
    proveedor = proveedor_con_respuesta(respuesta_gemini(texto=None), [])
    assert asyncio.run(proveedor.responder("x", "y")).texto == "No encontrado."


def test_gemini_sin_busqueda_web_no_manda_herramientas():
    pedidos = []
    proveedor = proveedor_con_respuesta(respuesta_gemini(), pedidos)
    proveedor.busqueda_web = False
    asyncio.run(proveedor.responder("x", "y"))
    assert pedidos[0]["config"].tools is None


# ---------- Fábrica y configuración ----------

def test_fabrica_crea_gemini():
    assert crear_proveedor(config()).nombre == "gemini"


def test_fabrica_con_proveedor_desconocido_da_error_claro():
    with pytest.raises(ValueError, match="Opciones: gemini"):
        crear_proveedor(config(proveedor_ia="luna"))


def test_modo_ia_sin_clave_de_gemini_falla_al_cargar():
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        config(gemini_api_key="")
