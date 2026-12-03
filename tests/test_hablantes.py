"""Tests de la identificación de hablantes ("Hablante A" -> "Laura")."""
import asyncio

from app.hablantes import (
    CARACTERES_PARA_IDENTIFICAR, aplicar_nombres, identificar_hablantes, leer_nombres,
    muestra_para_identificar,
)
from app.ia.base import RespuestaIA

TRANSCRIPCION = "Hablante A: Hola, soy Laura.\nHablante B: Perfecto, Laura; soy Martín."


class ProveedorQueResponde:
    nombre = "falso"

    def __init__(self, texto="{}", error=None):
        self.texto, self.error, self.llamadas = texto, error, []

    async def responder(self, pregunta, instrucciones, busqueda_web=True, historial=None, imagenes=None):
        self.llamadas.append({"pregunta": pregunta, "busqueda_web": busqueda_web})
        if self.error:
            raise self.error
        return RespuestaIA(texto=self.texto)


# ---------- Leer la respuesta de la IA ----------

def test_lee_el_json_con_los_nombres():
    assert leer_nombres('{"A": "Laura", "B": "Martín"}') == {"A": "Laura", "B": "Martín"}


def test_tolera_que_venga_entre_backticks_o_con_texto_alrededor():
    assert leer_nombres('```json\n{"A": "Laura"}\n```') == {"A": "Laura"}
    assert leer_nombres('Claro: {"A": "Laura"} listo') == {"A": "Laura"}


def test_respuesta_sin_json_o_invalida_no_rompe():
    assert leer_nombres("no pude identificar a nadie") == {}
    assert leer_nombres("{roto") == {}
    assert leer_nombres("") == {}
    assert leer_nombres("[1, 2]") == {}


def test_descarta_nombres_que_no_identifican():
    sucio = '{"A": "Laura", "B": "", "C": "No mencionado", "D": "desconocido", "E": "' + "x" * 50 + '"}'
    assert leer_nombres(sucio) == {"A": "Laura"}


# ---------- Reemplazo en la transcripción ----------

def test_reemplaza_las_etiquetas_por_los_nombres():
    texto = aplicar_nombres(TRANSCRIPCION, {"A": "Laura", "B": "Martín"})
    assert texto == "Laura: Hola, soy Laura.\nMartín: Perfecto, Laura; soy Martín."


def test_un_hablante_sin_identificar_queda_con_su_etiqueta():
    assert aplicar_nombres(TRANSCRIPCION, {"A": "Laura"}).startswith("Laura: Hola")
    assert "Hablante B:" in aplicar_nombres(TRANSCRIPCION, {"A": "Laura"})


def test_sin_nombres_el_texto_queda_igual():
    assert aplicar_nombres(TRANSCRIPCION, {}) == TRANSCRIPCION


def test_no_confunde_hablante_a_con_hablante_ab():
    texto = aplicar_nombres("Hablante AB: hola\nHablante A: chau", {"A": "Laura"})
    assert texto == "Hablante AB: hola\nLaura: chau"


# ---------- Consulta a la IA ----------

def test_identifica_sin_busqueda_web_y_recorta_el_texto():
    proveedor = ProveedorQueResponde('{"A": "Laura", "B": "Martín"}')
    largo = "\n".join(f"Hablante A: linea {i} " + "hola " * 20 for i in range(500))

    nombres = asyncio.run(identificar_hablantes(proveedor, largo))

    assert nombres == {"A": "Laura", "B": "Martín"}
    assert proveedor.llamadas[0]["busqueda_web"] is False
    assert len(proveedor.llamadas[0]["pregunta"]) <= CARACTERES_PARA_IDENTIFICAR + 100


# ---------- Qué trozo de la transcripción se le muestra a la IA ----------

def test_una_transcripcion_corta_va_entera():
    assert muestra_para_identificar(TRANSCRIPCION) == TRANSCRIPCION


def test_en_una_larga_se_toman_trozos_de_toda_la_reunion():
    # Las etiquetas con número aparecen recién al final: tienen que entrar igual.
    lineas = [f"Hablante A: bla {i} " + "x" * 60 for i in range(300)]
    lineas += ["Hablante B2: soy Martín, cierro la reunión."]
    muestra = muestra_para_identificar("\n".join(lineas))

    assert "Hablante B2: soy Martín" in muestra
    assert "[...]" in muestra                      # se ve que hay partes salteadas
    assert len(muestra) <= CARACTERES_PARA_IDENTIFICAR + 100


# ---------- Dentro del flujo del audio ----------

def test_el_flujo_pone_los_nombres_y_marca_la_transcripcion():
    import app.audio as audio
    from app.ia.transcripcion import Transcripcion

    t = Transcripcion(TRANSCRIPCION, True, 15.0, texto_con_tiempos="[00:00] " + TRANSCRIPCION.replace("\n", "\n[00:08] "))
    proveedor = ProveedorQueResponde('{"A": "Laura", "B": "Martín"}')

    nueva = asyncio.run(audio.ponerles_nombre(proveedor, t))

    assert nueva.hablantes_con_nombre is True
    assert nueva.texto.startswith("Laura: Hola")
    assert "[00:08] Martín:" in nueva.texto_con_tiempos
    assert t.texto == TRANSCRIPCION                      # la original no se modifica


def test_si_falla_la_identificacion_sigue_con_las_etiquetas():
    import app.audio as audio
    from app.ia.transcripcion import Transcripcion

    t = Transcripcion(TRANSCRIPCION, True, 15.0, texto_con_tiempos=TRANSCRIPCION)
    nueva = asyncio.run(audio.ponerles_nombre(ProveedorQueResponde(error=RuntimeError("caída")), t))

    assert nueva is t and nueva.hablantes_con_nombre is False
