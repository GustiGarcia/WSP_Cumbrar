"""Tests de la verificación de firma X-Hub-Signature-256."""
from app.seguridad import calcular_firma, firma_valida

SECRETO = "secreto-de-prueba"
CUERPO = b'{"object":"whatsapp_business_account"}'


def test_firma_correcta():
    cabecera = "sha256=" + calcular_firma(CUERPO, SECRETO)
    assert firma_valida(CUERPO, cabecera, SECRETO)


def test_firma_con_otro_secreto_es_invalida():
    cabecera = "sha256=" + calcular_firma(CUERPO, "otro-secreto")
    assert not firma_valida(CUERPO, cabecera, SECRETO)


def test_cuerpo_modificado_invalida_la_firma():
    cabecera = "sha256=" + calcular_firma(CUERPO, SECRETO)
    assert not firma_valida(CUERPO + b" ", cabecera, SECRETO)


def test_sin_cabecera_o_con_formato_incorrecto():
    assert not firma_valida(CUERPO, None, SECRETO)
    assert not firma_valida(CUERPO, "", SECRETO)
    assert not firma_valida(CUERPO, calcular_firma(CUERPO, SECRETO), SECRETO)  # falta "sha256="


def test_firma_en_mayusculas_igual_es_valida():
    # El hexadecimal de Meta viene en minúsculas, pero no dependemos de eso.
    cabecera = "sha256=" + calcular_firma(CUERPO, SECRETO).upper()
    assert firma_valida(CUERPO, cabecera, SECRETO)


def test_una_cabecera_con_caracteres_raros_se_rechaza_sin_romper():
    # Con texto, compare_digest largaría TypeError y eso sería un error 500
    # en vez de un rechazo limpio.
    assert not firma_valida(CUERPO, "sha256=ñoño", SECRETO)
