"""Tests del manejo de números de Argentina (549 / 54)."""
from app.telefonos import normalizar, solo_digitos, variantes_para_envio


def test_solo_digitos():
    assert solo_digitos("+54 9 (11) 1234-5678") == "5491112345678"
    assert solo_digitos("") == ""


def test_normalizar_agrega_el_9_a_numeros_argentinos():
    assert normalizar("541112345678") == "5491112345678"


def test_normalizar_deja_igual_si_ya_tiene_9():
    assert normalizar("5491112345678") == "5491112345678"


def test_normalizar_con_y_sin_9_dan_lo_mismo():
    assert normalizar("+54 11 1234-5678") == normalizar("+54 9 11 1234-5678")


def test_normalizar_no_toca_otros_paises():
    assert normalizar("+34 600 111 222") == "34600111222"
    assert normalizar("15551234567") == "15551234567"


def test_variantes_desde_numero_con_9():
    assert variantes_para_envio("5491112345678") == ["5491112345678", "541112345678"]


def test_variantes_desde_numero_sin_9():
    assert variantes_para_envio("541112345678") == ["541112345678", "5491112345678"]


def test_variantes_de_otro_pais_es_una_sola():
    assert variantes_para_envio("34600111222") == ["34600111222"]


def test_codigo_de_area_del_interior():
    # Córdoba (351): 54 9 351 123-4567
    assert normalizar("543511234567") == "5493511234567"
    assert variantes_para_envio("5493511234567") == ["5493511234567", "543511234567"]
