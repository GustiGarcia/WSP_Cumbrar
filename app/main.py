"""
Servidor web (FastAPI) que recibe los webhooks de WhatsApp.

Rutas:
    GET  /webhook/whatsapp  -> verificación inicial que hace Meta
    POST /webhook/whatsapp  -> mensajes entrantes y avisos de estado
    GET  /salud             -> chequeo simple de que el servidor está vivo

Para correrlo:
    uvicorn app.main:app --reload --port 8000
"""
import json
import logging
import secrets
from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, Depends, FastAPI, Query, Request, Response
from fastapi.responses import PlainTextResponse

from app.config import Configuracion, obtener_configuracion
from app.duplicados import RegistroDuplicados
from app.ia.fabrica import modelo_configurado
from app.logs import configurar_logs, resumir
from app.meta_parser import extraer_mensajes
from app.procesador import obtener_filtro, procesar_mensaje
from app.seguridad import firma_valida
from app.skills import cargar_skills

log = logging.getLogger("app.main")

RUTA_WEBHOOK = "/webhook/whatsapp"

# Recuerda los ids de mensajes ya recibidos, para no responder dos veces.
registro_duplicados = RegistroDuplicados()


@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    """Se ejecuta una vez al arrancar el servidor."""
    # Si falta algo en el .env, el servidor no arranca y muestra qué falta.
    config = obtener_configuracion()
    configurar_logs(config.log_level)
    log.info(
        "Servidor listo. Webhook en %s | verificación de firma: %s",
        RUTA_WEBHOOK, "ACTIVADA" if config.verificar_firma else "desactivada",
    )
    # Cargamos la lista de autorizados al arrancar: así el log ya muestra
    # cuántos números hay (o avisa si falta el archivo).
    obtener_filtro(config.archivo_autorizados).fuente.obtener_numeros()

    if config.modo_respuesta == "ia":
        log.info(
            "Modo IA: proveedor=%s | modelo=%s | búsqueda web=%s",
            config.proveedor_ia, modelo_configurado(config),
            "sí" if config.ia_busqueda_web else "no",
        )
        # Si falta la carpeta o alguna skill configurada, falla al arrancar con un
        # mensaje claro. Mejor eso que enterarse al mandar el primer audio.
        skills = cargar_skills(config.carpeta_skills, config.archivo_ficha)
        configuradas = {
            "SKILL_POR_DEFECTO": config.skill_por_defecto,
            "SKILL_AUDIO": config.skill_audio,
            "SKILL_DOCUMENTO": config.skill_documento,
            "SKILL_IMAGEN": config.skill_imagen,
        }
        for variable, nombre in configuradas.items():
            if nombre not in skills:
                raise ValueError(
                    f"{variable}='{nombre}' no existe en {config.carpeta_skills}/. "
                    f"Skills: {', '.join(skills)}"
                )
        log.info(
            "Skills: %s | por defecto: %s | elección automática: %s",
            ", ".join(f"{s.comando}" for s in skills.values()), config.skill_por_defecto,
            "sí" if config.skills_automatico else "no",
        )
    else:
        log.info("Modo ECO: se responde el mismo texto recibido")
    yield


app = FastAPI(title="Asistente WhatsApp", lifespan=ciclo_de_vida)


@app.get("/salud")
def salud():
    return {"estado": "ok"}


@app.get(RUTA_WEBHOOK)
def verificar_webhook(
    # Meta manda los parámetros con punto (hub.mode), por eso usamos alias.
    modo: str | None = Query(None, alias="hub.mode"),
    token: str | None = Query(None, alias="hub.verify_token"),
    challenge: str | None = Query(None, alias="hub.challenge"),
    config: Configuracion = Depends(obtener_configuracion),
):
    """
    Verificación del webhook: cuando apretás "Verificar y guardar" en Meta,
    Meta hace este GET. Si el token coincide con el nuestro, hay que
    devolver el 'challenge' tal cual, como texto plano.
    """
    token_ok = token is not None and secrets.compare_digest(
        token, config.whatsapp_verify_token
    )
    if modo == "subscribe" and token_ok and challenge:
        log.info("Webhook verificado por Meta")
        return PlainTextResponse(challenge)

    log.warning("Verificación rechazada (modo=%s, token correcto=%s)", modo, token_ok)
    return PlainTextResponse("Token de verificación inválido", status_code=403)


@app.post(RUTA_WEBHOOK)
async def recibir_webhook(
    request: Request,
    tareas: BackgroundTasks,
    config: Configuracion = Depends(obtener_configuracion),
):
    """
    Recibe lo que manda Meta y responde 200 ENSEGUIDA.

    El trabajo pesado (decidir la respuesta y enviarla) se agenda como tarea
    en segundo plano: FastAPI la ejecuta DESPUÉS de devolverle el 200 a Meta.
    Si tardáramos en contestar, Meta reintentaría y duplicaría mensajes.
    """
    cuerpo = await request.body()  # bytes crudos: los necesitamos para la firma

    # 1) Firma (opcional, se activa con VERIFICAR_FIRMA=true en el .env)
    if config.verificar_firma:
        firma = request.headers.get("X-Hub-Signature-256")
        if not firma_valida(cuerpo, firma, config.meta_app_secret):
            # Se distinguen los dos casos porque la causa es muy distinta: sin cabecera,
            # el pedido no vino de Meta; con cabecera que no coincide, lo más probable es
            # que META_APP_SECRET esté mal copiado (y entonces NINGÚN mensaje se procesa).
            if not firma:
                log.warning("POST sin la cabecera X-Hub-Signature-256: descartado "
                            "(si esperabas un mensaje real, revisá que venga de Meta)")
            else:
                log.error("La firma no coincide: pedido descartado. Revisar META_APP_SECRET "
                          "en el .env (tiene que ser la clave secreta de la app de Meta)")
            return Response(status_code=401)

    # 2) Interpretar el JSON
    try:
        payload = json.loads(cuerpo)
    except ValueError:
        log.warning("El cuerpo recibido no es JSON válido")
        return Response(status_code=400)

    # 3) Extraer los mensajes de texto y agendar su procesamiento
    for mensaje in extraer_mensajes(payload):
        if registro_duplicados.es_duplicado(mensaje.id):
            log.info("DUPLICADO ignorado: %s", mensaje.id)
            continue

        if mensaje.tipo == "audio":
            contenido = f"[audio {mensaje.mime or ''}]".replace(" ]", "]")
        elif mensaje.tipo in ("documento", "imagen"):
            # La leyenda del archivo es el pedido, así que también va al log.
            que = mensaje.nombre_archivo or mensaje.mime or "sin nombre"
            contenido = f"[{mensaje.tipo} {que}] {resumir(mensaje.texto)}".strip()
        else:
            contenido = resumir(mensaje.texto)
        log.info("RECIBIDO <- %s (%s) | %s", mensaje.numero, mensaje.nombre or "sin nombre", contenido)
        tareas.add_task(procesar_mensaje, mensaje, config)

    # 4) Responder 200 (las tareas corren después de esta respuesta)
    return {"estado": "recibido"}
