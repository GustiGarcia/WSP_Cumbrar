"""Configuración de los logs (mensajes en consola)."""
import logging


def configurar_logs(nivel: str = "INFO") -> None:
    """
    Formato de cada línea:  hora | nivel | módulo | mensaje
    Ejemplo:  17:42:10 | INFO    | app.main | RECIBIDO <- 5491112345678 ...
    """
    logging.basicConfig(
        level=nivel.upper(),
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%H:%M:%S",
    )
    # httpx loguea cada pedido HTTP (incluida la URL). Lo bajamos a WARNING
    # para que la consola muestre solo nuestros mensajes.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)  # la capa de abajo de httpx
    logging.getLogger("openai").setLevel(logging.WARNING)    # el SDK de OpenAI
    # La librería de Gemini escribe avisos internos ("AFC is enabled...") en cada consulta.
    logging.getLogger("google_genai").setLevel(logging.WARNING)


def resumir(texto: str, largo: int = 120) -> str:
    """Acorta un texto para mostrarlo en una sola línea de log."""
    una_linea = texto.replace("\n", " ")
    if len(una_linea) <= largo:
        return una_linea
    return una_linea[:largo] + "..."
