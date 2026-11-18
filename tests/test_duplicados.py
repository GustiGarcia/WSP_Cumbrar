"""Tests del registro de mensajes duplicados."""
from app.duplicados import RegistroDuplicados


class RelojFalso:
    """Reloj controlado a mano, para simular el paso del tiempo."""

    def __init__(self):
        self.ahora = 0.0

    def __call__(self):
        return self.ahora


def test_primera_vez_no_es_duplicado_y_la_segunda_si():
    registro = RegistroDuplicados()
    assert registro.es_duplicado("wamid.1") is False
    assert registro.es_duplicado("wamid.1") is True
    assert registro.es_duplicado("wamid.2") is False


def test_el_id_se_olvida_despues_del_ttl():
    reloj = RelojFalso()
    registro = RegistroDuplicados(ttl_segundos=60, reloj=reloj)
    registro.es_duplicado("wamid.1")

    reloj.ahora = 61
    assert registro.es_duplicado("wamid.1") is False


def test_respeta_el_maximo_guardado():
    registro = RegistroDuplicados(maximo=2)
    registro.es_duplicado("a")
    registro.es_duplicado("b")
    registro.es_duplicado("c")  # al entrar "c" se borra el más viejo ("a")
    assert registro.es_duplicado("a") is False
