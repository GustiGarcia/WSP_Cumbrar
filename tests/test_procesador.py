"""
Tests del procesador: a los autorizados se les responde y a los demás no.
enviar_texto se reemplaza por una función falsa (no se llama a Meta).
"""
import asyncio

import pytest

import app.procesador as procesador
from app.config import Configuracion
from app.ia.base import ErrorCuotaIA, Fuente, RespuestaIA
from app.meta_parser import MensajeEntrante


@pytest.fixture
def enviados(monkeypatch):
    """Reemplaza enviar_texto y devuelve la lista de (número, texto) "enviados"."""
    lista = []

    async def enviar_falso(config, numero, texto, formato_preferido=None):
        lista.append((numero, texto))
        return True

    monkeypatch.setattr(procesador, "enviar_texto", enviar_falso)
    return lista


@pytest.fixture
def config(tmp_path):
    archivo = tmp_path / "autorizados.txt"
    archivo.write_text("541112345678  # Ana, cargada sin 9\n", encoding="utf-8")
    return Configuracion(
        _env_file=None,
        whatsapp_token="token-falso",
        whatsapp_phone_number_id="123",
        whatsapp_verify_token="x",
        archivo_autorizados=str(archivo),
    )


def mensaje(numero):
    return MensajeEntrante(id="wamid.X", numero=numero, nombre="Prueba", texto="hola")


def test_autorizado_recibe_eco(config, enviados):
    asyncio.run(procesador.procesar_mensaje(mensaje("5491112345678"), config))
    assert enviados == [("5491112345678", "hola")]


def test_no_autorizado_no_recibe_nada(config, enviados):
    asyncio.run(procesador.procesar_mensaje(mensaje("5491199999999"), config))
    assert enviados == []


# ---------- Modo IA (con un proveedor falso) ----------

class ProveedorFalso:
    nombre = "falso"

    def __init__(self, falla=False):
        self.falla = falla
        self.recibido = None

    async def responder(self, pregunta, instrucciones, busqueda_web=True):
        if self.falla:
            raise RuntimeError("la IA no responde")
        self.recibido = (pregunta, instrucciones)
        return RespuestaIA(texto="**Perfil**", fuentes=[Fuente("a.com", "https://a.com")])


@pytest.fixture
def config_ia(config, tmp_path):
    # Una sola skill: no hay elección automática (no se gasta una consulta en elegir).
    carpeta = tmp_path / "skills"
    carpeta.mkdir()
    (carpeta / "general.md").write_text(
        "---\nnombre: general\ndescripcion: todo\n---\nReglas de la skill", encoding="utf-8"
    )
    return config.model_copy(update={
        "modo_respuesta": "ia", "gemini_api_key": "clave", "carpeta_skills": str(carpeta),
    })


def test_modo_ia_responde_con_la_ia_y_la_skill(config_ia, enviados, monkeypatch):
    falso = ProveedorFalso()
    monkeypatch.setattr(procesador, "obtener_proveedor", lambda config: falso)

    asyncio.run(procesador.procesar_mensaje(mensaje("5491112345678"), config_ia))

    assert falso.recibido == ("hola", "Reglas de la skill")
    numero, texto = enviados[0]
    assert texto.startswith("*Perfil*")
    assert "https://a.com" in texto


def test_si_la_ia_falla_se_avisa_al_usuario(config_ia, enviados, monkeypatch):
    monkeypatch.setattr(procesador, "obtener_proveedor", lambda config: ProveedorFalso(falla=True))

    asyncio.run(procesador.procesar_mensaje(mensaje("5491112345678"), config_ia))

    assert enviados == [("5491112345678", procesador.MENSAJE_ERROR_IA)]


def test_no_autorizado_no_gasta_ia(config_ia, enviados, monkeypatch):
    falso = ProveedorFalso()
    monkeypatch.setattr(procesador, "obtener_proveedor", lambda config: falso)

    asyncio.run(procesador.procesar_mensaje(mensaje("5491199999999"), config_ia))

    assert falso.recibido is None
    assert enviados == []


def test_cuota_agotada_avisa_al_usuario_con_un_mensaje_claro(config_ia, enviados, monkeypatch):
    class ProveedorSinCuota:
        nombre = "falso"

        async def responder(self, pregunta, instrucciones, busqueda_web=True):
            raise ErrorCuotaIA("429")

    monkeypatch.setattr(procesador, "obtener_proveedor", lambda config: ProveedorSinCuota())

    asyncio.run(procesador.procesar_mensaje(mensaje("5491112345678"), config_ia))

    assert enviados == [("5491112345678", procesador.MENSAJE_CUOTA_IA)]


def test_ayuda_responde_sin_usar_la_ia(config_ia, enviados, monkeypatch):
    falso = ProveedorFalso()
    monkeypatch.setattr(procesador, "obtener_proveedor", lambda config: falso)

    m = MensajeEntrante(id="wamid.Y", numero="5491112345678", nombre="P", texto="/ayuda")
    asyncio.run(procesador.procesar_mensaje(m, config_ia))

    assert falso.recibido is None
    assert "/general" in enviados[0][1]
