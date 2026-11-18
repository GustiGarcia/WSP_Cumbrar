"""
Manejo de números de teléfono de Argentina.

EL PROBLEMA
-----------
Los celulares argentinos, en formato internacional, llevan un 9 después del 54:

    +54 9 11 1234-5678   ->   5491112345678   (13 dígitos, CON 9)
    +54 11 1234-5678     ->   541112345678    (12 dígitos, SIN 9)

En el webhook, Meta manda el remitente CON el 9 (549...).
Pero al ENVIAR, a veces Meta solo acepta el número SIN el 9 (54...), según
cómo quedó registrado (por ejemplo, en la lista de destinatarios permitidos
del número de prueba). Si no coincide, responde el error 131030
("Recipient phone number not in allowed list"). También puede pasar al revés.

LA SOLUCIÓN
-----------
1. Para COMPARAR números (por ejemplo, contra la lista de autorizados)
   usamos una forma única: siempre CON 9. Así "541112345678" y
   "5491112345678" se consideran el mismo número.  -> normalizar()
2. Para ENVIAR, probamos primero el número tal como vino y, si Meta
   devuelve 131030, reintentamos con la otra variante.  -> variantes_para_envio()

(México tiene el mismo problema con 521 / 52; se podría agregar igual.)
"""
import re

PREFIJO_AR = "54"
PREFIJO_AR_CELULAR = "549"
LARGO_AR_SIN_9 = 12  # 54 + 10 dígitos (código de área + número)
LARGO_AR_CON_9 = 13  # 549 + 10 dígitos


def solo_digitos(numero: str) -> str:
    """Saca +, espacios, guiones y paréntesis: '+54 9 11 1234-5678' -> '5491112345678'."""
    return re.sub(r"\D", "", numero or "")


def es_argentino_sin_9(numero: str) -> bool:
    return (
        numero.startswith(PREFIJO_AR)
        and not numero.startswith(PREFIJO_AR_CELULAR)
        and len(numero) == LARGO_AR_SIN_9
    )


def es_argentino_con_9(numero: str) -> bool:
    return numero.startswith(PREFIJO_AR_CELULAR) and len(numero) == LARGO_AR_CON_9


def normalizar(numero: str) -> str:
    """
    Devuelve la forma única de un número, para poder compararlo.
    Argentina: siempre CON 9. Otros países: solo los dígitos.
    """
    n = solo_digitos(numero)
    if es_argentino_sin_9(n):
        return PREFIJO_AR_CELULAR + n[len(PREFIJO_AR):]
    return n


def variantes_para_envio(numero: str) -> list[str]:
    """
    Lista de formas de escribir el número para enviarle un mensaje, en orden.
    Primero va el número tal como vino y después la alternativa argentina.

    '5491112345678' -> ['5491112345678', '541112345678']
    '541112345678'  -> ['541112345678', '5491112345678']
    '34600111222'   -> ['34600111222']   (no es argentino: una sola opción)
    """
    n = solo_digitos(numero)
    if es_argentino_con_9(n):
        return [n, PREFIJO_AR + n[len(PREFIJO_AR_CELULAR):]]
    if es_argentino_sin_9(n):
        return [n, PREFIJO_AR_CELULAR + n[len(PREFIJO_AR):]]
    return [n]
