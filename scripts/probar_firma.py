"""
Prueba la verificación de firma contra el bot que está corriendo, sin esperar
un mensaje real de WhatsApp.

    .venv\\Scripts\\python.exe scripts/probar_firma.py

Manda tres pedidos al webhook y comprueba qué contesta:

    1. Bien firmado, con el META_APP_SECRET del .env  -> 200
    2. Firmado, pero con el cuerpo cambiado           -> 401
    3. Sin la cabecera de la firma                     -> 401

El cuerpo que se manda es un aviso de estado ("statuses"), de los que el bot
ignora, así que esta prueba NO manda ningún mensaje de WhatsApp a nadie.

Si VERIFICAR_FIRMA=false, los tres dan 200: eso también se avisa.
"""
import json
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import Configuracion              # noqa: E402  (después de arreglar el sys.path)
from app.main import RUTA_WEBHOOK                 # noqa: E402
from app.seguridad import calcular_firma          # noqa: E402

URL_BASE = "http://localhost:8000"

# Un aviso de estado: tiene la forma de lo que manda Meta, pero el bot lo ignora.
CUERPO = json.dumps({
    "object": "whatsapp_business_account",
    "entry": [{"id": "0", "changes": [{"field": "messages", "value": {
        "statuses": [{"id": "wamid.PRUEBA", "status": "delivered"}],
    }}]}],
}).encode("utf-8")


def pedir(cabeceras: dict[str, str], cuerpo: bytes) -> int:
    respuesta = httpx.post(URL_BASE + RUTA_WEBHOOK, content=cuerpo, headers=cabeceras, timeout=10)
    return respuesta.status_code


def main() -> int:
    config = Configuracion()
    if not config.verificar_firma:
        print("VERIFICAR_FIRMA=false en el .env: la firma no se está verificando.")
        print("Los tres pedidos van a dar 200. Para probarla de verdad:")
        print("  1) poner META_APP_SECRET y VERIFICAR_FIRMA=true en el .env")
        print("  2) docker compose up -d\n")
    elif not config.meta_app_secret:
        print("VERIFICAR_FIRMA=true pero META_APP_SECRET está vacío: el bot no arranca así.")
        return 1

    json_crudo = {"Content-Type": "application/json"}
    firma_buena = {**json_crudo, "X-Hub-Signature-256": "sha256=" + calcular_firma(CUERPO, config.meta_app_secret)}

    pruebas = [
        ("bien firmado", firma_buena, CUERPO, 200),
        ("cuerpo cambiado", firma_buena, CUERPO + b" ", 401),
        ("sin firma", json_crudo, CUERPO, 401),
    ]
    esperado_sin_firma = 200  # si la verificación está apagada, todo pasa

    fallaron = 0
    for nombre, cabeceras, cuerpo, esperado in pruebas:
        if not config.verificar_firma:
            esperado = esperado_sin_firma
        try:
            codigo = pedir(cabeceras, cuerpo)
        except httpx.ConnectError:
            print(f"No se pudo conectar a {URL_BASE}. ¿Está levantado el bot?")
            return 1
        bien = codigo == esperado
        fallaron += not bien
        print(f"{'OK  ' if bien else 'MAL '} {nombre}: dio {codigo}, esperaba {esperado}")

    print("\nTodo bien." if not fallaron else f"\n{fallaron} prueba(s) con resultado inesperado.")
    return 0 if not fallaron else 1


if __name__ == "__main__":
    raise SystemExit(main())
