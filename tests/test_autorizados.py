"""Tests del filtro de números autorizados."""
import os

from app.autorizados import Autorizado, FiltroAutorizados, FuenteArchivo, leer_lineas

CONTENIDO = """\
# Lista de prueba
+54 9 11 1234-5678   # Ana (con 9 y con formato)
543511234567         # Beto (Córdoba, sin 9)

   # línea con espacios y comentario
34600111222          # alguien de España
"""


def crear_archivo(tmp_path, contenido=CONTENIDO):
    ruta = tmp_path / "autorizados.txt"
    ruta.write_text(contenido, encoding="utf-8")
    return ruta


class FuenteFija:
    """Fuente en memoria: muestra que el filtro funciona con cualquier fuente."""

    def __init__(self, numeros):
        self.numeros = {n: Autorizado(normalizado=n, escrito=n) for n in numeros}

    def obtener_numeros(self):
        return self.numeros


# ---------- Lectura de la lista ----------

def test_leer_lineas_ignora_comentarios_y_vacias_y_normaliza():
    numeros = leer_lineas(CONTENIDO.splitlines())
    assert set(numeros) == {"5491112345678", "5493511234567", "34600111222"}
    # también guarda cómo estaba escrito cada número (solo dígitos) y el nombre
    beto = numeros["5493511234567"]
    assert beto.escrito == "543511234567"
    assert beto.nombre == "Beto (Córdoba, sin 9)"


# ---------- Filtro ----------

def test_numero_autorizado_tal_como_lo_manda_meta(tmp_path):
    filtro = FiltroAutorizados(FuenteArchivo(str(crear_archivo(tmp_path))))
    assert filtro.esta_autorizado("5491112345678")


def test_autorizado_con_o_sin_9(tmp_path):
    # En la lista Beto está SIN 9; Meta lo manda CON 9. Tiene que coincidir igual.
    filtro = FiltroAutorizados(FuenteArchivo(str(crear_archivo(tmp_path))))
    assert filtro.esta_autorizado("5493511234567")
    assert filtro.esta_autorizado("543511234567")


def test_numero_no_autorizado(tmp_path):
    filtro = FiltroAutorizados(FuenteArchivo(str(crear_archivo(tmp_path))))
    assert not filtro.esta_autorizado("5491199999999")


def test_otro_pais(tmp_path):
    filtro = FiltroAutorizados(FuenteArchivo(str(crear_archivo(tmp_path))))
    assert filtro.esta_autorizado("+34 600 111 222")


def test_sin_archivo_nadie_esta_autorizado(tmp_path):
    filtro = FiltroAutorizados(FuenteArchivo(str(tmp_path / "no_existe.txt")))
    assert not filtro.esta_autorizado("5491112345678")


def test_archivo_vacio_nadie_esta_autorizado(tmp_path):
    filtro = FiltroAutorizados(FuenteArchivo(str(crear_archivo(tmp_path, ""))))
    assert not filtro.esta_autorizado("5491112345678")


def test_si_el_archivo_cambia_se_vuelve_a_leer(tmp_path):
    ruta = crear_archivo(tmp_path, "5491112345678\n")
    filtro = FiltroAutorizados(FuenteArchivo(str(ruta)))
    assert not filtro.esta_autorizado("5491187654321")

    # Agregamos a alguien sin reiniciar nada
    ruta.write_text("5491112345678\n5491187654321\n", encoding="utf-8")
    # Forzamos otra fecha de modificación (en Windows dos escrituras
    # seguidas pueden quedar con la misma fecha)
    fecha = os.path.getmtime(ruta) + 10
    os.utime(ruta, (fecha, fecha))

    assert filtro.esta_autorizado("5491187654321")


def test_el_filtro_funciona_con_cualquier_fuente():
    filtro = FiltroAutorizados(FuenteFija({"5491112345678"}))
    assert filtro.esta_autorizado("+54 11 1234-5678")
    assert not filtro.esta_autorizado("5491100000000")


# ---------- Formato con 15 (el que acepta Meta) ----------

def test_numero_escrito_con_15_queda_autorizado(tmp_path):
    filtro = FiltroAutorizados(FuenteArchivo(str(crear_archivo(tmp_path, "+54 261 15 346-9521  # Gus\n"))))
    # Meta manda el número con 9 y sin 15
    assert filtro.esta_autorizado("5492613469521")


def test_formato_envio_es_el_escrito_en_la_lista(tmp_path):
    filtro = FiltroAutorizados(FuenteArchivo(str(crear_archivo(tmp_path, "+54 261 15 346-9521\n"))))
    assert filtro.formato_envio("5492613469521") == "54261153469521"


def test_formato_envio_none_si_esta_escrito_como_llega_de_meta(tmp_path):
    filtro = FiltroAutorizados(FuenteArchivo(str(crear_archivo(tmp_path, "+54 9 261 346-9521\n"))))
    assert filtro.formato_envio("5492613469521") is None


def test_formato_envio_none_si_no_esta_autorizado(tmp_path):
    filtro = FiltroAutorizados(FuenteArchivo(str(crear_archivo(tmp_path, "+54 261 15 346-9521\n"))))
    assert filtro.formato_envio("5491199999999") is None


# ---------- Nombres ----------

def test_guarda_el_nombre_de_cada_persona(tmp_path):
    filtro = FiltroAutorizados(FuenteArchivo(str(crear_archivo(tmp_path))))
    assert filtro.nombre_de("5491112345678") == "Ana (con 9 y con formato)"
    assert filtro.nombre_de("549999999999") == ""


def test_buscar_por_nombre_sin_importar_mayusculas_ni_acentos(tmp_path):
    filtro = FiltroAutorizados(FuenteArchivo(str(crear_archivo(tmp_path))))
    assert [a.normalizado for a in filtro.buscar_por_nombre("ana")] == ["5491112345678"]
    assert [a.normalizado for a in filtro.buscar_por_nombre("CÓRDOBA")] == []   # no es una palabra del nombre
    assert [a.normalizado for a in filtro.buscar_por_nombre("Beto")] == ["5493511234567"]


def test_buscar_por_nombre_tambien_acepta_un_numero(tmp_path):
    filtro = FiltroAutorizados(FuenteArchivo(str(crear_archivo(tmp_path))))
    assert [a.normalizado for a in filtro.buscar_por_nombre("+54 11 1234-5678")] == ["5491112345678"]


def test_si_el_nombre_es_ambiguo_devuelve_todos(tmp_path):
    archivo = crear_archivo(tmp_path, """+54 9 11 1111-1111   # Laura Perez
+54 9 11 2222-2222   # Laura Gomez
""")
    filtro = FiltroAutorizados(FuenteArchivo(str(archivo)))
    # Dos Lauras: el bot tiene que pedir que aclaren, no elegir por su cuenta.
    assert len(filtro.buscar_por_nombre("Laura")) == 2
    assert len(filtro.buscar_por_nombre("Laura Gomez")) == 1


def test_buscar_un_nombre_que_no_esta_no_devuelve_nada(tmp_path):
    filtro = FiltroAutorizados(FuenteArchivo(str(crear_archivo(tmp_path))))
    assert filtro.buscar_por_nombre("Pedro") == []
    assert filtro.buscar_por_nombre("") == []
