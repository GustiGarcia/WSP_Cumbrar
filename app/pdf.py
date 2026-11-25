"""
Documentos PDF: de un archivo mandado por WhatsApp a un resumen o una respuesta.

Flujo:
    1. Aviso inmediato: "Recibí el documento, lo estoy leyendo...".
    2. Descargar el PDF de Meta.
    3. Sacarle el texto con pypdf (no hay IA en este paso: es lectura del archivo).
    4. Pasarle ese texto a la skill de documentos (SKILL_DOCUMENTO), junto con lo que
       la persona haya escrito como leyenda del archivo ("resumime esto", "¿qué dice
       de los plazos?"). Sin leyenda, se resume.

El PDF no se guarda: se procesa en memoria y se descarta.

Un PDF **escaneado** (fotos de páginas, sin texto) no se puede leer así: pypdf no
devuelve nada. En ese caso se avisa con claridad en vez de responder cualquier cosa.
Leerlo necesitaría OCR o un modelo con visión, que es el paso siguiente.
"""
import io
import logging
import time
from typing import Awaitable, Callable

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.config import Configuracion
from app.ia.base import ProveedorIA, con_fecha_de_hoy, formatear_para_whatsapp
from app.meta_parser import MensajeEntrante
from app.respuestas import Consumo, Respuesta
from app.skills import cargar_skills
from app.whatsapp_client import ErrorDescarga, descargar_media

log = logging.getLogger(__name__)

# Los PDF pesan poco en texto pero pueden tener muchas páginas. El tope de descarga
# evita bajar un archivo enorme, y el de caracteres evita mandarle a la IA (y pagar)
# un libro entero.
TAMANIO_MAXIMO = 20 * 1024 * 1024
CARACTERES_MAXIMOS = 60_000          # unos 15.000 tokens: alcanza para un informe largo

MENSAJE_RECIBIDO = "📄 Recibí el documento. Lo estoy leyendo; puede tardar un momento."
MENSAJE_SIN_MODO_IA = "Recibí un documento. Para leerlo, el bot tiene que estar en modo IA (MODO_RESPUESTA=ia)."
MENSAJE_MUY_GRANDE = "El documento es muy grande (máximo 20 MB). Probá mandarlo en partes."
MENSAJE_DESCARGA = "No pude descargar el documento de WhatsApp. Probá mandarlo de nuevo."
MENSAJE_ILEGIBLE = ("No pude abrir ese PDF: puede estar dañado o tener contraseña. "
                    "Si está protegido, mandalo sin la contraseña.")
MENSAJE_ESCANEADO = (
    "Ese PDF no tiene texto: parece escaneado o hecho de imágenes, así que no puedo leerlo. "
    "Si tenés el archivo original (el que se exportó desde Word, por ejemplo), mandá ese."
)
CONSULTA_POR_DEFECTO = "Resumí este documento."


class PdfIlegible(Exception):
    """El archivo no se pudo abrir como PDF (dañado o con contraseña)."""


def leer_texto(contenido: bytes) -> tuple[str, int]:
    """
    Devuelve (texto, cantidad de páginas). El texto puede venir vacío: eso pasa
    con los PDF escaneados, que son imágenes y no tienen texto adentro.
    """
    try:
        lector = PdfReader(io.BytesIO(contenido))
        paginas = [pagina.extract_text() or "" for pagina in lector.pages]
    except (PdfReadError, ValueError, OSError) as error:
        raise PdfIlegible(str(error)) from error

    # Se numeran las páginas para que la IA pueda citar "página 3" al responder.
    partes = [f"--- Página {numero} ---\n{texto.strip()}"
              for numero, texto in enumerate(paginas, start=1) if texto.strip()]
    return "\n\n".join(partes), len(paginas)


def recortar(texto: str, maximo: int = CARACTERES_MAXIMOS) -> tuple[str, bool]:
    """Corta el texto si es muy largo. Devuelve (texto, si se recortó)."""
    if len(texto) <= maximo:
        return texto, False
    return texto[:maximo], True


async def responder_pdf(
    mensaje: MensajeEntrante,
    config: Configuracion,
    proveedor_ia: Callable[[], ProveedorIA],
    avisar: Callable[[str], Awaitable[object]],
    recordar: Callable[[str, str, str], None] | None = None,
) -> Respuesta:
    """
    Devuelve el mensaje a enviar. Los errores esperables se responden con un
    mensaje claro en vez de un "no pude procesar tu consulta".
    recordar(skill, pregunta, respuesta): deja el documento en la memoria de la
    conversación, para poder seguir preguntando sobre él sin volver a mandarlo.
    """
    if config.modo_respuesta != "ia":
        return Respuesta(MENSAJE_SIN_MODO_IA)

    await avisar(MENSAJE_RECIBIDO)

    # 1) Descargar
    try:
        contenido, _ = await descargar_media(config, mensaje.media_id, TAMANIO_MAXIMO)
    except ErrorDescarga as error:
        log.error("Descarga del documento: %s", error)
        return Respuesta(MENSAJE_MUY_GRANDE if error.muy_grande else MENSAJE_DESCARGA)

    # 2) Sacarle el texto (sin IA: lo hace pypdf)
    try:
        texto_pdf, paginas = leer_texto(contenido)
    except PdfIlegible as error:
        log.warning("PDF ilegible (%s): %s", mensaje.nombre_archivo or "sin nombre", error)
        return Respuesta(MENSAJE_ILEGIBLE)
    finally:
        del contenido  # el PDF no se guarda

    if not texto_pdf:
        log.info("PDF sin texto (%d páginas): probablemente escaneado", paginas)
        return Respuesta(MENSAJE_ESCANEADO)

    # El tope se pasa explícito: si se dejara el valor por defecto de recortar(),
    # quedaría fijado al definir la función y no se podría cambiar en los tests.
    texto_pdf, recortado = recortar(texto_pdf, CARACTERES_MAXIMOS)
    log.info("PDF leído: %s | %d páginas | %d caracteres%s",
             mensaje.nombre_archivo or "sin nombre", paginas, len(texto_pdf),
             " (recortado)" if recortado else "")

    # 3) Preguntarle a la IA, con la leyenda del archivo como consulta
    skills = cargar_skills(config.carpeta_skills)
    skill = skills.get(config.skill_documento) or skills.get(config.skill_por_defecto) or next(iter(skills.values()))
    pedido = mensaje.texto.strip() or CONSULTA_POR_DEFECTO
    nombre = mensaje.nombre_archivo or "documento.pdf"
    cuantas = f"{paginas} página" + ("" if paginas == 1 else "s")
    aviso_recorte = ("\n\n[Atención: el documento es muy largo y se leyó solo el principio. "
                     "Avisalo en la respuesta.]" if recortado else "")
    consulta = (f"Documento: {nombre} ({cuantas})\n\n"
                f"Pedido de la persona: {pedido}{aviso_recorte}\n\n"
                f"--- Contenido del documento ---\n{texto_pdf}")

    inicio = time.perf_counter()
    proveedor = proveedor_ia()
    respuesta = await proveedor.responder(consulta, con_fecha_de_hoy(skill.instrucciones),
                                          busqueda_web=skill.busqueda_web)
    log.info("SKILL: %s (documento) | IA (%s) respondió en %.1f s | tokens entrada=%d salida=%d",
             skill.nombre, proveedor.nombre, time.perf_counter() - inicio,
             respuesta.tokens_entrada, respuesta.tokens_salida)

    if recordar:
        recordar(skill.nombre, consulta, respuesta.texto)

    texto = f"📄 _{nombre} ({cuantas})_\n\n{formatear_para_whatsapp(respuesta)}"
    if recortado:
        texto += f"\n\n⚠️ _El documento es largo: leí los primeros {CARACTERES_MAXIMOS:,} caracteres._".replace(",", ".")
    return Respuesta(texto, consumo=Consumo("documento", skill.nombre))
