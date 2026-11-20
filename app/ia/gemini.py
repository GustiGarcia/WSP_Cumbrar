"""
Proveedor de IA: Gemini (API de Google AI Studio).

Usa el SDK oficial "google-genai". Si está activada la búsqueda web
(IA_BUSQUEDA_WEB=true), Gemini busca en Google antes de responder
("grounding") y nos devuelve qué páginas usó: esas son las fuentes REALES
que mostramos al final del mensaje.

Si la cuota de búsqueda se agota (error 429), se vuelve a preguntar SIN
búsqueda, avisándole al modelo que no cite fuentes, y la respuesta sale
marcada como "sin verificar". Así el usuario recibe algo útil y honesto.
"""
import logging

from google import genai
from google.genai import errors, types

from app.ia.base import AVISO_SIN_BUSQUEDA, ErrorCuotaIA, Fuente, RespuestaIA, Turno

log = logging.getLogger(__name__)

CODIGO_CUOTA_AGOTADA = 429


def armar_entrada(pregunta: str, historial: list[Turno] | None):
    """
    Sin historial: la pregunta sola. Con historial: la conversación como lista de
    "contents" de Gemini (role "user" / "model") y al final la pregunta nueva.
    """
    if not historial:
        return pregunta
    contenidos = [
        types.Content(role="user" if t.rol == "usuario" else "model", parts=[types.Part(text=t.texto)])
        for t in historial
    ]
    return contenidos + [types.Content(role="user", parts=[types.Part(text=pregunta)])]


def extraer_fuentes(respuesta) -> list[Fuente]:
    """
    Saca las páginas web que Gemini usó para responder.
    Están en: candidates[0].grounding_metadata.grounding_chunks[i].web
    Si no hubo búsqueda, devuelve una lista vacía. Elimina repetidos.
    """
    fuentes: list[Fuente] = []
    urls_vistas = set()

    for candidato in respuesta.candidates or []:
        metadatos = getattr(candidato, "grounding_metadata", None)
        if not metadatos or not metadatos.grounding_chunks:
            continue
        for fragmento in metadatos.grounding_chunks:
            web = fragmento.web
            if not web or not web.uri or web.uri in urls_vistas:
                continue
            urls_vistas.add(web.uri)
            fuentes.append(Fuente(titulo=web.title or web.domain or "web", url=web.uri))

    return fuentes


def es_cuota_agotada(error: Exception) -> bool:
    return isinstance(error, errors.APIError) and error.code == CODIGO_CUOTA_AGOTADA


class ProveedorGemini:
    nombre = "gemini"

    def __init__(self, api_key: str, modelo: str, busqueda_web: bool = True):
        self.modelo = modelo
        self.busqueda_web = busqueda_web
        self._cliente = genai.Client(api_key=api_key)

    async def _consultar(self, entrada, instrucciones: str, con_busqueda: bool):
        """Hace UNA consulta a Gemini, con o sin la herramienta de búsqueda en Google."""
        configuracion = types.GenerateContentConfig(
            system_instruction=instrucciones,  # la "skill"
            tools=[types.Tool(google_search=types.GoogleSearch())] if con_busqueda else None,
        )
        # .aio = versión asíncrona: no bloquea el servidor mientras espera a Gemini.
        return await self._cliente.aio.models.generate_content(
            model=self.modelo, contents=entrada, config=configuracion,
        )

    async def responder(self, pregunta: str, instrucciones: str, busqueda_web: bool = True,
                        historial: list[Turno] | None = None) -> RespuestaIA:
        entrada = armar_entrada(pregunta, historial)  # la pregunta con la conversación anterior
        # Busca solo si la skill lo pide (busqueda_web) Y está activado en el .env (self.busqueda_web).
        pidio_busqueda = busqueda_web
        con_busqueda = pidio_busqueda and self.busqueda_web
        if pidio_busqueda and not con_busqueda:
            instrucciones += AVISO_SIN_BUSQUEDA  # necesitaba buscar y no puede: que no invente fuentes

        try:
            respuesta = await self._consultar(entrada, instrucciones, con_busqueda)
        except Exception as error:
            if not es_cuota_agotada(error):
                raise
            if not con_busqueda:
                raise ErrorCuotaIA(str(error)) from error

            # Se agotó la cuota de búsqueda: probamos sin búsqueda.
            log.warning("Cuota de búsqueda web agotada (429): respondo sin búsqueda, marcado como sin verificar")
            con_busqueda = False
            try:
                respuesta = await self._consultar(entrada, instrucciones + AVISO_SIN_BUSQUEDA, False)
            except Exception as error_sin_busqueda:
                if es_cuota_agotada(error_sin_busqueda):
                    raise ErrorCuotaIA(str(error_sin_busqueda)) from error_sin_busqueda
                raise

        uso = respuesta.usage_metadata
        return RespuestaIA(
            texto=(respuesta.text or "").strip() or "No encontrado.",
            fuentes=extraer_fuentes(respuesta),
            tokens_entrada=(uso.prompt_token_count or 0) if uso else 0,
            tokens_salida=(uso.candidates_token_count or 0) if uso else 0,
            busco_en_web=con_busqueda,
            pidio_busqueda=pidio_busqueda,
        )
