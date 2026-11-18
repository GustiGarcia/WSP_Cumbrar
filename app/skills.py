"""
Carga de "skills": instrucciones para la IA escritas en un archivo Markdown.

Separar las instrucciones del código permite que alguien que no programa
ajuste cómo responde el bot (reglas, formato, tono) editando un .md.
Se lee el archivo en cada consulta, así los cambios se aplican sin reiniciar.
"""
from pathlib import Path


def cargar_skill(ruta: str) -> str:
    archivo = Path(ruta)
    if not archivo.is_file():
        raise FileNotFoundError(f"No se encontró la skill: {ruta} (revisar ARCHIVO_SKILL en el .env)")
    contenido = archivo.read_text(encoding="utf-8").strip()
    if not contenido:
        raise ValueError(f"La skill está vacía: {ruta}")
    return contenido
