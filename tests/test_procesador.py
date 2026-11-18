"""
Tests del procesador: a los autorizados se les responde y a los demás no.
enviar_texto se reemplaza por una función falsa (no se llama a Meta).
"""
import asyncio

import pytest

import app.procesador as procesador
from app.config import Configuracion
from app.meta_parser import MensajeEntrante


@pytest.fixture
def enviados(monkeypatch):
    """Reemplaza enviar_texto y devuelve la lista de (número, texto) "enviados"."""
    lista = []

    async def enviar_falso(config, numero, texto):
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
