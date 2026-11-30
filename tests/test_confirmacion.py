"""
Tests de "confirmar antes de actuar": cómo se lee un sí o un no, y las
acciones que quedan esperando confirmación.
"""
from app.confirmacion import AccionPendiente, RegistroPendientes, leer_respuesta, limpiar


class RelojFalso:
    def __init__(self):
        self.ahora = 0.0

    def __call__(self):
        return self.ahora

    def adelantar(self, minutos):
        self.ahora += minutos * 60


# ---------- Leer la respuesta ----------

def test_las_formas_de_decir_que_si():
    for texto in ("sí", "si", "SI", "Dale", "ok", "Oka", "confirmo", "listo", "mandalo",
                  "de una", "  ¡Sí!  ", "sí, dale", "Perfecto"):
        assert leer_respuesta(texto) == "si", texto


def test_las_formas_de_decir_que_no():
    for texto in ("no", "No.", "cancelá", "cancela", "mejor no", "olvidalo", "pará",
                  "todavía no", "no gracias"):
        assert leer_respuesta(texto) == "no", texto


def test_un_mensaje_largo_no_es_una_respuesta():
    # "no sé si mandarlo" empieza con "no", pero NO es una negación: es otro mensaje.
    assert leer_respuesta("no sé si mandarlo, dejame pensarlo") == "otra"
    assert leer_respuesta("si querés después vemos lo del informe") == "otra"


def test_cualquier_otra_cosa_es_otra():
    for texto in ("", "   ", "hola", "/perfil YPF", "mandáselo a Laura mejor"):
        assert leer_respuesta(texto) == "otra", texto


def test_limpiar_saca_acentos_signos_y_mayusculas():
    assert limpiar("  ¡Sí, dale!  ") == "si dale"
    assert limpiar("¿NO?") == "no"


# ---------- El registro de pendientes ----------

def una_accion(tipo="reenviar"):
    return AccionPendiente(tipo=tipo, descripcion="¿Lo mando?", datos={"numero": "549"})


def test_guarda_y_devuelve_la_accion():
    registro = RegistroPendientes()
    registro.guardar("549", una_accion())
    assert registro.obtener("549").tipo == "reenviar"


def test_sin_nada_pendiente_no_hay_accion():
    assert RegistroPendientes().obtener("549") is None


def test_la_accion_se_vence_sola():
    # Que el bot ejecute media hora después algo que la persona dio por cancelado
    # sería peor que pedírselo de nuevo.
    reloj = RelojFalso()
    registro = RegistroPendientes(minutos=10, reloj=reloj)
    registro.guardar("549", una_accion())

    reloj.adelantar(9)
    assert registro.obtener("549") is not None
    reloj.adelantar(2)
    assert registro.obtener("549") is None


def test_olvidar_borra_la_accion():
    registro = RegistroPendientes()
    registro.guardar("549", una_accion())
    registro.olvidar("549")
    assert registro.obtener("549") is None


def test_cada_numero_tiene_la_suya():
    registro = RegistroPendientes()
    registro.guardar("549", una_accion("reenviar"))
    registro.guardar("548", una_accion("agendar"))
    assert registro.obtener("549").tipo == "reenviar"
    assert registro.obtener("548").tipo == "agendar"


def test_una_accion_nueva_reemplaza_a_la_anterior():
    # Una sola cosa pendiente por persona: si pide otra, la de antes ya no vale.
    registro = RegistroPendientes()
    registro.guardar("549", una_accion("reenviar"))
    registro.guardar("549", una_accion("agendar"))
    assert registro.obtener("549").tipo == "agendar"
