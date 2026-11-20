"""Tests de la memoria de conversación."""
from app.memoria import MAXIMO_CARACTERES_POR_MENSAJE, MemoriaConversaciones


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
