"""
Tests del procesador: a los autorizados se les responde y a los demás no.
enviar_texto se reemplaza por una función falsa (no se llama a Meta).
"""
import asyncio
from datetime import date, timedelta

import pytest

import app.procesador as procesador
from app.config import Configuracion
from app.ia.base import ErrorCuotaIA, Fuente, RespuestaIA
from app.meta_parser import MensajeEntrante


@pytest.fixture(autouse=True)
def memoria_limpia():
    """Cada test arranca sin conversaciones guardadas y con su propio registro de uso."""
    procesador.obtener_memoria.cache_clear()
    procesador.obtener_registro.cache_clear()
    procesador.obtener_pendientes.cache_clear()
    yield
    procesador.obtener_memoria.cache_clear()
    procesador.obtener_registro.cache_clear()
    procesador.obtener_pendientes.cache_clear()


@pytest.fixture
def enviados(monkeypatch):
    """Reemplaza enviar_texto y devuelve la lista de (número, texto) "enviados"."""
    lista = []

    async def enviar_falso(config, numero, texto, formato_preferido=None):
        lista.append((numero, texto))
        return True

    monkeypatch.setattr(procesador, "enviar_texto", enviar_falso)
    return lista


@pytest.fixture
def config(tmp_path):
    archivo = tmp_path / "autorizados.txt"
    archivo.write_text("541112345678  # Ana, cargada sin 9\n", encoding="utf-8")
    return Configuracion(
        _env_file=None,
        whatsapp_token="token-falso",
        whatsapp_phone_number_id="123",
        whatsapp_verify_token="x",
        archivo_autorizados=str(archivo),
        # El registro de uso y la memoria van a una carpeta temporal, no a la del proyecto.
        archivo_uso=str(tmp_path / "uso.sqlite"),
        archivo_memoria=str(tmp_path / "memoria.sqlite"),
    )


def mensaje(numero):
    return MensajeEntrante(id="wamid.X", numero=numero, nombre="Prueba", texto="hola")


def test_autorizado_recibe_eco(config, enviados):
    asyncio.run(procesador.procesar_mensaje(mensaje("5491112345678"), config))
    assert enviados == [("5491112345678", "hola")]


def test_no_autorizado_no_recibe_nada(config, enviados):
    asyncio.run(procesador.procesar_mensaje(mensaje("5491199999999"), config))
    assert enviados == []


# ---------- Modo IA (con un proveedor falso) ----------

class ProveedorFalso:
    nombre = "falso"

    def __init__(self, falla=False):
        self.falla = falla
        self.recibido = None

    async def responder(self, pregunta, instrucciones, busqueda_web=True, historial=None, imagenes=None):
        if self.falla:
            raise RuntimeError("la IA no responde")
        self.recibido = (pregunta, instrucciones)
        return RespuestaIA(texto="**Perfil**", fuentes=[Fuente("a.com", "https://a.com")])


@pytest.fixture
def config_ia(config, tmp_path):
    # Una sola skill: no hay elección automática (no se gasta una consulta en elegir).
    carpeta = tmp_path / "skills"
    carpeta.mkdir()
    (carpeta / "general.md").write_text(
        "---\nnombre: general\ndescripcion: todo\n---\nReglas de la skill", encoding="utf-8"
    )
    return config.model_copy(update={
        "modo_respuesta": "ia", "gemini_api_key": "clave", "carpeta_skills": str(carpeta),
    })


def test_modo_ia_responde_con_la_ia_y_la_skill(config_ia, enviados, monkeypatch):
    falso = ProveedorFalso()
    monkeypatch.setattr(procesador, "obtener_proveedor", lambda config: falso)

    asyncio.run(procesador.procesar_mensaje(mensaje("5491112345678"), config_ia))

    pregunta, instrucciones = falso.recibido
    assert pregunta == "hola"
    # A las instrucciones de la skill se les agrega qué día es hoy (ver con_fecha_de_hoy).
    assert instrucciones.startswith("Reglas de la skill") and "Hoy es" in instrucciones
    numero, texto = enviados[0]
    assert texto.startswith("*Perfil*")
    assert "https://a.com" in texto


def test_si_la_ia_falla_se_avisa_al_usuario(config_ia, enviados, monkeypatch):
    monkeypatch.setattr(procesador, "obtener_proveedor", lambda config: ProveedorFalso(falla=True))

    asyncio.run(procesador.procesar_mensaje(mensaje("5491112345678"), config_ia))

    assert enviados == [("5491112345678", procesador.MENSAJE_ERROR_IA)]


def test_no_autorizado_no_gasta_ia(config_ia, enviados, monkeypatch):
    falso = ProveedorFalso()
    monkeypatch.setattr(procesador, "obtener_proveedor", lambda config: falso)

    asyncio.run(procesador.procesar_mensaje(mensaje("5491199999999"), config_ia))

    assert falso.recibido is None
    assert enviados == []


def test_cuota_agotada_avisa_al_usuario_con_un_mensaje_claro(config_ia, enviados, monkeypatch):
    class ProveedorSinCuota:
        nombre = "falso"

        async def responder(self, pregunta, instrucciones, busqueda_web=True, historial=None, imagenes=None):
            raise ErrorCuotaIA("429")

    monkeypatch.setattr(procesador, "obtener_proveedor", lambda config: ProveedorSinCuota())

    asyncio.run(procesador.procesar_mensaje(mensaje("5491112345678"), config_ia))

    assert enviados == [("5491112345678", procesador.MENSAJE_CUOTA_IA)]


def test_ayuda_responde_sin_usar_la_ia(config_ia, enviados, monkeypatch):
    falso = ProveedorFalso()
    monkeypatch.setattr(procesador, "obtener_proveedor", lambda config: falso)

    m = MensajeEntrante(id="wamid.Y", numero="5491112345678", nombre="P", texto="/ayuda")
    asyncio.run(procesador.procesar_mensaje(m, config_ia))

    assert falso.recibido is None
    assert "/general" in enviados[0][1]


# ---------- Memoria de conversación ----------

class ProveedorConMemoria:
    """Contesta según la pregunta y anota el historial que recibe."""
    nombre = "falso"

    def __init__(self):
        self.llamadas = []

    async def responder(self, pregunta, instrucciones, busqueda_web=True, historial=None, imagenes=None):
        self.llamadas.append({"pregunta": pregunta, "instrucciones": instrucciones,
                              "historial": [(t.rol, t.texto) for t in (historial or [])]})
        if "título" in pregunta:
            return RespuestaIA(texto="¿A qué tipo de cliente apuntan?", pidio_busqueda=False, busco_en_web=False)
        return RespuestaIA(texto="Tres títulos nuevos", pidio_busqueda=False, busco_en_web=False)


@pytest.fixture
def config_dos_skills(config, tmp_path):
    carpeta = tmp_path / "skills"
    carpeta.mkdir()
    (carpeta / "general.md").write_text(
        "---\nnombre: general\ndescripcion: todo\n---\nReglas general", encoding="utf-8")
    (carpeta / "copy.md").write_text(
        "---\nnombre: copy\ndescripcion: textos\nbusqueda_web: no\n---\nReglas copy", encoding="utf-8")
    return config.model_copy(update={
        "modo_respuesta": "ia", "gemini_api_key": "clave", "carpeta_skills": str(carpeta),
        "skills_automatico": False,
    })


def enviar(texto, config):
    m = MensajeEntrante(id="w-" + texto[:10], numero="5491112345678", nombre="P", texto=texto)
    asyncio.run(procesador.procesar_mensaje(m, config))


def test_caso_de_la_captura_la_respuesta_sigue_en_la_misma_skill(config_dos_skills, enviados, monkeypatch):
    falso = ProveedorConMemoria()
    monkeypatch.setattr(procesador, "obtener_proveedor", lambda config: falso)

    enviar("/copy mejorame este título: Soluciones integrales", config_dos_skills)
    enviar("marketing digital", config_dos_skills)

    segunda = falso.llamadas[1]
    assert segunda["instrucciones"].startswith("Reglas copy")             # siguió con copy, no fue a general
    assert segunda["historial"] == [
        ("usuario", "mejorame este título: Soluciones integrales"),
        ("asistente", "¿A qué tipo de cliente apuntan?"),
    ]
    assert enviados[-1][1] == "Tres títulos nuevos"


def test_nuevo_borra_la_memoria(config_dos_skills, enviados, monkeypatch):
    falso = ProveedorConMemoria()
    monkeypatch.setattr(procesador, "obtener_proveedor", lambda config: falso)

    enviar("/copy mejorame este título", config_dos_skills)
    enviar("/nuevo", config_dos_skills)
    enviar("marketing digital", config_dos_skills)

    assert "empezamos de cero" in enviados[1][1]
    ultima = falso.llamadas[-1]
    assert ultima["instrucciones"].startswith("Reglas general") and ultima["historial"] == []


def test_un_comando_nuevo_no_arrastra_la_conversacion_anterior(config_dos_skills, enviados, monkeypatch):
    falso = ProveedorConMemoria()
    monkeypatch.setattr(procesador, "obtener_proveedor", lambda config: falso)

    enviar("/copy mejorame este título", config_dos_skills)
    enviar("/general otra cosa", config_dos_skills)

    assert falso.llamadas[-1]["historial"] == []


# ---------- Audio: el resumen primero y después el .txt ----------

def test_audio_manda_el_resumen_y_despues_el_archivo(config_ia, enviados, monkeypatch):
    from app.respuestas import Adjunto, Respuesta
    orden = []

    async def responder_audio_falso(mensaje, config, proveedor_ia, avisar, recordar=None):
        return Respuesta("Resumen", [Adjunto("transcripcion.txt", b"texto", "text/plain", "Leyenda")])

    async def enviar_texto_falso(config, numero, texto, formato_preferido=None):
        orden.append(("texto", texto))

    async def enviar_documento_falso(config, numero, contenido, nombre, mime, leyenda="", formato_preferido=None):
        orden.append(("documento", nombre))

    monkeypatch.setattr(procesador, "responder_audio", responder_audio_falso)
    monkeypatch.setattr(procesador, "enviar_texto", enviar_texto_falso)
    monkeypatch.setattr(procesador, "enviar_documento", enviar_documento_falso)

    m = MensajeEntrante(id="wamid.A", numero="5491112345678", nombre="P", texto="", tipo="audio", media_id="X")
    asyncio.run(procesador.procesar_mensaje(m, config_ia))

    assert orden == [("texto", "Resumen"), ("documento", "transcripcion.txt")]


def test_si_falla_el_archivo_avisa_con_un_mensaje(config_ia, monkeypatch):
    from app.respuestas import Adjunto, Respuesta
    textos = []

    async def responder_audio_falso(mensaje, config, proveedor_ia, avisar, recordar=None):
        return Respuesta("Resumen", [Adjunto("t.txt", b"x", "text/plain")])

    async def enviar_texto_falso(config, numero, texto, formato_preferido=None):
        textos.append(texto)

    async def enviar_documento_roto(*args, **kwargs):
        raise RuntimeError("Meta no aceptó el archivo")

    monkeypatch.setattr(procesador, "responder_audio", responder_audio_falso)
    monkeypatch.setattr(procesador, "enviar_texto", enviar_texto_falso)
    monkeypatch.setattr(procesador, "enviar_documento", enviar_documento_roto)

    m = MensajeEntrante(id="wamid.B", numero="5491112345678", nombre="P", texto="", tipo="audio", media_id="X")
    asyncio.run(procesador.procesar_mensaje(m, config_ia))

    assert textos == ["Resumen", procesador.MENSAJE_ERROR_ARCHIVO]


# ---------- Tareas al calendario desde un mensaje de texto ----------
# El caso de la prueba real: se mandaron las notas escritas, no un audio, y la
# skill de reuniones tiene "tareas: si", así que también tiene que armar el .ics.

@pytest.fixture
def config_skill_con_tareas(config, tmp_path):
    carpeta = tmp_path / "skills"
    carpeta.mkdir()
    (carpeta / "reunion.md").write_text(
        "---\nnombre: reunion\ndescripcion: reuniones\nbusqueda_web: no\ntareas: si\n---\nReglas reunion",
        encoding="utf-8")
    return config.model_copy(update={
        "modo_respuesta": "ia", "gemini_api_key": "clave", "carpeta_skills": str(carpeta),
    })


class ProveedorQueDevuelveTareas:
    nombre = "falso"

    async def responder(self, pregunta, instrucciones, busqueda_web=True, historial=None, imagenes=None):
        if "tareas pendientes" in instrucciones:
            fecha = (date.today() + timedelta(days=3)).isoformat()
            return RespuestaIA(texto=f'[{{"titulo": "Mandar la propuesta", "responsable": "Martín",'
                                     f' "fecha": "{fecha}"}}]')
        return RespuestaIA(texto="*Resumen de reunión*")


def test_un_mensaje_de_texto_a_la_skill_de_reuniones_tambien_saca_las_tareas(
        config_skill_con_tareas, enviados, monkeypatch):
    monkeypatch.setattr(procesador, "obtener_proveedor", lambda config: ProveedorQueDevuelveTareas())

    enviar("Martín manda la propuesta el viernes", config_skill_con_tareas)

    assert "*📅 Tareas detectadas*" in enviados[0][1]
    assert "1. Martín — Mandar la propuesta" in enviados[0][1]
    assert "https://calendar.google.com" in enviados[0][1]


def test_desde_texto_con_tareas_archivo_ics_tambien_va_el_archivo(
        config_skill_con_tareas, enviados, monkeypatch):
    documentos = []
    monkeypatch.setattr(procesador, "obtener_proveedor", lambda config: ProveedorQueDevuelveTareas())

    async def enviar_documento_falso(config, numero, contenido, nombre, mime, leyenda="", formato_preferido=None):
        documentos.append((nombre, contenido))

    monkeypatch.setattr(procesador, "enviar_documento", enviar_documento_falso)

    enviar("Martín manda la propuesta el viernes",
           config_skill_con_tareas.model_copy(update={"tareas_archivo_ics": True}))

    assert documentos[0][0].endswith(".ics") and b"BEGIN:VCALENDAR" in documentos[0][1]


def test_una_skill_sin_tareas_no_manda_calendario(config_ia, enviados, monkeypatch):
    documentos = []
    monkeypatch.setattr(procesador, "obtener_proveedor", lambda config: ProveedorQueDevuelveTareas())

    async def enviar_documento_falso(*args, **kwargs):
        documentos.append(args)

    monkeypatch.setattr(procesador, "enviar_documento", enviar_documento_falso)

    enviar("hola", config_ia)   # la skill "general" no declara "tareas: si"

    assert "Tareas detectadas" not in enviados[0][1] and documentos == []


# ---------- Registro de uso y tope diario ----------

class ProveedorQueCuenta:
    nombre = "falso"

    def __init__(self):
        self.llamadas = 0

    async def responder(self, pregunta, instrucciones, busqueda_web=True, historial=None, imagenes=None):
        self.llamadas += 1
        return RespuestaIA(texto="respuesta", tokens_entrada=100, tokens_salida=20)


def test_se_anota_el_uso_con_los_tokens_de_todas_las_consultas(config_ia, enviados, monkeypatch):
    falso = ProveedorQueCuenta()
    monkeypatch.setattr(procesador, "obtener_proveedor", lambda config: falso)

    enviar("hola", config_ia)

    registro = procesador.obtener_registro(config_ia.archivo_uso)
    resumen = registro.resumen_del_dia("5491112345678")
    assert resumen.consultas == 1
    # Una sola skill: no hay consulta para elegirla, así que son los tokens de la respuesta.
    assert (resumen.tokens_entrada, resumen.tokens_salida) == (100, 20)


def test_el_tope_corta_las_consultas_del_dia(config_ia, enviados, monkeypatch):
    falso = ProveedorQueCuenta()
    monkeypatch.setattr(procesador, "obtener_proveedor", lambda config: falso)
    config = config_ia.model_copy(update={"limite_consultas_dia": 2})

    enviar("una", config)
    enviar("dos", config)
    enviar("tres", config)

    assert falso.llamadas == 2                                   # la tercera no llegó a la IA
    assert "límite de 2 consultas por día" in enviados[2][1]


def test_con_el_tope_alcanzado_los_comandos_siguen_funcionando(config_ia, enviados, monkeypatch):
    falso = ProveedorQueCuenta()
    monkeypatch.setattr(procesador, "obtener_proveedor", lambda config: falso)
    config = config_ia.model_copy(update={"limite_consultas_dia": 1})

    enviar("una", config)
    enviar("/ayuda", config)
    enviar("/uso", config)

    assert "Comandos disponibles" in enviados[1][1]
    assert "Uso de hoy" in enviados[2][1]


def test_uso_muestra_el_consumo_y_no_gasta_una_consulta(config_ia, enviados, monkeypatch):
    falso = ProveedorQueCuenta()
    monkeypatch.setattr(procesador, "obtener_proveedor", lambda config: falso)

    enviar("hola", config_ia)
    enviar("/uso", config_ia)

    assert falso.llamadas == 1                                   # /uso no consulta a la IA
    texto = enviados[1][1]
    assert "*📊 Uso de hoy*" in texto
    assert "*Vos:* 1 consulta" in texto and "120 tokens" in texto


def test_sin_tope_configurado_no_se_corta_nada(config_ia, enviados, monkeypatch):
    falso = ProveedorQueCuenta()
    monkeypatch.setattr(procesador, "obtener_proveedor", lambda config: falso)

    for numero in range(5):
        enviar(f"consulta {numero}", config_ia)

    assert falso.llamadas == 5


def test_una_imagen_pasa_por_el_contador_y_llega_al_proveedor(config_ia, enviados, monkeypatch):
    """
    El camino completo de una foto: procesador -> ProveedorContado -> proveedor.
    Los tests de app/imagenes.py usan un proveedor falso directo, así que no
    pasaban por el contador; por eso un parámetro que le faltaba al contador
    solo se vio al mandar una foto de verdad.
    """
    import app.imagenes as imagenes
    recibido = {}

    class ProveedorQueMira:
        nombre = "falso"

        async def responder(self, pregunta, instrucciones, busqueda_web=True, historial=None, imagenes=None):
            recibido["imagenes"] = imagenes
            return RespuestaIA(texto="una factura", tokens_entrada=400, tokens_salida=30)

    async def descargar(config, media_id, tamanio_maximo):
        return b"\xff\xd8\xff\xe0 foto", "image/jpeg"

    monkeypatch.setattr(procesador, "obtener_proveedor", lambda config: ProveedorQueMira())
    monkeypatch.setattr(imagenes, "descargar_media", descargar)

    m = MensajeEntrante(id="wamid.IMG", numero="5491112345678", nombre="P", texto="¿cuánto es?",
                        tipo="imagen", media_id="X", mime="image/jpeg")
    asyncio.run(procesador.procesar_mensaje(m, config_ia))

    assert recibido["imagenes"][0].mime == "image/jpeg"
    assert "una factura" in enviados[-1][1]
    # Y el consumo quedó anotado como imagen
    resumen = procesador.obtener_registro(config_ia.archivo_uso).resumen_del_dia("5491112345678")
    assert (resumen.consultas, resumen.tokens_entrada) == (1, 400)


def test_con_el_tope_alcanzado_no_se_gasta_ni_en_elegir_la_skill(config_dos_skills, enviados, monkeypatch):
    """
    Elegir la skill automáticamente ya es una consulta a la IA. Si el tope se
    mirara después, quien llegó al límite seguiría gastando en cada mensaje.
    """
    falso = ProveedorQueCuenta()
    monkeypatch.setattr(procesador, "obtener_proveedor", lambda config: falso)
    config = config_dos_skills.model_copy(update={"limite_consultas_dia": 1, "skills_automatico": True})

    enviar("una consulta", config)      # esta gasta: elegir la skill + responder
    gastado = falso.llamadas
    enviar("otra consulta", config)     # esta ya no tiene que llegar a la IA

    assert falso.llamadas == gastado
    assert "límite de 1 consultas por día" in enviados[-1][1]


# ---------- Confirmar antes de actuar: /mandar ----------
# La regla del proyecto: nada sale para afuera sin un "sí". Estos tests
# comprueban sobre todo lo que NO pasa.

@pytest.fixture
def config_equipo(config, tmp_path):
    """Dos personas en la lista, con nombre, y una skill."""
    archivo = tmp_path / "equipo.txt"
    archivo.write_text("+54 9 11 1234-5678   # Gus\n"
                       "54 261 15 346-9999   # Laura Perez\n", encoding="utf-8")
    carpeta = tmp_path / "skills"
    carpeta.mkdir()
    (carpeta / "general.md").write_text(
        "---\nnombre: general\ndescripcion: todo\n---\nReglas", encoding="utf-8")
    return config.model_copy(update={
        "modo_respuesta": "ia", "gemini_api_key": "clave", "carpeta_skills": str(carpeta),
        "archivo_autorizados": str(archivo),
    })


@pytest.fixture
def enviados_a(monkeypatch):
    """Lista de (número, texto) de TODO lo enviado, a quien sea."""
    lista = []

    async def enviar_falso(config, numero, texto, formato_preferido=None):
        lista.append((numero, texto))
        return True

    monkeypatch.setattr(procesador, "enviar_texto", enviar_falso)
    return lista


def conversar(textos, config, numero="5491112345678"):
    for texto in textos:
        m = MensajeEntrante(id="w-" + texto[:12], numero=numero, nombre="Gus", texto=texto)
        asyncio.run(procesador.procesar_mensaje(m, config))


def test_mandar_no_manda_nada_hasta_que_se_confirma(config_equipo, enviados_a, monkeypatch):
    monkeypatch.setattr(procesador, "obtener_proveedor", lambda config: ProveedorQueCuenta())

    conversar(["hola", "/mandar Laura"], config_equipo)

    # Todo lo enviado fue a quien escribió: a Laura no le llegó nada todavía.
    assert {numero for numero, _ in enviados_a} == {"5491112345678"}
    assert "Le voy a mandar esto a *Laura Perez*" in enviados_a[-1][1]
    assert "¿Lo mando?" in enviados_a[-1][1]


def test_recien_con_el_si_se_manda(config_equipo, enviados_a, monkeypatch):
    monkeypatch.setattr(procesador, "obtener_proveedor", lambda config: ProveedorQueCuenta())

    conversar(["hola", "/mandar Laura", "dale"], config_equipo)

    a_laura = [texto for numero, texto in enviados_a if numero == "5492613469999"]
    assert len(a_laura) == 1
    assert a_laura[0].startswith("📨 *De parte de Gus:*")
    assert "respuesta" in a_laura[0]                       # el texto que había contestado el bot
    assert "se lo mandé a *Laura Perez*" in enviados_a[-1][1]


def test_con_un_no_no_se_manda(config_equipo, enviados_a, monkeypatch):
    monkeypatch.setattr(procesador, "obtener_proveedor", lambda config: ProveedorQueCuenta())

    conversar(["hola", "/mandar Laura", "no"], config_equipo)

    assert not [t for numero, t in enviados_a if numero == "5492613469999"]
    assert enviados_a[-1][1] == procesador.MENSAJE_CANCELADO


def test_si_contesta_otra_cosa_se_cancela_y_sigue(config_equipo, enviados_a, monkeypatch):
    # Ante la duda, NO se actúa.
    monkeypatch.setattr(procesador, "obtener_proveedor", lambda config: ProveedorQueCuenta())

    conversar(["hola", "/mandar Laura", "mejor armame un resumen"], config_equipo)

    assert not [t for numero, t in enviados_a if numero == "5492613469999"]
    textos = [t for _, t in enviados_a]
    assert procesador.MENSAJE_CANCELADO_POR_OTRO in textos
    assert textos[-1] == "respuesta"                       # el mensaje siguió su camino normal


def test_un_si_despues_de_que_vencio_no_manda(config_equipo, enviados_a, monkeypatch):
    monkeypatch.setattr(procesador, "obtener_proveedor", lambda config: ProveedorQueCuenta())
    conversar(["hola", "/mandar Laura"], config_equipo)

    # Se envejece la acción pendiente a mano, para no esperar 10 minutos reales.
    registro = procesador.pendientes_de(config_equipo)
    registro._pendientes["5491112345678"].momento -= 3600

    conversar(["dale"], config_equipo)
    assert not [t for numero, t in enviados_a if numero == "5492613469999"]


def test_mandar_sin_nombre_explica_como_se_usa(config_equipo, enviados_a, monkeypatch):
    monkeypatch.setattr(procesador, "obtener_proveedor", lambda config: ProveedorQueCuenta())
    conversar(["hola", "/mandar"], config_equipo)
    assert enviados_a[-1][1] == procesador.MENSAJE_MANDAR_USO


def test_no_se_puede_mandar_a_alguien_que_no_esta_en_la_lista(config_equipo, enviados_a, monkeypatch):
    monkeypatch.setattr(procesador, "obtener_proveedor", lambda config: ProveedorQueCuenta())
    conversar(["hola", "/mandar Pedro"], config_equipo)
    assert "No encontré a «Pedro»" in enviados_a[-1][1]


def test_sin_nada_que_mandar_lo_dice(config_equipo, enviados_a, monkeypatch):
    monkeypatch.setattr(procesador, "obtener_proveedor", lambda config: ProveedorQueCuenta())
    conversar(["/mandar Laura"], config_equipo)            # sin consulta previa
    assert enviados_a[-1][1] == procesador.MENSAJE_SIN_NADA_QUE_MANDAR
