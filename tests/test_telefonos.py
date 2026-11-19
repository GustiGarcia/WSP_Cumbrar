"""Tests del manejo de números de Argentina (549 / 54 / 15)."""
from app.telefonos import normalizar, quitar_15, solo_digitos, variantes_para_envio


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


def test_variantes_desde_numero_con_9_buenos_aires():
    assert variantes_para_envio("5491112345678") == [
        "5491112345678",   # tal como vino (con 9)
        "541112345678",    # sin 9
        "54111512345678",  # con 15, área de 2 dígitos (11)  <- el correcto para CABA
        "54111152345678",  # con 15, área de 3 dígitos
        "54111215345678",  # con 15, área de 4 dígitos
    ]


def test_variantes_desde_numero_sin_9():
    variantes = variantes_para_envio("541112345678")
    assert variantes[:2] == ["541112345678", "5491112345678"]
    assert "54111512345678" in variantes


def test_variantes_mendoza_incluye_el_formato_con_15():
    # Caso real: Meta solo aceptó 54 261 15 346-9521
    assert "54261153469521" in variantes_para_envio("5492613469521")
    assert normalizar("+54 9 261 346-9521") == "5492613469521"


def test_variantes_de_otro_pais_es_una_sola():
    assert variantes_para_envio("34600111222") == ["34600111222"]


def test_codigo_de_area_del_interior():
    # Córdoba (351): 54 9 351 123-4567
    assert normalizar("543511234567") == "5493511234567"
    assert variantes_para_envio("5493511234567")[:2] == ["5493511234567", "543511234567"]


def test_quitar_15_segun_el_largo_del_codigo_de_area():
    assert quitar_15("54111523456789") == "1123456789"    # CABA (11)
    assert quitar_15("54261153469521") == "2613469521"    # Mendoza (261)
    assert quitar_15("54295415123456") == "2954123456"    # Santa Rosa (2954)


def test_quitar_15_no_toca_otros_formatos():
    assert quitar_15("5492613469521") is None
    assert quitar_15("542613469521") is None
    assert quitar_15("34600111222") is None


def test_normalizar_con_15_da_lo_mismo_que_con_9():
    assert normalizar("+54 261 15 346-9521") == normalizar("+54 9 261 346-9521") == "5492613469521"
