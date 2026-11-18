"""
"Fábrica" de proveedores: crea el proveedor de IA que indica el .env.

    PROVEEDOR_IA=gemini   -> ProveedorGemini

Para agregar GPT Luna (OpenAI):
    1. Crear app/ia/openai.py con una clase ProveedorOpenAI que tenga
       nombre = "openai" y el método async responder(pregunta, instrucciones).
    2. Agregar OPENAI_API_KEY y OPENAI_MODELO en config.py y .env.example.
    3. Sumar un "if" acá abajo.
"""
from app.config import Configuracion
from app.ia.base import ProveedorIA

PROVEEDORES_DISPONIBLES = ["gemini"]

_proveedor_actual: ProveedorIA | None = None


def crear_proveedor(config: Configuracion) -> ProveedorIA:
    if config.proveedor_ia == "gemini":
        # Import acá adentro: la librería de Gemini solo se carga si se usa.
        from app.ia.gemini import ProveedorGemini

        return ProveedorGemini(
            api_key=config.gemini_api_key,
            modelo=config.gemini_modelo,
            busqueda_web=config.ia_busqueda_web,
        )

    # if config.proveedor_ia == "openai":
    #     from app.ia.openai import ProveedorOpenAI
    #     return ProveedorOpenAI(api_key=config.openai_api_key, modelo=config.openai_modelo)

    raise ValueError(
        f"PROVEEDOR_IA='{config.proveedor_ia}' no existe. "
        f"Opciones: {', '.join(PROVEEDORES_DISPONIBLES)}"
    )


def obtener_proveedor(config: Configuracion) -> ProveedorIA:
    """Crea el proveedor la primera vez y después reutiliza el mismo."""
    global _proveedor_actual
    if _proveedor_actual is None:
        _proveedor_actual = crear_proveedor(config)
    return _proveedor_actual
