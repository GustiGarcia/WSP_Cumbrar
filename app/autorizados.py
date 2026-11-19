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
from typing import Protocol

from app.telefonos import normalizar, solo_digitos

log = logging.getLogger(__name__)


class FuenteAutorizados(Protocol):
    """Cualquier fuente de números autorizados tiene que tener este método."""

    def obtener_numeros(self) -> dict[str, str]:
        """
        Devuelve los números autorizados como diccionario:
            número normalizado  ->  número tal como está escrito (solo dígitos)
        El normalizado sirve para comparar; el escrito, para enviar en el
        formato que acepta Meta (ver formato_envio).
        """
        ...


def leer_lineas(lineas: list[str]) -> dict[str, str]:
    """
    Convierte las líneas de la lista en {normalizado: como_está_escrito}.

    Formato aceptado (una persona por línea):
        # comentario
        +54 9 11 1234-5678   # Ana - Administración
        54 261 15 346-9521   # Gus (escrito como lo acepta Meta)
    Se ignoran las líneas vacías y lo que esté después de '#'.
    """
    numeros = {}
    for linea in lineas:
        contenido = linea.split("#", 1)[0].strip()
        if not contenido:
            continue
        numero = normalizar(contenido)
        if numero:
            numeros[numero] = solo_digitos(contenido)
        else:
            log.warning("Línea de autorizados sin número válido: %r", linea.strip())
    return numeros


class FuenteArchivo:
    """
    Lee los números de un archivo de texto.

    Si el archivo se modifica, se vuelve a leer solo (se compara la fecha de
    modificación), así se puede agregar o sacar gente sin reiniciar el servidor.
    """

    def __init__(self, ruta: str):
        self.ruta = ruta
        self._numeros: dict[str, str] = {}
        self._fecha_leida: float | None = None

    def obtener_numeros(self) -> dict[str, str]:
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
        escrito = self.fuente.obtener_numeros().get(normalizado)
        if escrito and escrito != normalizado:
            return escrito
        return None
