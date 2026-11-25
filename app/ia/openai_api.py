"""
Proveedor de IA: OpenAI (por ejemplo GPT Luna), con la "Responses API".

Igual que Gemini, implementa responder(pregunta, instrucciones) y devuelve
un RespuestaIA. El resto del bot no sabe qué proveedor se está usando.

Búsqueda web: si IA_BUSQUEDA_WEB=true se le da al modelo la herramienta
"web_search". OpenAI devuelve, dentro del texto, citas de tipo "url_citation"
con el título y la URL de cada página usada: esas son las fuentes reales.

Si la búsqueda no está disponible para el modelo (error 400), se vuelve a
preguntar sin búsqueda y la respuesta sale marcada como "sin verificar".
Si no hay saldo o se pasa el límite (error 429), se avisa con ErrorCuotaIA.
"""
import base64
import logging
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import openai
from openai import AsyncOpenAI

from app.ia.base import AVISO_SIN_BUSQUEDA, ErrorCuotaIA, Fuente, Imagen, RespuestaIA, Turno

log = logging.getLogger(__name__)

# Herramienta de búsqueda web. "country": "AR" para priorizar resultados de Argentina.
HERRAMIENTA_BUSQUEDA = {"type": "web_search", "user_location": {"type": "approximate", "country": "AR"}}


def limpiar_url(url: str) -> str:
    """OpenAI agrega '?utm_source=openai' a los links; lo sacamos para que se lean mejor."""
    partes = urlsplit(url)
    parametros = [(k, v) for k, v in parse_qsl(partes.query) if not k.startswith("utm_")]
    return urlunsplit(partes._replace(query=urlencode(parametros)))


def contenido_del_pedido(pregunta: str, imagenes: list[Imagen] | None):
    """
    El contenido del último mensaje. Sin imágenes es el texto solo; con imágenes,
    una lista de partes. Las imágenes van como "data URL" (el archivo en base64
    dentro de la propia URL), así no hay que subirlas a ningún lado primero.
    """
    if not imagenes:
        return pregunta
    partes = [{"type": "input_text", "text": pregunta}]
    for imagen in imagenes:
        en_base64 = base64.b64encode(imagen.contenido).decode("ascii")
        partes.append({"type": "input_image", "image_url": f"data:{imagen.mime};base64,{en_base64}"})
    return partes


def armar_entrada(pregunta: str, historial: list[Turno] | None, imagenes: list[Imagen] | None = None):
    """
    Sin historial ni imágenes: la pregunta sola. Si hay algo de eso, la lista de mensajes
    de la conversación (formato de la Responses API: role "user" / "assistant") y al final
    el pedido nuevo.
    """
    if not historial and not imagenes:
        return pregunta
    mensajes = [{"role": "user" if t.rol == "usuario" else "assistant", "content": t.texto}
                for t in historial or []]
    # Las partes (texto + imágenes) van SIEMPRE dentro de un mensaje: si se mandara
    # la lista de partes como entrada suelta, la API la toma por una lista de
    # mensajes y rechaza la consulta ("Invalid value: 'input_text'").
    return mensajes + [{"role": "user", "content": contenido_del_pedido(pregunta, imagenes)}]


def extraer_fuentes(respuesta) -> list[Fuente]:
    """
    Saca las páginas citadas en la respuesta.
    Están en: output[i] (type="message") -> content[j] -> annotations[k] (type="url_citation")
    """
    fuentes: list[Fuente] = []
    urls_vistas = set()

    for item in respuesta.output or []:
        if getattr(item, "type", None) != "message":
            continue
        for contenido in item.content or []:
            for anotacion in getattr(contenido, "annotations", None) or []:
                if getattr(anotacion, "type", None) != "url_citation":
                    continue
                url = limpiar_url(anotacion.url)
                if url in urls_vistas:
                    continue
                urls_vistas.add(url)
                fuentes.append(Fuente(titulo=anotacion.title or urlsplit(url).netloc, url=url))

    return fuentes


class ProveedorOpenAI:
    nombre = "openai"

    def __init__(self, api_key: str, modelo: str, busqueda_web: bool = True):
        self.modelo = modelo
        self.busqueda_web = busqueda_web
        self._cliente = AsyncOpenAI(api_key=api_key)

    async def _consultar(self, entrada, instrucciones: str, con_busqueda: bool):
        """Hace UNA consulta, con o sin la herramienta de búsqueda web."""
        return await self._cliente.responses.create(
            model=self.modelo,
            instructions=instrucciones,  # la "skill"
            input=entrada,
            tools=[HERRAMIENTA_BUSQUEDA] if con_busqueda else [],
        )

    async def responder(self, pregunta: str, instrucciones: str, busqueda_web: bool = True,
                        historial: list[Turno] | None = None,
                        imagenes: list[Imagen] | None = None) -> RespuestaIA:
        # La pregunta, con la conversación anterior y las imágenes si hay
        entrada = armar_entrada(pregunta, historial, imagenes)
        # Busca solo si la skill lo pide (busqueda_web) Y está activado en el .env (self.busqueda_web).
        pidio_busqueda = busqueda_web
        con_busqueda = pidio_busqueda and self.busqueda_web
        if pidio_busqueda and not con_busqueda:
            instrucciones += AVISO_SIN_BUSQUEDA  # necesitaba buscar y no puede: que no invente fuentes

        try:
            respuesta = await self._consultar(entrada, instrucciones, con_busqueda)
        except openai.RateLimitError as error:
            # 429: sin saldo ("insufficient_quota") o demasiadas consultas por minuto
            raise ErrorCuotaIA(str(error)) from error
        except openai.BadRequestError as error:
            if not con_busqueda:
                raise
            # El modelo no acepta la herramienta de búsqueda: probamos sin búsqueda.
            log.warning("OpenAI rechazó la búsqueda web (%s): respondo sin búsqueda", error.message)
            con_busqueda = False
            try:
                respuesta = await self._consultar(entrada, instrucciones + AVISO_SIN_BUSQUEDA, False)
            except openai.RateLimitError as error_cuota:
                raise ErrorCuotaIA(str(error_cuota)) from error_cuota

        uso = respuesta.usage
        return RespuestaIA(
            texto=(respuesta.output_text or "").strip() or "No encontrado.",
            fuentes=extraer_fuentes(respuesta),
            tokens_entrada=uso.input_tokens if uso else 0,
            tokens_salida=uso.output_tokens if uso else 0,
            busco_en_web=con_busqueda,
            pidio_busqueda=pidio_busqueda,
        )
