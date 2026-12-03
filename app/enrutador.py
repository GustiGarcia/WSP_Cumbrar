"""
Enrutador de skills: decide qué skill usar para cada mensaje.

Orden de decisión:
    1. /ayuda               -> lista de skills (responde sin usar la IA)
    2. /nuevo               -> borra la memoria de la conversación
    3. /comando consulta    -> la skill de ese comando (por ejemplo "/perfil Acomat"): tema nuevo
    4. Sin comando y con una conversación en curso -> sigue con la MISMA skill
       (así, si el bot preguntó algo, la respuesta llega a la skill que preguntó)
    5. Sin comando y sin conversación -> si SKILLS_AUTOMATICO=true, la IA elige la skill
                               con una consulta corta y barata (sin búsqueda web)
    6. Si no se pudo elegir -> la skill por defecto (SKILL_POR_DEFECTO)
"""
import logging
from dataclasses import dataclass

from app.config import Configuracion
from app.ia.base import ErrorCuotaIA, ProveedorIA
from app.skills import Skill

log = logging.getLogger(__name__)

COMANDOS_AYUDA = {"/ayuda", "/help", "/start"}
COMANDOS_NUEVO = {"/nuevo", "/reset", "/borrar"}
COMANDOS_NOMBRES = {"/nombres", "/nombre", "/hablantes"}
# /uso se arma en el procesador, que es el que tiene el número y el registro.
COMANDOS_USO = {"/uso", "/consumo", "/gasto"}
# /mandar también: necesita la lista de autorizados y la conversación.
COMANDOS_MANDAR = {"/mandar", "/enviar", "/pasale", "/reenviar"}
# /planilla sí usa la IA (cuenta para el tope): arma un Excel en el procesador.
COMANDOS_PLANILLA = {"/planilla", "/excel", "/tabla"}
MENSAJE_NUEVO = "🧹 Listo, empezamos de cero. ¿En qué te ayudo? (/ayuda para ver los comandos)"


@dataclass
class Eleccion:
    skill: Skill | None                  # None cuando se responde directo (por ejemplo /ayuda)
    consulta: str                        # el texto que se le pasa a la IA (sin el comando)
    como: str                            # "comando", "conversación", "automático", "por defecto"...
    respuesta_directa: str | None = None


def es_comando_libre(texto: str) -> bool:
    """
    True para los comandos que no consultan a la IA (/ayuda, /nuevo, /uso, /nombres).
    El tope diario no los bloquea: quien llegó al límite igual tiene que poder
    pedir ayuda y ver su consumo.
    """
    comando = texto.strip().split(maxsplit=1)[0].lower() if texto.strip() else ""
    return comando in COMANDOS_AYUDA | COMANDOS_NUEVO | COMANDOS_USO | COMANDOS_NOMBRES


def texto_ayuda(skills: dict[str, Skill]) -> str:
    lineas = ["*Comandos disponibles:*"]
    for skill in skills.values():
        lineas.append(f"{skill.comando} — {skill.descripcion}")
    lineas += [
        "/nuevo — Empezar una conversación nueva (olvida lo anterior)",
        "/uso — Ver cuántas consultas y tokens se gastaron hoy",
        "/nombres A=Laura, B=Martín — Rehacer el acta del último audio con los nombres de cada hablante",
        "/planilla <qué> — Armarte un Excel (objetivos, plan de contenidos, tareas...). Solo, pasa a Excel mi última respuesta",
        "/mandar <nombre> — Reenviarle mi última respuesta a otra persona de la lista (te pido confirmación antes)",
        "",
        "También podés escribir sin comando y elijo la skill automáticamente. "
        "Si te hago una pregunta, contestame sin comando y sigo con el mismo tema.",
    ]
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

    if comando in COMANDOS_NUEVO:
        return Eleccion(None, "", "nuevo", MENSAJE_NUEVO)

    if comando in COMANDOS_NOMBRES:
        # La consulta son las asignaciones (A=Laura...). El procesador rehace el acta.
        return Eleccion(None, consulta, "nombres")

    if comando in COMANDOS_USO:
        # Sin respuesta_directa: la arma el procesador con el registro de uso.
        return Eleccion(None, "", "uso")

    if comando in COMANDOS_PLANILLA:
        # La consulta es qué planilla armar (puede venir vacía: la última respuesta).
        return Eleccion(None, consulta, "planilla")

    if comando in COMANDOS_MANDAR:
        # La consulta es a quién mandárselo. El procesador prepara el envío y
        # pide confirmación; acá no se manda nada.
        return Eleccion(None, consulta, "mandar")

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
                       proveedor: ProveedorIA, skill_activa: str | None = None) -> Eleccion:
    """skill_activa: la skill de la conversación en curso (memoria), si hay una."""
    por_comando = buscar_por_comando(texto, skills)
    if por_comando:
        return por_comando

    # Conversación en curso: seguimos con la misma skill (no se vuelve a elegir).
    if skill_activa in skills:
        return Eleccion(skills[skill_activa], texto, "conversación")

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
