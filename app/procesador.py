"""
Procesamiento de cada mensaje (se ejecuta en segundo plano).

Acá se decide QUÉ responder. El webhook (main.py) ya le contestó 200 a
Meta antes de llegar acá, así que esto puede tardar sin problema.

Flujo:
    1. ¿El número está autorizado?  -> si no, no se responde nada.
    2. Generar la respuesta: eco o IA, según MODO_RESPUESTA en el .env.
       Los audios se transcriben y se resumen (ver app/audio.py).
       Con IA, el enrutador elige la skill (comando, automático o por defecto).
    3. Enviar la respuesta por WhatsApp.
"""
import logging
import time
from functools import lru_cache

from app.audio import responder_audio
from app.autorizados import FiltroAutorizados, FuenteArchivo
from app.config import Configuracion
from app.ia.base import ErrorCuotaIA, con_fecha_de_hoy, formatear_para_whatsapp
from app.ia.fabrica import obtener_proveedor
from app.meta_parser import MensajeEntrante
from app.respuestas import Respuesta
from app.memoria import MemoriaConversaciones
from app.enrutador import elegir_skill
from app.skills import cargar_skills
from app.tareas import tareas_y_archivo, texto_tareas
from app.whatsapp_client import enviar_documento, enviar_texto

log = logging.getLogger(__name__)

MENSAJE_ERROR_IA = (
    "No pude procesar tu consulta en este momento. Probá de nuevo en unos minutos."
)
MENSAJE_ERROR_ARCHIVO = "No pude adjuntar uno de los archivos. El resumen de arriba está completo."
MENSAJE_CUOTA_IA = (
    "Se agotó por ahora la cuota de consultas a la IA. "
    "Probá más tarde o avisale al administrador del bot."
)


@lru_cache
def obtener_filtro(ruta_archivo: str) -> FiltroAutorizados:
    """
    Crea el filtro una sola vez por archivo (@lru_cache) y lo reutiliza.
    Cuando pasemos a Google Sheets, acá se elegiría la otra fuente.
    """
    return FiltroAutorizados(FuenteArchivo(ruta_archivo))


def generar_respuesta_eco(texto: str) -> Respuesta:
    """Primera versión: devuelve el mismo texto que llegó."""
    return Respuesta(texto)


@lru_cache
def obtener_memoria(minutos: float, maximo_mensajes: int) -> MemoriaConversaciones:
    """Una sola memoria para todo el bot (se crea la primera vez y se reutiliza)."""
    return MemoriaConversaciones(minutos=minutos, maximo_mensajes=maximo_mensajes)


def memoria_de(config: Configuracion) -> MemoriaConversaciones:
    return obtener_memoria(config.memoria_minutos, config.memoria_max_mensajes)


async def generar_respuesta_ia(texto: str, config: Configuracion, numero: str = "") -> Respuesta:
    """Elige la skill, le pasa la consulta (y la conversación anterior) a la IA y formatea la respuesta."""
    proveedor = obtener_proveedor(config)
    skills = cargar_skills(config.carpeta_skills)  # se leen en cada consulta: cambios sin reiniciar
    memoria = memoria_de(config)
    conversacion = memoria.obtener(numero)

    eleccion = await elegir_skill(texto, skills, config, proveedor,
                                  skill_activa=conversacion.skill if conversacion else None)
    if eleccion.como == "nuevo":
        memoria.olvidar(numero)
    if eleccion.respuesta_directa:
        log.info("Respuesta directa (%s), sin IA", eleccion.como)
        return Respuesta(eleccion.respuesta_directa)

    skill = eleccion.skill
    # Solo se usa el historial si seguimos la misma conversación. Un comando es un tema nuevo.
    historial = conversacion.historial if (conversacion and eleccion.como == "conversación") else []
    log.info("SKILL: %s (%s) | memoria: %d mensajes", skill.nombre, eleccion.como, len(historial))

    inicio = time.perf_counter()
    # con_fecha_de_hoy: el modelo no sabe qué día es hoy, y sin eso no puede
    # resolver "mandalo el viernes" (contestaba "fecha exacta: No mencionado").
    respuesta = await proveedor.responder(eleccion.consulta, con_fecha_de_hoy(skill.instrucciones),
                                          busqueda_web=skill.busqueda_web, historial=historial)
    segundos = time.perf_counter() - inicio

    log.info(
        "IA (%s) respondió en %.1f s | tokens entrada=%d salida=%d | búsqueda web=%s | fuentes=%d",
        proveedor.nombre, segundos, respuesta.tokens_entrada, respuesta.tokens_salida,
        "sí" if respuesta.busco_en_web else "no", len(respuesta.fuentes),
    )
    # Guardamos el intercambio (la respuesta "cruda", sin la lista de fuentes, para gastar menos).
    memoria.guardar(numero, skill.nombre, eleccion.consulta, respuesta.texto)

    final = Respuesta(formatear_para_whatsapp(respuesta))
    # Si la skill saca tareas (skills/resumen_reunion.md: "tareas: si"), se agregan
    # la lista y el archivo de calendario, igual que con un audio.
    if skill.tareas and config.extraer_tareas:
        tareas, calendario = await tareas_y_archivo(proveedor, eleccion.consulta, config.tareas_archivo_ics)
        if tareas:
            final.texto += "\n\n" + texto_tareas(tareas)
        if calendario:
            final.adjuntos.append(calendario)
    return final


async def procesar_mensaje(mensaje: MensajeEntrante, config: Configuracion) -> None:
    # try/except: un error en un mensaje no debe tirar abajo el servidor.
    try:
        # 1) Filtro de autorizados
        filtro = obtener_filtro(config.archivo_autorizados)
        if not filtro.esta_autorizado(mensaje.numero):
            log.info("NO AUTORIZADO: %s (%s) -> no se responde",
                     mensaje.numero, mensaje.nombre or "sin nombre")
            return

        formato = filtro.formato_envio(mensaje.numero)

        async def avisar(texto: str) -> None:
            """Manda un mensaje intermedio (por ejemplo, 'recibí el audio...')."""
            await enviar_texto(config, mensaje.numero, texto, formato)

        # 2) Generar la respuesta (texto y, si corresponde, archivos)
        if mensaje.tipo == "audio" or config.modo_respuesta == "ia":
            try:
                if mensaje.tipo == "audio":
                    def recordar(skill: str, pregunta: str, respuesta_ia: str) -> None:
                        # Después de un audio se puede seguir preguntando sobre esa reunión.
                        memoria_de(config).guardar(mensaje.numero, skill, pregunta, respuesta_ia)

                    respuesta = await responder_audio(mensaje, config, lambda: obtener_proveedor(config),
                                                      avisar, recordar)
                else:
                    respuesta = await generar_respuesta_ia(mensaje.texto, config, mensaje.numero)
            except ErrorCuotaIA:
                # Cuota agotada: un error esperable, alcanza con una línea de log.
                log.error("Cuota de la IA agotada (429). Revisar el plan en https://ai.dev/rate-limit")
                respuesta = Respuesta(MENSAJE_CUOTA_IA)
            except Exception:
                # Si la IA falla (clave inválida, sin cuota, caída), avisamos
                # al usuario en vez de dejarlo sin respuesta.
                log.exception("Falló la IA para el mensaje %s", mensaje.id)
                respuesta = Respuesta(MENSAJE_ERROR_IA)
        else:
            respuesta = generar_respuesta_eco(mensaje.texto)

        # 3) Enviarla (en el formato del número escrito en la lista, si hay uno)
        await enviar_texto(config, mensaje.numero, respuesta.texto, formato)

        # 4) Si hay archivos (el acta, el calendario), van después del mensaje.
        # Si falla uno, se intentan los demás: el resumen ya se envió.
        for adjunto in respuesta.adjuntos:
            try:
                await enviar_documento(config, mensaje.numero, adjunto.contenido, adjunto.nombre,
                                       adjunto.mime, adjunto.leyenda, formato)
            except Exception:
                log.exception("No se pudo enviar el archivo %s", adjunto.nombre)
                await enviar_texto(config, mensaje.numero, MENSAJE_ERROR_ARCHIVO, formato)
    except Exception:
        log.exception("Error inesperado procesando el mensaje %s", mensaje.id)
