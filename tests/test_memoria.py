"""Tests de la memoria de conversación: la de RAM y la de archivo."""
import sqlite3
from datetime import datetime, timedelta

import pytest

from app.memoria import MAXIMO_CARACTERES_POR_MENSAJE, MemoriaConversaciones, MemoriaEnDisco


class RelojFalso:
    def __init__(self):
        self.ahora = 0.0

    def __call__(self):
        return self.ahora


def test_guarda_y_devuelve_la_conversacion():
    memoria = MemoriaConversaciones()
    memoria.guardar("549", "copy", "mejorame el título", "¿A qué cliente apuntan?")

    conversacion = memoria.obtener("549")
    assert conversacion.skill == "copy"
    assert [(t.rol, t.texto) for t in conversacion.historial] == [
        ("usuario", "mejorame el título"), ("asistente", "¿A qué cliente apuntan?")]


def test_cada_numero_tiene_su_conversacion():
    memoria = MemoriaConversaciones()
    memoria.guardar("549A", "copy", "a", "b")
    assert memoria.obtener("549B") is None


def test_se_olvida_despues_del_tiempo_sin_mensajes():
    reloj = RelojFalso()
    memoria = MemoriaConversaciones(minutos=30, reloj=reloj)
    memoria.guardar("549", "copy", "a", "b")

    reloj.ahora = 29 * 60
    assert memoria.obtener("549") is not None
    reloj.ahora = 29 * 60 + 31 * 60          # 31 minutos después del último uso
    assert memoria.obtener("549") is None


def test_guarda_solo_los_ultimos_mensajes():
    memoria = MemoriaConversaciones(maximo_mensajes=4)
    for i in range(5):
        memoria.guardar("549", "general", f"pregunta {i}", f"respuesta {i}")
    textos = [t.texto for t in memoria.obtener("549").historial]
    assert textos == ["pregunta 3", "respuesta 3", "pregunta 4", "respuesta 4"]


def test_cambiar_de_skill_empieza_de_cero():
    memoria = MemoriaConversaciones()
    memoria.guardar("549", "copy", "a", "b")
    memoria.guardar("549", "perfil", "c", "d")
    conversacion = memoria.obtener("549")
    assert conversacion.skill == "perfil" and len(conversacion.historial) == 2


def test_olvidar_y_textos_muy_largos():
    memoria = MemoriaConversaciones()
    memoria.guardar("549", "reunion", "x" * (MAXIMO_CARACTERES_POR_MENSAJE + 500), "ok")
    assert len(memoria.obtener("549").historial[0].texto) == MAXIMO_CARACTERES_POR_MENSAJE
    memoria.olvidar("549")
    assert memoria.obtener("549") is None


# ---------- La misma memoria, pero en un archivo ----------

class RelojDeFechas:
    """Un reloj de fechas que se puede adelantar, para probar el vencimiento."""

    def __init__(self):
        self.ahora = datetime(2026, 11, 26, 10, 0)

    def __call__(self):
        return self.ahora

    def adelantar(self, minutos):
        self.ahora += timedelta(minutes=minutos)


@pytest.fixture
def en_disco(tmp_path):
    return MemoriaEnDisco(str(tmp_path / "memoria.sqlite"), minutos=30, maximo_mensajes=4)


def test_en_disco_guarda_y_devuelve_la_conversacion(en_disco):
    en_disco.guardar("549", "copy", "mejorame el título", "¿A qué cliente apuntan?")

    conversacion = en_disco.obtener("549")
    assert conversacion.skill == "copy"
    assert [(t.rol, t.texto) for t in conversacion.historial] == [
        ("usuario", "mejorame el título"), ("asistente", "¿A qué cliente apuntan?")]


def test_la_conversacion_sobrevive_al_reinicio(tmp_path):
    # Es para lo que se hizo: reconstruir el contenedor no tiene que cortar el hilo.
    archivo = str(tmp_path / "memoria.sqlite")
    MemoriaEnDisco(archivo).guardar("549", "copy", "hola", "¿en qué te ayudo?")

    otra_vez = MemoriaEnDisco(archivo)          # como si el bot hubiera arrancado de nuevo
    assert otra_vez.obtener("549").historial[0].texto == "hola"


def test_en_disco_se_olvida_sola_y_borra_el_archivo(tmp_path):
    reloj = RelojDeFechas()
    memoria = MemoriaEnDisco(str(tmp_path / "memoria.sqlite"), minutos=30, reloj=reloj)
    memoria.guardar("549", "copy", "hola", "¿en qué te ayudo?")

    reloj.adelantar(31)
    assert memoria.obtener("549") is None

    # No solo deja de devolverla: la saca del archivo, que es lo que se acordó.
    with sqlite3.connect(tmp_path / "memoria.sqlite") as conexion:
        assert conexion.execute("SELECT COUNT(*) FROM conversaciones").fetchone()[0] == 0


def test_en_disco_cambiar_de_skill_empieza_de_cero(en_disco):
    en_disco.guardar("549", "copy", "uno", "dos")
    en_disco.guardar("549", "perfil", "tres", "cuatro")

    conversacion = en_disco.obtener("549")
    assert conversacion.skill == "perfil"
    assert [t.texto for t in conversacion.historial] == ["tres", "cuatro"]


def test_en_disco_guarda_solo_los_ultimos_mensajes(en_disco):
    for numero in range(5):
        en_disco.guardar("549", "copy", f"pregunta {numero}", f"respuesta {numero}")

    historial = en_disco.obtener("549").historial
    assert len(historial) == 4                   # maximo_mensajes del fixture
    assert historial[-1].texto == "respuesta 4"


def test_en_disco_corta_los_mensajes_muy_largos(en_disco):
    en_disco.guardar("549", "reunion", "a" * (MAXIMO_CARACTERES_POR_MENSAJE + 500), "ok")
    assert len(en_disco.obtener("549").historial[0].texto) == MAXIMO_CARACTERES_POR_MENSAJE


def test_en_disco_olvidar_borra_esa_conversacion(en_disco):
    en_disco.guardar("549", "copy", "hola", "chau")
    en_disco.guardar("548", "copy", "hola", "chau")

    en_disco.olvidar("549")
    assert en_disco.obtener("549") is None
    assert en_disco.obtener("548") is not None   # la de otro número no se toca


def test_en_disco_cada_numero_tiene_la_suya(en_disco):
    en_disco.guardar("549", "copy", "lo mío", "ok")
    en_disco.guardar("548", "perfil", "lo de otro", "ok")

    assert en_disco.obtener("549").skill == "copy"
    assert en_disco.obtener("548").skill == "perfil"


def test_los_acentos_se_guardan_bien(en_disco):
    en_disco.guardar("549", "copy", "¿cuánto sale la auditoría?", "Depende del tamaño")
    assert en_disco.obtener("549").historial[0].texto == "¿cuánto sale la auditoría?"


def test_si_la_base_falla_se_sigue_sin_memoria(en_disco):
    # Perder el contexto molesta; quedarse sin respuesta es peor.
    en_disco.archivo = "/carpeta/que/no/existe/memoria.sqlite"
    en_disco.guardar("549", "copy", "hola", "chau")     # no tiene que levantar excepción
    assert en_disco.obtener("549") is None


def test_una_memoria_ilegible_no_rompe(en_disco):
    en_disco.guardar("549", "copy", "hola", "chau")
    with sqlite3.connect(en_disco.archivo) as conexion:
        conexion.execute("UPDATE conversaciones SET historial = 'no es json'")
    assert en_disco.obtener("549") is None


def test_las_dos_memorias_tienen_la_misma_interfaz():
    # El procesador usa una o la otra según el .env, sin saber cuál es.
    from inspect import signature
    for metodo in ("obtener", "guardar", "olvidar"):
        de_ram = signature(getattr(MemoriaConversaciones, metodo)).parameters
        de_disco = signature(getattr(MemoriaEnDisco, metodo)).parameters
        assert list(de_ram) == list(de_disco), metodo
