"""
Enrutador de skills: decide qué skill usar para cada mensaje.

Orden de decisión:
    1. /ayuda               -> lista de skills (responde sin usar la IA)
    2. /comando consulta    -> la skill de ese comando (por ejemplo "/perfil Acomat")
    3. Sin comando          -> si SKILLS_AUTOMATICO=true, la IA elige la skill
                               con una consulta corta y barata (sin búsqueda web)
    4. Si no se pudo elegir -> la skill por defecto (SKILL_POR_DEFECTO)
"""
import logging
from dataclasses import dataclass

from app.config import Configuracion
from app.ia.base import ErrorCuotaIA, ProveedorIA
from app.skills import Skill

log = logging.getLogger(__name__)

COMANDOS_AYUDA = {"/ayuda", "/help", "/start"}


@dataclass
class Eleccion:
    skill: Skill | None                  # None cuando se responde directo (por ejemplo /ayuda)
    consulta: str                        # el texto que se le pasa a la IA (sin el comando)
    como: str                            # "comando", "automático" o "por defecto" (para los logs)
    respuesta_directa: str | None = None


def texto_ayuda(skills: dict[str, Skill]) -> str:
    lineas = ["*Comandos disponibles:*"]
    for skill in skills.values():
        lineas.append(f"{skill.comando} — {skill.descripcion}")
    lineas += ["", "También podés escribir sin comando y elijo la skill automáticamente."]
    return "\n".join(lineas)


def buscar_por_comando(texto: str, skills: dict[str, Skill]) -> Eleccion | None:
    """Si el mensaje empieza con "/", resuelve el comando. Si no, devuelve None."""
    if not texto.startswith("/"):
        return None

    partes = texto.split(maxsplit=1)
    comando = partes[0].lower()
    consulta = partes[1].strip() if len(partes) > 1 else ""

    if comando in COMANDOS_AYUDA:
        return Eleccion(None, "", "ayuda", texto_ayuda(skills))

    for skill in skills.values():
        if skill.comando == comando:
            if not consulta:
                # Comando solo, sin consulta: explicamos cómo usarlo.
                uso = f"*{skill.comando}*: {skill.descripcion}\nEjemplo: {skill.comando} <tu consulta>"
                return Eleccion(None, "", "comando", uso)
            return Eleccion(skill, consulta, "comando")

    return Eleccion(None, "", "comando desconocido",
                    f"No conozco el comando {comando}.\n\n{texto_ayuda(skills)}")


def instrucciones_para_elegir(skills: dict[str, Skill], por_defecto: str) -> str:
    opciones = "\n".join(f"- {s.nombre}: {s.descripcion}" for s in skills.values())
    return (
        "Clasificá el mensaje del usuario en UNA de estas opciones:\n"
        f"{opciones}\n\n"
        "Respondé SOLO con el nombre de la opción, en minúsculas, sin ningún otro texto. "
        f"Si ninguna corresponde, respondé: {por_defecto}"
    )


async def elegir_automatico(texto: str, skills: dict[str, Skill], por_defecto: str,
                            proveedor: ProveedorIA) -> str:
    """Le pide a la IA el nombre de la skill más adecuada (sin búsqueda web)."""
    respuesta = await proveedor.responder(
        texto, instrucciones_para_elegir(skills, por_defecto), busqueda_web=False
    )
    candidato = respuesta.texto.strip().lower().strip(".*`'\" ")
    return candidato if candidato in skills else por_defecto


async def elegir_skill(texto: str, skills: dict[str, Skill], config: Configuracion,
                       proveedor: ProveedorIA) -> Eleccion:
    por_comando = buscar_por_comando(texto, skills)
    if por_comando:
        return por_comando

    defecto = skills.get(config.skill_por_defecto) or next(iter(skills.values()))

    if config.skills_automatico and len(skills) > 1:
        try:
            nombre = await elegir_automatico(texto, skills, defecto.nombre, proveedor)
            return Eleccion(skills[nombre], texto, "automático")
        except ErrorCuotaIA:
            raise  # sin cuota, tampoco se va a poder responder: que lo maneje el procesador
        except Exception as error:
            log.warning("No se pudo elegir la skill automáticamente (%s): uso la por defecto", error)

    return Eleccion(defecto, texto, "por defecto")
