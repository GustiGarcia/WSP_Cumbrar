"""
Proveedor de IA: Gemini (API de Google AI Studio).

Usa el SDK oficial "google-genai". Si está activada la búsqueda web
(IA_BUSQUEDA_WEB=true), Gemini busca en Google antes de responder
("grounding") y nos devuelve qué páginas usó: esas son las fuentes REALES
que mostramos al final del mensaje.
"""
import logging

from google import genai
from google.genai import types

from app.ia.base import Fuente, RespuestaIA

log = logging.getLogger(__name__)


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


class ProveedorGemini:
    nombre = "gemini"

    def __init__(self, api_key: str, modelo: str, busqueda_web: bool = True):
        self.modelo = modelo
        self.busqueda_web = busqueda_web
        self._cliente = genai.Client(api_key=api_key)

    async def responder(self, pregunta: str, instrucciones: str) -> RespuestaIA:
        # Herramienta de búsqueda en Google (grounding), si está activada.
        herramientas = (
            [types.Tool(google_search=types.GoogleSearch())] if self.busqueda_web else None
        )
        configuracion = types.GenerateContentConfig(
            system_instruction=instrucciones,  # la "skill"
            tools=herramientas,
        )

        # .aio = versión asíncrona: no bloquea el servidor mientras espera a Gemini.
        respuesta = await self._cliente.aio.models.generate_content(
            model=self.modelo,
            contents=pregunta,
            config=configuracion,
        )

        uso = respuesta.usage_metadata
        return RespuestaIA(
            texto=(respuesta.text or "").strip() or "No encontrado.",
            fuentes=extraer_fuentes(respuesta),
            tokens_entrada=(uso.prompt_token_count or 0) if uso else 0,
            tokens_salida=(uso.candidates_token_count or 0) if uso else 0,
        )
