"""
Verificación de la firma X-Hub-Signature-256.

Meta firma cada POST que manda al webhook con el "App Secret" de la app:

    X-Hub-Signature-256: sha256=<HMAC-SHA256 del cuerpo, en hexadecimal>

Si calculamos la misma firma con nuestro App Secret y coincide, sabemos que
el pedido viene de Meta y que nadie lo modificó en el camino.

Importante: la firma se calcula sobre el cuerpo CRUDO (los bytes tal como
llegaron), no sobre el JSON ya interpretado.
"""
import hashlib
import hmac

PREFIJO = "sha256="


def calcular_firma(cuerpo: bytes, app_secret: str) -> str:
    """Calcula la firma que Meta debería haber enviado para este cuerpo."""
    return hmac.new(app_secret.encode("utf-8"), cuerpo, hashlib.sha256).hexdigest()


def firma_valida(cuerpo: bytes, cabecera: str | None, app_secret: str) -> bool:
    """True si la cabecera X-Hub-Signature-256 corresponde al cuerpo recibido."""
    if not cabecera or not cabecera.startswith(PREFIJO):
        return False
    # .lower(): el hexadecimal de Meta viene en minúsculas, pero así no dependemos de eso.
    recibida = cabecera[len(PREFIJO):].strip().lower()
    esperada = calcular_firma(cuerpo, app_secret)
    # Se comparan como bytes: con texto, compare_digest falla si la cabecera trae
    # algún carácter que no sea ASCII (y eso sería un error 500 en vez de un rechazo).
    # compare_digest compara en tiempo constante (evita ataques por tiempo de respuesta).
    return hmac.compare_digest(esperada.encode("utf-8"), recibida.encode("utf-8"))
