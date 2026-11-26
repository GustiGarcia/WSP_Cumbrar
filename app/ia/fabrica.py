"""
"Fábrica" de proveedores: crea el proveedor de IA que indica el .env.

    PROVEEDOR_IA=gemini   -> ProveedorGemini  (app/ia/gemini.py)
    PROVEEDOR_IA=openai   -> ProveedorOpenAI  (app/ia/openai_api.py)

Para agregar otro proveedor:
    1. Crear app/ia/<nombre>.py con una clase que tenga nombre = "<nombre>" y el
       método async responder(...) con la misma firma que ProveedorIA (app/ia/base.py).
    2. Agregar su clave y su modelo en config.py y .env.example.
    3. Sumar un "if" acá abajo y el nombre en PROVEEDORES_DISPONIBLES.
"""
from app.config import Configuracion
from app.ia.base import ProveedorIA

PROVEEDORES_DISPONIBLES = ["gemini", "openai"]

_proveedor_actual: ProveedorIA | None = None


def modelo_configurado(config: Configuracion) -> str:
    """El modelo que se va a usar, según el proveedor elegido (para los logs)."""
    if config.proveedor_ia == "openai":
        return config.openai_modelo
    return config.gemini_modelo


def crear_proveedor(config: Configuracion) -> ProveedorIA:
    # Los imports van acá adentro: cada librería solo se carga si se usa.
    if config.proveedor_ia == "gemini":
        from app.ia.gemini import ProveedorGemini

        return ProveedorGemini(
            api_key=config.gemini_api_key,
            modelo=config.gemini_modelo,
            busqueda_web=config.ia_busqueda_web,
        )

    if config.proveedor_ia == "openai":
        from app.ia.openai_api import ProveedorOpenAI

        return ProveedorOpenAI(
            api_key=config.openai_api_key,
            modelo=config.openai_modelo,
            busqueda_web=config.ia_busqueda_web,
        )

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
