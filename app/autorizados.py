"""
Filtro de números autorizados.

Solo las personas de la lista pueden usar el bot. A los demás no se les
responde nada (ni siquiera "no autorizado"), para no confirmar que el
número es un bot.

DISEÑO
------
Separamos DE DÓNDE sale la lista (la "fuente") de CÓMO se usa (el "filtro"):

    FiltroAutorizados  --usa-->  FuenteAutorizados
                                   ├─ FuenteArchivo        (hoy: data/autorizados.txt)
                                   └─ FuenteGoogleSheets   (más adelante)

Para pasar a Google Sheets solo hay que escribir otra clase con el método
obtener_numeros(); el filtro y el resto del código no cambian.

Todos los números se guardan "normalizados" (ver app/telefonos.py), así
"+54 11 1234-5678" y "5491112345678" cuentan como el mismo número.
"""
import logging
import os
import unicodedata
from dataclasses import dataclass
from typing import Protocol

from app.telefonos import normalizar, solo_digitos

log = logging.getLogger(__name__)


@dataclass
class Autorizado:
    """Una persona de la lista."""
    normalizado: str     # forma única del número, para comparar (ver app/telefonos.py)
    escrito: str         # el número como está en el archivo (solo dígitos), que es el formato que acepta Meta
    nombre: str = ""     # lo que viene después del "#" en la línea


class FuenteAutorizados(Protocol):
    """Cualquier fuente de números autorizados tiene que tener este método."""

    def obtener_numeros(self) -> dict[str, Autorizado]:
        """
        Devuelve los autorizados como diccionario: número normalizado -> Autorizado.
        El normalizado sirve para comparar; el escrito, para enviar en el formato
        que acepta Meta (ver formato_envio); el nombre, para poder decir
        "se lo mando a Laura" sin que nadie escriba un número.
        """
        ...


def leer_lineas(lineas: list[str]) -> dict[str, Autorizado]:
    """
    Convierte las líneas de la lista en {normalizado: Autorizado}.

    Formato aceptado (una persona por línea):
        # comentario
        +54 9 11 1234-5678   # Ana - Administración
        54 261 15 346-9521   # Gus (escrito como lo acepta Meta)

    Lo que está después del "#" es el nombre de la persona. Se ignoran las
    líneas vacías y las que son solo un comentario.
    """
    numeros = {}
    for linea in lineas:
        partes = linea.split("#", 1)
        contenido = partes[0].strip()
        if not contenido:
            continue
        numero = normalizar(contenido)
        if not numero:
            log.warning("Línea de autorizados sin número válido: %r", linea.strip())
            continue
        nombre = partes[1].strip() if len(partes) > 1 else ""
        numeros[numero] = Autorizado(normalizado=numero, escrito=solo_digitos(contenido), nombre=nombre)
    return numeros


class FuenteArchivo:
    """
    Lee los números de un archivo de texto.

    Si el archivo se modifica, se vuelve a leer solo (se compara la fecha de
    modificación), así se puede agregar o sacar gente sin reiniciar el servidor.
    """

    def __init__(self, ruta: str):
        self.ruta = ruta
        self._numeros: dict[str, Autorizado] = {}
        self._fecha_leida: float | None = None

    def obtener_numeros(self) -> dict[str, Autorizado]:
        try:
            fecha_modificacion = os.path.getmtime(self.ruta)
        except OSError:
            # Sin archivo, nadie está autorizado (es más seguro fallar "cerrado").
            log.error("No se encontró el archivo de autorizados: %s", self.ruta)
            self._numeros, self._fecha_leida = {}, None
            return self._numeros

        if fecha_modificacion != self._fecha_leida:
            with open(self.ruta, encoding="utf-8") as archivo:
                self._numeros = leer_lineas(archivo.readlines())
            self._fecha_leida = fecha_modificacion
            log.info("Lista de autorizados cargada: %d números (%s)", len(self._numeros), self.ruta)

        return self._numeros


class FiltroAutorizados:
    """Decide si un número puede usar el bot."""

    def __init__(self, fuente: FuenteAutorizados):
        self.fuente = fuente

    def esta_autorizado(self, numero: str) -> bool:
        return normalizar(numero) in self.fuente.obtener_numeros()

    def formato_envio(self, numero: str) -> str | None:
        """
        Si en la lista el número está escrito en un formato distinto del
        normalizado (por ejemplo "54 261 15 346-9521"), devuelve ese formato
        para enviar directo así, sin probar variantes. Si no, None.
        """
        normalizado = normalizar(numero)
        autorizado = self.fuente.obtener_numeros().get(normalizado)
        if autorizado and autorizado.escrito != normalizado:
            return autorizado.escrito
        return None

    def nombre_de(self, numero: str) -> str:
        """El nombre de la lista para ese número, o "" si no tiene."""
        autorizado = self.fuente.obtener_numeros().get(normalizar(numero))
        return autorizado.nombre if autorizado else ""

    def buscar_por_nombre(self, texto: str) -> list[Autorizado]:
        """
        Busca personas por nombre, sin distinguir mayúsculas ni acentos.
        Devuelve TODAS las coincidencias: si hay dos "Lau", quien pidió tiene
        que aclarar en vez de que el bot elija por su cuenta.
        Si el texto es un número, busca por número.
        """
        buscado = _sin_acentos(texto)
        if not buscado:
            return []

        autorizados = list(self.fuente.obtener_numeros().values())
        por_numero = self.fuente.obtener_numeros().get(normalizar(texto))
        if por_numero:
            return [por_numero]

        exactos = [a for a in autorizados if _sin_acentos(a.nombre) == buscado]
        if exactos:
            return exactos
        # Por palabra: "laura" encuentra a "Laura Pérez - Diseño".
        return [a for a in autorizados
                if buscado in _sin_acentos(a.nombre).split()
                or _sin_acentos(a.nombre).startswith(buscado + " ")]


def _sin_acentos(texto: str) -> str:
    """"Laura Pérez" -> "laura perez". Para comparar nombres sin sorpresas."""
    plano = "".join(letra for letra in unicodedata.normalize("NFD", texto or "")
                    if unicodedata.category(letra) != "Mn")
    return " ".join(plano.lower().split())
