"""
Procesamiento de cada mensaje (se ejecuta en segundo plano).

Acá se decide QUÉ responder. El webhook (main.py) ya le contestó 200 a
Meta antes de llegar acá, así que esto puede tardar sin problema.

Flujo:
    1. ¿El número está autorizado?  -> si no, no se responde nada.
    2. ¿Había algo esperando confirmación? Entonces este mensaje es la respuesta
       ("sí" / "no") y el bot ejecuta o descarta (ver app/confirmacion.py).
    3. Generar la respuesta: eco o IA, según MODO_RESPUESTA en el .env.
       Los audios se transcriben y se resumen (ver app/audio.py).
       Los PDF se leen y se resumen o se responden (ver app/pdf.py).
       Las imágenes se le pasan a un modelo con visión (ver app/imagenes.py).
       Con IA, el enrutador elige la skill (comando, automático o por defecto).
    4. Enviar la respuesta por WhatsApp.
"""
import logging
import time
from functools import lru_cache

from app.audio import rehacer_con_nombres, responder_audio
from app.autorizados import FiltroAutorizados, FuenteArchivo
from app.config import Configuracion
from app.confirmacion import (
    MENSAJE_CANCELADO, MENSAJE_CANCELADO_POR_OTRO, AccionPendiente, RegistroPendientes, leer_respuesta,
)
from app.ia.base import ErrorCuotaIA, con_fecha_de_hoy, formatear_para_whatsapp
from app.ia.fabrica import obtener_proveedor
from app.meta_parser import MensajeEntrante
from app.respuestas import Consumo, Respuesta
from app.memoria import MemoriaConversaciones, MemoriaEnDisco
from app.enrutador import elegir_skill, es_comando_libre
from app.imagenes import responder_imagen
from app.pdf import responder_pdf
from app.planillas import responder_planilla
from app.skills import cargar_skills, leer_ficha
from app.tareas import tareas_y_archivo, texto_tareas
from app.uso import ProveedorContado, RegistroUso, costo_estimado, texto_resumen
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
MENSAJE_LIMITE = (
    "Llegaste al límite de {limite} consultas por día. "
    "Se renueva mañana; si necesitás más, avisale al administrador del bot. (/uso para ver tu consumo)"
)
MENSAJE_MANDAR_USO = (
    "Decime a quién: */mandar Laura*.\n"
    "Le reenvío mi última respuesta a esa persona, y antes te pregunto si confirmás."
)
MENSAJE_SIN_NADA_QUE_MANDAR = (
    "No tengo nada reciente para mandar. Hacé una consulta y después pedime que se la pase a alguien."
)
MENSAJE_NO_SE_PUDO_MANDAR = "No pude mandárselo. Revisá el log; la respuesta la tenés acá arriba."
LARGO_VISTA_PREVIA = 400


# Mensajes que traen un archivo. Los tres avisan primero ("recibí el audio...")
# porque pueden tardar, y cada uno tiene su propia función.
TIPOS_CON_ARCHIVO = ("audio", "documento", "imagen")


def funcion_del_tipo(tipo: str):
    """Qué función responde cada tipo de archivo. Se resuelve al llamarla, no al importar."""
    return {"audio": responder_audio, "documento": responder_pdf, "imagen": responder_imagen}[tipo]


class TopeAlcanzado(Exception):
    """La persona ya usó sus consultas del día (ver LIMITE_CONSULTAS_DIA)."""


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
def obtener_memoria(minutos: float, maximo_mensajes: int, archivo: str = ""):
    """
    Una sola memoria para todo el bot (se crea la primera vez y se reutiliza).
    Con archivo, se guarda en disco y sobrevive al reinicio; sin archivo, en RAM.
    """
    if archivo:
        return MemoriaEnDisco(archivo, minutos=minutos, maximo_mensajes=maximo_mensajes)
    return MemoriaConversaciones(minutos=minutos, maximo_mensajes=maximo_mensajes)


def memoria_de(config: Configuracion):
    archivo = config.archivo_memoria if config.memoria_en_disco else ""
    return obtener_memoria(config.memoria_minutos, config.memoria_max_mensajes, archivo)


@lru_cache
def obtener_registro(archivo: str) -> RegistroUso:
    """El registro de uso, uno por archivo (se crea la primera vez y se reutiliza)."""
    return RegistroUso(archivo)


@lru_cache
def obtener_pendientes(minutos: float) -> RegistroPendientes:
    """Las acciones esperando confirmación, una sola para todo el bot (en RAM)."""
    return RegistroPendientes(minutos=minutos)


def pendientes_de(config: Configuracion) -> RegistroPendientes:
    return obtener_pendientes(config.minutos_confirmacion)


def ultima_respuesta(config: Configuracion, numero: str) -> str:
    """Lo último que el bot le contestó a esa persona, o "" si no hay nada reciente."""
    conversacion = memoria_de(config).obtener(numero)
    if not conversacion:
        return ""
    for turno in reversed(conversacion.historial):
        if turno.rol == "asistente":
            return turno.texto
    return ""


def preparar_reenvio(a_quien: str, config: Configuracion, numero: str, nombre_quien_manda: str) -> Respuesta:
    """
    /mandar <nombre>: deja preparado el reenvío de la última respuesta y pide
    confirmación. **No manda nada todavía.**
    """
    if not a_quien.strip():
        return Respuesta(MENSAJE_MANDAR_USO)

    filtro = obtener_filtro(config.archivo_autorizados)
    encontrados = filtro.buscar_por_nombre(a_quien)
    if not encontrados:
        return Respuesta(f"No encontré a «{a_quien}» en la lista de autorizados. "
                         "Solo puedo mandarle a gente de la lista.")
    if len(encontrados) > 1:
        nombres = ", ".join(persona.nombre or persona.normalizado for persona in encontrados)
        return Respuesta(f"Hay más de una persona que puede ser «{a_quien}»: {nombres}.\n"
                         "Decime el nombre completo.")

    texto = ultima_respuesta(config, numero)
    if not texto:
        return Respuesta(MENSAJE_SIN_NADA_QUE_MANDAR)

    destino = encontrados[0]
    quien = nombre_quien_manda or filtro.nombre_de(numero) or "alguien del equipo"
    nombre_destino = destino.nombre or destino.normalizado

    vista = texto if len(texto) <= LARGO_VISTA_PREVIA else texto[:LARGO_VISTA_PREVIA].rstrip() + "…"
    descripcion = (f"📨 Le voy a mandar esto a *{nombre_destino}*:\n\n{vista}\n\n"
                   "¿Lo mando? Contestá *sí* o *no*.")

    pendientes_de(config).guardar(numero, AccionPendiente(
        tipo="reenviar",
        descripcion=descripcion,
        datos={
            "numero": destino.normalizado,
            "formato": destino.escrito,
            "nombre": nombre_destino,
            "texto": f"📨 *De parte de {quien}:*\n\n{texto}",
        },
    ))
    return Respuesta(descripcion)


async def ejecutar_accion(accion: AccionPendiente, config: Configuracion) -> str:
    """Hace lo que estaba pendiente, una vez que la persona dijo que sí."""
    if accion.tipo == "reenviar":
        enviado = await enviar_texto(config, accion.datos["numero"], accion.datos["texto"],
                                     accion.datos.get("formato"))
        if enviado:
            log.info("REENVIADO -> %s (confirmado)", accion.datos["numero"])
            return f"✅ Listo, se lo mandé a *{accion.datos['nombre']}*."
        return MENSAJE_NO_SE_PUDO_MANDAR

    # No debería pasar: significa que se guardó un tipo de acción que nadie sabe ejecutar.
    log.error("Acción pendiente de tipo desconocido: %s", accion.tipo)
    return "No supe cómo hacer eso. Pedímelo de nuevo."


def paso_el_tope(config: Configuracion, numero: str) -> bool:
    """True si esa persona ya usó sus consultas del día (LIMITE_CONSULTAS_DIA; 0 = sin tope)."""
    if not config.limite_consultas_dia:
        return False
    usadas = obtener_registro(config.archivo_uso).consultas_del_dia(numero)
    if usadas < config.limite_consultas_dia:
        return False
    log.warning("TOPE DIARIO alcanzado por %s (%d consultas): no se consulta a la IA", numero, usadas)
    return True


def respuesta_de_uso(config: Configuracion, numero: str) -> Respuesta:
    """El comando /uso: el consumo del día, de la persona y de todo el bot."""
    registro = obtener_registro(config.archivo_uso)
    total = registro.resumen_del_dia()
    # Sin precios en el .env no se muestra ninguna línea de costo (costo=None).
    precios = (config.precio_entrada_usd, config.precio_salida_usd, config.precio_audio_minuto_usd)
    costo = costo_estimado(total, *precios) if any(precios) else None
    return Respuesta(texto_resumen(registro.resumen_del_dia(numero), total, costo,
                                   config.limite_consultas_dia))


async def generar_respuesta_ia(texto: str, config: Configuracion, numero: str = "",
                               proveedor=None, nombre_quien_manda: str = "") -> Respuesta:
    """Elige la skill, le pasa la consulta (y la conversación anterior) a la IA y formatea la respuesta."""
    proveedor = proveedor or obtener_proveedor(config)

    # El tope se mira ANTES de elegir la skill, porque la elección automática ya
    # es una consulta a la IA: si no, quien llegó al límite seguiría gastando.
    # /ayuda, /nuevo y /uso no consultan a la IA y siguen funcionando igual.
    if not es_comando_libre(texto) and paso_el_tope(config, numero):
        return Respuesta(MENSAJE_LIMITE.format(limite=config.limite_consultas_dia))

    skills = cargar_skills(config.carpeta_skills, config.archivo_ficha)  # se leen en cada consulta: cambios sin reiniciar
    memoria = memoria_de(config)
    conversacion = memoria.obtener(numero)

    eleccion = await elegir_skill(texto, skills, config, proveedor,
                                  skill_activa=conversacion.skill if conversacion else None)
    if eleccion.como == "nuevo":
        memoria.olvidar(numero)
    if eleccion.como == "uso":
        return respuesta_de_uso(config, numero)
    if eleccion.como == "nombres":
        return rehacer_con_nombres(eleccion.consulta, numero, config)
    if eleccion.como == "planilla":
        texto_planilla, archivo = await responder_planilla(
            eleccion.consulta, numero, ultima_respuesta(config, numero), proveedor,
            ficha=leer_ficha(config.archivo_ficha))
        return Respuesta(texto_planilla, [archivo] if archivo else [], consumo=Consumo("texto", "planilla"))
    if eleccion.como == "mandar":
        return preparar_reenvio(eleccion.consulta, config, numero, nombre_quien_manda)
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

    final = Respuesta(formatear_para_whatsapp(respuesta), consumo=Consumo("texto", skill.nombre))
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

        # 2) ¿Había algo esperando confirmación? Entonces este mensaje es la respuesta.
        if mensaje.tipo == "texto":
            accion = pendientes_de(config).obtener(mensaje.numero)
            if accion is not None:
                decision = leer_respuesta(mensaje.texto)
                pendientes_de(config).olvidar(mensaje.numero)
                if decision == "si":
                    await enviar_texto(config, mensaje.numero,
                                       await ejecutar_accion(accion, config), formato)
                    return
                if decision == "no":
                    log.info("CANCELADO por %s: %s", mensaje.numero, accion.tipo)
                    await enviar_texto(config, mensaje.numero, MENSAJE_CANCELADO, formato)
                    return
                # Cualquier otra cosa: ante la duda NO se actúa. Se avisa y el
                # mensaje sigue su camino normal.
                log.info("Sin confirmar (%s): llegó otro mensaje, se descarta la acción", accion.tipo)
                await enviar_texto(config, mensaje.numero, MENSAJE_CANCELADO_POR_OTRO, formato)

        # 3) Generar la respuesta (texto y, si corresponde, archivos)
        # El proveedor va envuelto en ProveedorContado para sumar los tokens de
        # todas las consultas del mensaje (elegir skill, hablantes, resumen, tareas).
        contado = None
        if mensaje.tipo in TIPOS_CON_ARCHIVO or config.modo_respuesta == "ia":
            contado = ProveedorContado(obtener_proveedor(config))
            try:
                if mensaje.tipo in TIPOS_CON_ARCHIVO:
                    # Un archivo es lo más caro: el tope se mira antes de descargarlo.
                    if paso_el_tope(config, mensaje.numero):
                        raise TopeAlcanzado

                    def recordar(skill: str, pregunta: str, respuesta_ia: str) -> None:
                        # Después se puede seguir preguntando sobre esa reunión o ese documento.
                        memoria_de(config).guardar(mensaje.numero, skill, pregunta, respuesta_ia)

                    responder = funcion_del_tipo(mensaje.tipo)
                    respuesta = await responder(mensaje, config, lambda: contado, avisar, recordar)
                else:
                    respuesta = await generar_respuesta_ia(mensaje.texto, config, mensaje.numero,
                                                           contado, mensaje.nombre)
            except TopeAlcanzado:
                respuesta = Respuesta(MENSAJE_LIMITE.format(limite=config.limite_consultas_dia))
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

        # 3.1) Anotar el consumo (solo si se usó la IA): es lo que mira el tope y /uso
        if respuesta.consumo and contado:
            obtener_registro(config.archivo_uso).registrar(
                mensaje.numero, respuesta.consumo.skill, respuesta.consumo.tipo,
                tokens_entrada=contado.tokens_entrada, tokens_salida=contado.tokens_salida,
                segundos_audio=respuesta.consumo.segundos_audio,
            )
            log.info("USO anotado: %s | %s | tokens entrada=%d salida=%d | consultas a la IA=%d",
                     respuesta.consumo.tipo, respuesta.consumo.skill or "sin skill",
                     contado.tokens_entrada, contado.tokens_salida, contado.consultas)

        # 4) Enviarla (en el formato del número escrito en la lista, si hay uno)
        await enviar_texto(config, mensaje.numero, respuesta.texto, formato)

        # 5) Si hay archivos (el acta, el calendario), van después del mensaje.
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
