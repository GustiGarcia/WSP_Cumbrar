"""Tests del enrutador de skills (comandos, /ayuda y elección automática)."""
import asyncio

import pytest

from app.config import Configuracion
from app.enrutador import buscar_por_comando, elegir_skill, es_comando_libre
from app.ia.base import ErrorCuotaIA, RespuestaIA
from app.skills import Skill

SKILLS = {
    "perfil": Skill("perfil", "Perfiles de empresas", "/perfil", "Reglas perfil", True),
    "reunion": Skill("reunion", "Resúmenes de reuniones", "/reunion", "Reglas reunión", False),
    "general": Skill("general", "Consultas generales", "/general", "Reglas general", True),
}


class ProveedorQueElige:
    """Proveedor falso: 'elige' devolviendo un texto fijo y anota cómo lo llamaron."""
    nombre = "falso"

    def __init__(self, respuesta="reunion", error=None):
        self.respuesta, self.error, self.llamadas = respuesta, error, []

    async def responder(self, pregunta, instrucciones, busqueda_web=True, historial=None, imagenes=None):
        self.llamadas.append({"pregunta": pregunta, "busqueda_web": busqueda_web})
        if self.error:
            raise self.error
        return RespuestaIA(texto=self.respuesta)


def config(**cambios):
    valores = dict(_env_file=None, whatsapp_token="t", whatsapp_phone_number_id="1",
                   whatsapp_verify_token="v", skill_por_defecto="general", skills_automatico=True)
    valores.update(cambios)
    return Configuracion(**valores)


def elegir(texto, proveedor, **cambios):
    return asyncio.run(elegir_skill(texto, SKILLS, config(**cambios), proveedor))


# ---------- Comandos ----------

def test_comando_elige_la_skill_y_saca_el_comando_de_la_consulta():
    e = buscar_por_comando("/perfil Acomat Mendoza", SKILLS)
    assert e.skill.nombre == "perfil"
    assert e.consulta == "Acomat Mendoza"
    assert e.como == "comando"


def test_comando_no_distingue_mayusculas():
    assert buscar_por_comando("/PERFIL acme", SKILLS).skill.nombre == "perfil"


def test_ayuda_lista_los_comandos():
    e = buscar_por_comando("/ayuda", SKILLS)
    assert e.skill is None
    assert "/perfil" in e.respuesta_directa and "/reunion" in e.respuesta_directa


def test_comando_sin_consulta_explica_como_usarlo():
    e = buscar_por_comando("/perfil", SKILLS)
    assert e.skill is None
    assert "Ejemplo: /perfil" in e.respuesta_directa


def test_comando_desconocido_muestra_la_ayuda():
    e = buscar_por_comando("/cualquiera algo", SKILLS)
    assert "No conozco el comando /cualquiera" in e.respuesta_directa


def test_texto_sin_barra_no_es_comando():
    assert buscar_por_comando("hola", SKILLS) is None


# ---------- Elección automática ----------

def test_sin_comando_la_ia_elige_sin_busqueda_web():
    proveedor = ProveedorQueElige(respuesta="reunion")
    e = elegir("resumime esta reunión: ...", proveedor)
    assert e.skill.nombre == "reunion"
    assert e.como == "automático"
    assert proveedor.llamadas[0]["busqueda_web"] is False   # elegir no gasta búsqueda web


def test_si_la_ia_contesta_algo_raro_usa_la_por_defecto():
    e = elegir("hola", ProveedorQueElige(respuesta="No sé, quizás perfil"))
    assert e.skill.nombre == "general"


def test_tolera_puntos_y_mayusculas_en_la_eleccion():
    assert elegir("x", ProveedorQueElige(respuesta=" Perfil.")).skill.nombre == "perfil"


def test_con_automatico_desactivado_no_consulta_a_la_ia():
    proveedor = ProveedorQueElige()
    e = elegir("hola", proveedor, skills_automatico=False)
    assert e.skill.nombre == "general" and e.como == "por defecto"
    assert proveedor.llamadas == []


def test_si_falla_la_eleccion_usa_la_por_defecto():
    e = elegir("hola", ProveedorQueElige(error=RuntimeError("caída")))
    assert e.skill.nombre == "general"


def test_sin_cuota_se_propaga_el_error():
    with pytest.raises(ErrorCuotaIA):
        elegir("hola", ProveedorQueElige(error=ErrorCuotaIA("429")))


# ---------- Memoria: conversación en curso ----------

def elegir_con_activa(texto, proveedor, activa):
    return asyncio.run(elegir_skill(texto, SKILLS, config(), proveedor, skill_activa=activa))


def test_con_conversacion_en_curso_sigue_la_misma_skill_sin_consultar_a_la_ia():
    proveedor = ProveedorQueElige(respuesta="general")
    e = elegir_con_activa("marketing digital", proveedor, activa="perfil")
    assert e.skill.nombre == "perfil" and e.como == "conversación"
    assert proveedor.llamadas == []


def test_un_comando_cambia_de_tema_aunque_haya_conversacion():
    e = elegir_con_activa("/reunion notas...", ProveedorQueElige(), activa="perfil")
    assert e.skill.nombre == "reunion" and e.como == "comando"


def test_nuevo_borra_la_conversacion():
    e = elegir_con_activa("/nuevo", ProveedorQueElige(), activa="perfil")
    assert e.como == "nuevo" and e.skill is None and "empezamos de cero" in e.respuesta_directa


def test_los_comandos_que_no_usan_la_ia_no_los_frena_el_tope():
    # /ayuda, /nuevo y /uso tienen que seguir funcionando con el límite alcanzado.
    for texto in ("/ayuda", "/help", "/nuevo", "/reset", "/uso", "/gasto", "  /UsO  "):
        assert es_comando_libre(texto), texto


def test_los_demas_mensajes_si_los_frena_el_tope():
    for texto in ("/perfil YPF", "hola", "", "/loquesea"):
        assert not es_comando_libre(texto), texto
