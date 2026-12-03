"""
Skills: instrucciones para la IA escritas en archivos Markdown.

Cada skill es un archivo .md en la carpeta skills/ con un encabezado
(entre dos líneas "---") y, abajo, las instrucciones:

    ---
    nombre: perfil
    descripcion: Arma el perfil de una empresa con fuentes.
    comando: /perfil              (opcional; por defecto "/" + nombre)
    busqueda_web: si              (opcional; "no" para skills que no buscan en la web)
    tareas: si                    (opcional; "si" para sacar tareas y mandar el .ics del calendario)
    ---
    Sos el asistente interno de una consultora...

Es el mismo formato que usan las skills de Claude (encabezado + instrucciones),
pero acá las lee nuestro bot. Para agregar una skill alcanza con crear otro
.md en la carpeta: no hay que tocar código.

Los archivos se leen en cada consulta, así los cambios se aplican sin reiniciar.
"""
import logging
import re
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)

SEPARADOR = "---"
# En las instrucciones de una skill, esta marca se reemplaza por la lista de comandos.
MARCA_SKILLS = "{{SKILLS_DISPONIBLES}}"
# Tope de la ficha de la consultora: va en CADA consulta, así que tiene que ser corta.
MAXIMO_FICHA = 4000
VALORES_SI = {"si", "sí", "true", "1", "yes"}


@dataclass
class Skill:
    nombre: str          # identificador corto, por ejemplo "perfil"
    descripcion: str     # para /ayuda y para que la IA elija la skill
    comando: str         # por ejemplo "/perfil"
    instrucciones: str   # el texto que recibe la IA
    busqueda_web: bool   # si esta skill necesita buscar en la web
    tareas: bool = False  # si de esta skill se sacan tareas para el calendario (ver app/tareas.py)


def separar_encabezado(texto: str) -> tuple[dict[str, str], str]:
    """
    Separa el encabezado (clave: valor) del resto del texto.
    Si el archivo no tiene encabezado, devuelve {} y el texto completo.
    """
    lineas = texto.strip().splitlines()
    if not lineas or lineas[0].strip() != SEPARADOR:
        return {}, texto.strip()

    datos = {}
    for indice, linea in enumerate(lineas[1:], start=1):
        if linea.strip() == SEPARADOR:
            cuerpo = "\n".join(lineas[indice + 1:]).strip()
            return datos, cuerpo
        if ":" in linea:
            clave, valor = linea.split(":", 1)
            datos[clave.strip().lower()] = valor.strip()

    # Encabezado sin cierre: lo tratamos como texto común.
    return {}, texto.strip()


def leer_skill(archivo: Path) -> Skill:
    """Lee un archivo .md y lo convierte en una Skill."""
    datos, instrucciones = separar_encabezado(archivo.read_text(encoding="utf-8"))
    if not instrucciones:
        raise ValueError(f"La skill está vacía: {archivo}")

    nombre = datos.get("nombre") or archivo.stem
    comando = datos.get("comando") or f"/{nombre}"
    if not comando.startswith("/"):
        comando = "/" + comando

    return Skill(
        nombre=nombre.lower(),
        descripcion=datos.get("descripcion", ""),
        comando=comando.lower(),
        instrucciones=instrucciones,
        busqueda_web=datos.get("busqueda_web", "si").lower() in VALORES_SI,
        tareas=datos.get("tareas", "no").lower() in VALORES_SI,
    )


def leer_ficha(ruta: str) -> str:
    """
    La ficha de la consultora (qué hace, servicios, clientes, tono): un Markdown que se
    suma a las instrucciones de TODAS las skills, para que respondan con contexto propio.
    Si no existe, se sigue sin ficha.
    """
    if not ruta:
        return ""
    archivo = Path(ruta)
    if not archivo.is_file():
        return ""
    contenido = archivo.read_text(encoding="utf-8")
    # Los comentarios <!-- ... --> son ayudas para quien edita la ficha: no van a la IA.
    contenido = re.sub(r"<!--.*?-->", "", contenido, flags=re.S)
    contenido = re.sub(r"\n{3,}", "\n\n", contenido).strip()
    if len(contenido) > MAXIMO_FICHA:
        log.warning("La ficha de la consultora tiene %d caracteres: se usan los primeros %d",
                    len(contenido), MAXIMO_FICHA)
        contenido = contenido[:MAXIMO_FICHA]
    return contenido


def lista_de_skills(skills: dict[str, "Skill"]) -> str:
    """La lista de comandos, para que la skill general pueda contar qué sabe hacer el bot."""
    return "\n".join(f"- {s.comando}: {s.descripcion}" for s in skills.values())


def completar_instrucciones(skills: dict[str, "Skill"], ficha: str) -> None:
    """
    Completa las instrucciones de cada skill:
    - {{SKILLS_DISPONIBLES}} se reemplaza por la lista real de comandos (así, si se
      agrega una skill, la general ya sabe que existe sin tocar nada);
    - si hay ficha de la consultora, se agrega al final como contexto.
    """
    lista = lista_de_skills(skills)
    for skill in skills.values():
        instrucciones = skill.instrucciones.replace(MARCA_SKILLS, lista)
        if ficha:
            instrucciones += (
                "\n\n## Contexto: la consultora\n"
                "Usalo para entender a quién respondés y de qué se habla. "
                "No lo cites como fuente de datos externos.\n\n" + ficha
            )
        skill.instrucciones = instrucciones


def cargar_skills(carpeta: str, archivo_ficha: str = "") -> dict[str, Skill]:
    """
    Lee todos los .md de la carpeta y devuelve {nombre: Skill}.
    Una skill con error no frena a las demás: se avisa en el log y se saltea.
    archivo_ficha: la ficha de la consultora que se suma a todas (ver leer_ficha).
    """
    ruta = Path(carpeta)
    if not ruta.is_dir():
        raise FileNotFoundError(f"No se encontró la carpeta de skills: {carpeta} (revisar CARPETA_SKILLS)")

    skills: dict[str, Skill] = {}
    for archivo in sorted(ruta.glob("*.md")):
        try:
            skill = leer_skill(archivo)
        except Exception as error:
            log.error("Skill con error, se ignora: %s (%s)", archivo.name, error)
            continue
        if skill.nombre in skills:
            log.warning("Skill repetida '%s' en %s: se ignora", skill.nombre, archivo.name)
            continue
        skills[skill.nombre] = skill

    if not skills:
        raise ValueError(f"No hay skills en {carpeta}")
    completar_instrucciones(skills, leer_ficha(archivo_ficha))
    return skills
