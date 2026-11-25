"""
Tests del registro de uso: lo que se anota, el resumen del día y el costo.
La base SQLite se crea en una carpeta temporal de pytest.
"""
import asyncio
from datetime import date, datetime

import pytest

from app.ia.base import RespuestaIA
from app.uso import ProveedorContado, RegistroUso, Resumen, costo_estimado, texto_resumen

ANA = "5491111111111"
BETO = "5492222222222"
HOY = date(2026, 11, 25)
AYER = date(2026, 11, 24)


@pytest.fixture
def registro(tmp_path):
    return RegistroUso(str(tmp_path / "uso.sqlite"))


def anotar(registro, numero, dia=HOY, **datos):
    registro.registrar(numero, datos.pop("skill", "general"), momento=datetime(dia.year, dia.month, dia.day, 10),
                       **datos)


# ---------- Guardar y contar ----------

def test_la_base_se_crea_sola(tmp_path):
    archivo = tmp_path / "carpeta_nueva" / "uso.sqlite"
    RegistroUso(str(archivo))
    assert archivo.is_file()


def test_cuenta_las_consultas_del_dia(registro):
    anotar(registro, ANA)
    anotar(registro, ANA)
    anotar(registro, BETO)
    assert registro.consultas_del_dia(ANA, HOY) == 2
    assert registro.consultas_del_dia(BETO, HOY) == 1


def test_lo_de_ayer_no_cuenta_para_hoy(registro):
    anotar(registro, ANA, dia=AYER)
    assert registro.consultas_del_dia(ANA, HOY) == 0
    assert registro.consultas_del_dia(ANA, AYER) == 1


def test_quien_no_uso_nada_da_cero(registro):
    assert registro.consultas_del_dia("549999", HOY) == 0


# ---------- Resumen ----------

def test_resumen_de_una_persona_y_del_bot(registro):
    anotar(registro, ANA, tokens_entrada=1000, tokens_salida=200)
    anotar(registro, ANA, tipo="audio", tokens_entrada=5000, tokens_salida=800, segundos_audio=120)
    anotar(registro, BETO, tokens_entrada=300, tokens_salida=50)

    de_ana = registro.resumen_del_dia(ANA, HOY)
    assert (de_ana.consultas, de_ana.audios) == (2, 1)
    assert (de_ana.tokens_entrada, de_ana.tokens_salida, de_ana.tokens) == (6000, 1000, 7000)
    assert de_ana.segundos_audio == 120

    total = registro.resumen_del_dia(None, HOY)
    assert (total.consultas, total.tokens) == (3, 7350)


def test_resumen_de_un_dia_sin_uso(registro):
    vacio = registro.resumen_del_dia(None, HOY)
    assert (vacio.consultas, vacio.audios, vacio.tokens, vacio.segundos_audio) == (0, 0, 0, 0)


def test_un_error_de_la_base_no_corta_la_respuesta(registro, monkeypatch):
    # Si la base no se puede escribir, se avisa en el log pero el bot sigue contestando.
    monkeypatch.setattr(registro, "archivo", "/carpeta/que/no/existe/uso.sqlite")
    registro.registrar(ANA, "general")          # no tiene que levantar excepción
    assert registro.consultas_del_dia(ANA) == 0  # tampoco al leer: no se bloquea a nadie


# ---------- Costo ----------

def test_costo_con_los_precios_en_cero_es_cero():
    resumen = Resumen(tokens_entrada=1_000_000, tokens_salida=1_000_000, segundos_audio=600)
    assert costo_estimado(resumen, 0, 0, 0) == 0


def test_costo_suma_tokens_y_minutos_de_audio():
    resumen = Resumen(tokens_entrada=2_000_000, tokens_salida=1_000_000, segundos_audio=120)
    # 2 millones de entrada a 3 USD + 1 millón de salida a 15 USD + 2 minutos a 0,006 USD
    assert costo_estimado(resumen, 3.0, 15.0, 0.006) == pytest.approx(6 + 15 + 0.012)


# ---------- El mensaje de /uso ----------

def test_texto_de_uso_muestra_lo_propio_y_el_total():
    mio = Resumen(consultas=3, tokens_entrada=1000, tokens_salida=500)
    total = Resumen(consultas=10, tokens_entrada=8000, tokens_salida=2000)
    texto = texto_resumen(mio, total, costo=0.42, limite=20)
    assert "*Vos:* 3 de 20 consultas" in texto
    assert "*Todo el bot:* 10 consultas" in texto
    assert "USD 0.42" in texto


def test_texto_de_uso_sin_tope_ni_precios():
    texto = texto_resumen(Resumen(consultas=1), Resumen(consultas=1))
    assert "de 0 consultas" not in texto and "USD" not in texto


def test_un_dia_sin_consultas_lo_dice_y_no_muestra_ceros():
    # Si solo dice "0 consultas, 0 tokens" parece que el registro no funciona.
    texto = texto_resumen(Resumen(), Resumen())
    assert "Todavía no hay consultas hoy" in texto
    assert "este comando no se cuenta" in texto


def test_un_dia_sin_consultas_avisa_que_los_precios_estan_cargados():
    texto = texto_resumen(Resumen(), Resumen(), costo=0.0)
    assert "Precios cargados" in texto


def test_con_precios_el_costo_se_muestra_aunque_sea_cero():
    # Así se ve que los precios del .env se están leyendo.
    texto = texto_resumen(Resumen(consultas=1), Resumen(consultas=1), costo=0.0)
    assert "USD 0.0000" in texto


def test_un_costo_de_menos_de_un_centavo_se_muestra_con_cuatro_decimales():
    texto = texto_resumen(Resumen(consultas=1), Resumen(consultas=1), costo=0.0031)
    assert "USD 0.0031" in texto


def test_texto_de_uso_muestra_los_audios():
    mio = Resumen(consultas=2, audios=1, segundos_audio=150)
    assert "1 audio, 2 min" in texto_resumen(mio, mio)
    dos = Resumen(consultas=3, audios=2, segundos_audio=300)
    assert "2 audios, 5 min" in texto_resumen(dos, dos)


# ---------- El proveedor que cuenta los tokens ----------

class ProveedorFalso:
    nombre = "falso"

    async def responder(self, pregunta, instrucciones, busqueda_web=True, historial=None, imagenes=None):
        return RespuestaIA(texto="ok", tokens_entrada=100, tokens_salida=20)


def test_el_proveedor_contado_suma_todas_las_consultas():
    # En un audio se consulta varias veces (hablantes, resumen, tareas): si se contara
    # solo una, el costo del día quedaría muy por debajo del real.
    contado = ProveedorContado(ProveedorFalso())

    async def tres_consultas():
        for _ in range(3):
            await contado.responder("x", "y")

    asyncio.run(tres_consultas())
    assert (contado.consultas, contado.tokens_entrada, contado.tokens_salida) == (3, 300, 60)
    assert contado.nombre == "falso"


def test_el_proveedor_contado_devuelve_la_respuesta_tal_cual():
    contado = ProveedorContado(ProveedorFalso())
    respuesta = asyncio.run(contado.responder("x", "y"))
    assert respuesta.texto == "ok"


def test_el_contador_acepta_lo_mismo_que_la_interfaz():
    """
    ProveedorContado envuelve al proveedor, así que su responder() tiene que recibir
    exactamente los mismos parámetros que ProveedorIA.responder.

    Este test existe por un error real: se agregó "imagenes" a la interfaz y a los dos
    proveedores, pero no al contador, y las fotos fallaban con
    "got an unexpected keyword argument 'imagenes'" solo al correr de verdad.
    """
    from inspect import signature
    from app.ia.base import ProveedorIA

    de_la_interfaz = signature(ProveedorIA.responder).parameters
    del_contador = signature(ProveedorContado.responder).parameters
    assert list(de_la_interfaz) == list(del_contador)


def test_el_contador_pasa_las_imagenes_al_proveedor():
    recibido = {}

    class ProveedorQueMira:
        nombre = "falso"

        async def responder(self, pregunta, instrucciones, busqueda_web=True, historial=None, imagenes=None):
            recibido["imagenes"] = imagenes
            return RespuestaIA(texto="ok")

    contado = ProveedorContado(ProveedorQueMira())
    asyncio.run(contado.responder("¿qué dice?", "reglas", imagenes=["una foto"]))
    assert recibido["imagenes"] == ["una foto"]
