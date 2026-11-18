"""
Detección de mensajes duplicados.

Si Meta no recibe nuestro 200 a tiempo (o por sus propios motivos), vuelve a
mandar el mismo mensaje. Cada mensaje tiene un id único (wamid...), así que
guardamos los ids ya vistos y descartamos los repetidos.

Se guarda en memoria: si el servidor se reinicia, la lista empieza vacía.
Para este volumen (9 personas) alcanza; más adelante podría ir a una base.
"""
import time
from collections import OrderedDict
from typing import Callable


class RegistroDuplicados:
    def __init__(
        self,
        ttl_segundos: float = 3600,           # cuánto tiempo recordamos cada id
        maximo: int = 5000,                   # tope de ids guardados
        reloj: Callable[[], float] = time.monotonic,  # se puede reemplazar en los tests
    ):
        self.ttl_segundos = ttl_segundos
        self.maximo = maximo
        self._reloj = reloj
        # OrderedDict mantiene el orden de llegada: los más viejos quedan primero.
        self._vistos: OrderedDict[str, float] = OrderedDict()

    def es_duplicado(self, mensaje_id: str) -> bool:
        """
        True si el id ya se había visto (es un duplicado).
        Si es nuevo, lo registra y devuelve False.
        """
        ahora = self._reloj()
        self._limpiar(ahora)
        if mensaje_id in self._vistos:
            return True
        self._vistos[mensaje_id] = ahora
        return False

    def _limpiar(self, ahora: float) -> None:
        """Borra los ids vencidos o los más viejos si superamos el máximo."""
        while self._vistos:
            id_mas_viejo, momento = next(iter(self._vistos.items()))
            vencido = ahora - momento > self.ttl_segundos
            lleno = len(self._vistos) >= self.maximo
            if vencido or lleno:
                del self._vistos[id_mas_viejo]
            else:
                break
