"""
Manejo de números de teléfono de Argentina.

EL PROBLEMA
-----------
Los celulares argentinos, en formato internacional, llevan un 9 después del 54:

    +54 9 11 1234-5678   ->   5491112345678   (13 dígitos, CON 9)
    +54 11 1234-5678     ->   541112345678    (12 dígitos, SIN 9)

En el webhook, Meta manda el remitente CON el 9 (549...).
Pero al ENVIAR, Meta compara contra cómo quedó registrado el número (por
ejemplo, en la lista de destinatarios permitidos del número de prueba), y
ese registro puede estar en otro formato:

    5492613469521     CON 9        (como llega en el webhook)
    542613469521      SIN 9
    54261153469521    SIN 9 y CON 15 después del código de área
                      (formato local viejo: 0261 15 346-9521)

Si no coincide, responde el error 131030 ("Recipient phone number not in
allowed list"). En la práctica, con un número de Mendoza (261) cargado en
Meta como +54 9 261..., Meta rechazó "con 9" y "sin 9"; el formato con 15
es la causa conocida de este caso en Argentina.

LA SOLUCIÓN
-----------
1. Para COMPARAR números (por ejemplo, contra la lista de autorizados)
   usamos una forma única: siempre CON 9. Así "541112345678" y
   "5491112345678" se consideran el mismo número.  -> normalizar()
2. Para ENVIAR, probamos primero el número tal como vino y, si Meta
   devuelve 131030, reintentamos con las otras variantes.  -> variantes_para_envio()
   Como el código de área puede tener 2, 3 o 4 dígitos (11, 261, 2954),
   el 15 se prueba en esas tres posiciones. Los formatos que no existen
   simplemente devuelven 131030 y se pasa al siguiente.
   Cuando una variante funciona, se recuerda (ver whatsapp_client.py).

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


LARGOS_CODIGO_AREA = (2, 3, 4)  # 11 (CABA) / 261 (Mendoza) / 2954 (Santa Rosa)
LARGO_AR_CON_15 = 14            # 54 + área + 15 + número  (12 dígitos + el 15)


def quitar_15(numero: str) -> str | None:
    """
    Si el número está en formato "54 + área + 15 + número", devuelve los 10
    dígitos nacionales sin el 15. Si no, devuelve None.

    '54261153469521' -> '2613469521'   (54 261 15 346-9521)
    '54111523456789' -> '1123456789'   (54 11 15 2345-6789)

    Se busca el "15" justo después de un código de área de 2, 3 o 4 dígitos.
    """
    if not (numero.startswith(PREFIJO_AR) and not numero.startswith(PREFIJO_AR_CELULAR)
            and len(numero) == LARGO_AR_CON_15):
        return None
    con_15 = numero[len(PREFIJO_AR):]
    for largo in LARGOS_CODIGO_AREA:
        if con_15[largo:largo + 2] == "15":
            return con_15[:largo] + con_15[largo + 2:]
    return None


def normalizar(numero: str) -> str:
    """
    Devuelve la forma única de un número, para poder compararlo.
    Argentina: siempre CON 9 y sin 15. Otros países: solo los dígitos.

    '+54 9 261 346-9521', '54 261 346-9521' y '54 261 15 346-9521'
    dan todos '5492613469521'.
    """
    n = solo_digitos(numero)
    if es_argentino_sin_9(n):
        return PREFIJO_AR_CELULAR + n[len(PREFIJO_AR):]
    nacional = quitar_15(n)
    if nacional:
        return PREFIJO_AR_CELULAR + nacional
    return n


def variantes_con_15(nacional: str) -> list[str]:
    """
    Formato local viejo: 54 + código de área + 15 + número.
    Como no sabemos cuántos dígitos tiene el código de área, armamos las tres opciones.

    '2613469521' -> ['54261513469521', '54261153469521', '54261315469521']
    """
    return [PREFIJO_AR + nacional[:largo] + "15" + nacional[largo:] for largo in LARGOS_CODIGO_AREA]


def variantes_para_envio(numero: str) -> list[str]:
    """
    Lista de formas de escribir el número para enviarle un mensaje, en orden.
    Primero va el número tal como vino y después las alternativas argentinas.

    '5492613469521' -> ['5492613469521',      con 9 (como vino)
                        '542613469521',       sin 9
                        '54261513469521',     con 15 (área de 2 dígitos)
                        '54261153469521',     con 15 (área de 3 dígitos)  <- Mendoza
                        '54261315469521']     con 15 (área de 4 dígitos)
    '34600111222'   -> ['34600111222']        no es argentino: una sola opción
    """
    n = solo_digitos(numero)
    if es_argentino_con_9(n):
        nacional = n[len(PREFIJO_AR_CELULAR):]  # los 10 dígitos: área + número
        return [n, PREFIJO_AR + nacional] + variantes_con_15(nacional)
    if es_argentino_sin_9(n):
        nacional = n[len(PREFIJO_AR):]
        return [n, PREFIJO_AR_CELULAR + nacional] + variantes_con_15(nacional)
    return [n]
