"""
Configuración de la aplicación.

Todas las claves y parámetros se leen del archivo .env (o de variables de
entorno del sistema). NUNCA se escriben claves en el código.

pydantic-settings se encarga de:
- leer el .env,
- convertir los tipos (por ejemplo "true" -> True),
- avisar con un error claro si falta algo obligatorio.
"""
from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Configuracion(BaseSettings):
    # Leemos el archivo .env. Los nombres no distinguen mayúsculas:
    # WHATSAPP_TOKEN en el .env se carga en el campo whatsapp_token.
    # extra="ignore": si el .env tiene variables que todavía no usamos, no falla.
    # hide_input_in_errors=True: si hay un error, no muestra los valores del .env
    # en la consola (así ningún token aparece en los logs).
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore",
        hide_input_in_errors=True,
    )

    # --- WhatsApp Cloud API (Meta) ---
    whatsapp_token: str = ""            # token de acceso para enviar mensajes
    whatsapp_phone_number_id: str = ""  # ID del número desde el que responde el bot
    whatsapp_verify_token: str = ""     # texto inventado por nosotros, igual al cargado en Meta
    graph_api_version: str = "v24.0"    # versión de la Graph API de Meta

    # --- Seguridad: firma X-Hub-Signature-256 (opcional) ---
    verificar_firma: bool = False
    meta_app_secret: str = ""

    # --- Números autorizados ---
    # Archivo con un número por línea (ruta relativa a la carpeta del proyecto).
    archivo_autorizados: str = "data/autorizados.txt"

    # --- Respuestas ---
    # "eco" devuelve el mismo texto; "ia" consulta al proveedor de IA.
    modo_respuesta: Literal["eco", "ia"] = "eco"
    proveedor_ia: str = "gemini"               # ver app/ia/fabrica.py
    carpeta_skills: str = "skills"             # un .md por skill (ver app/skills.py)
    skill_por_defecto: str = "general"         # la que se usa si no se elige otra
    archivo_ficha: str = "data/ficha_consultora.md"  # contexto de DuE que se suma a todas las skills
    skills_automatico: bool = True             # sin comando, la IA elige la skill

    # --- Memoria de conversación (por número) ---
    memoria_minutos: float = 30                # se olvida después de este tiempo sin mensajes
    memoria_max_mensajes: int = 10             # cuántos mensajes anteriores se le pasan a la IA
    # true: se guarda en un archivo y sobrevive al reinicio, pero el texto de las
    # conversaciones queda escrito en la PC. false: solo en RAM, no toca el disco.
    memoria_en_disco: bool = True
    archivo_memoria: str = "registro/memoria.sqlite"
    ia_busqueda_web: bool = True               # buscar en Google para tener fuentes reales

    # --- Gemini (Google AI Studio) ---
    gemini_api_key: str = ""
    gemini_modelo: str = "gemini-3.5-flash"

    # --- OpenAI (platform.openai.com), por ejemplo GPT Luna ---
    openai_api_key: str = ""
    openai_modelo: str = "gpt-6-luna"

    # --- Audios (transcripción con OpenAI; requiere OPENAI_API_KEY) ---
    transcripcion_modelo: str = "gpt-4o-transcribe-diarize"   # separa quién habló
    transcripcion_modelo_respaldo: str = "gpt-transcribe"     # si el principal falla o se da de baja
    # Audios largos: se parten en bloques y se transcriben en paralelo (necesita ffmpeg).
    audio_partir_desde_segundos: int = 360    # 0 = nunca partir
    audio_bloque_segundos: int = 240          # cuánto dura cada bloque
    audio_bloques_en_paralelo: int = 4        # cuántos bloques se transcriben a la vez
    # Palabras propias (clientes, herramientas, jerga) para que la transcripción las acierte.
    archivo_glosario: str = "data/glosario.txt"
    identificar_hablantes: bool = True                        # "Hablante A" -> el nombre real, si se deduce
    extraer_tareas: bool = True                               # tareas de la reunión + links para agendarlas
    # true agrega también el .ics como archivo. WhatsApp lo muestra como un texto en el
    # teléfono (probado), así que por defecto van solo los links de Google Calendar.
    tareas_archivo_ics: bool = False
    skill_audio: str = "reunion"                              # skill que resume los audios

    # --- Documentos PDF e imágenes (ver app/pdf.py y app/imagenes.py) ---
    skill_documento: str = "documento"                        # skill que lee los PDF
    # true: un PDF escaneado (sin texto) se lee mirando sus páginas como imágenes
    pdf_escaneado_vision: bool = True
    skill_imagen: str = "imagen"                              # skill que mira las fotos
    # Cómo mandar la transcripción completa: docx = acta en Word (resumen + transcripción, editable),
    # txt = archivo de texto, mensaje = pegada debajo del resumen, no = solo el resumen. ("archivo" = txt)
    audio_transcripcion: Literal["docx", "txt", "archivo", "mensaje", "no"] = "docx"

    # --- Confirmar antes de actuar (ver app/confirmacion.py) ---
    # Minutos que el bot espera un "sí" antes de dar la acción por cancelada.
    minutos_confirmacion: float = 10

    # --- Registro de uso y tope diario (ver app/uso.py) ---
    archivo_uso: str = "registro/uso.sqlite"   # base SQLite; sobrevive al reinicio
    limite_consultas_dia: int = 0              # 0 = sin tope; si no, consultas por persona y por día
    # Precios para el costo aproximado del comando /uso. Los de tokens son por millón.
    # En 0 (lo que viene por defecto) no se muestra ningún costo.
    precio_entrada_usd: float = 0.0
    precio_salida_usd: float = 0.0
    precio_audio_minuto_usd: float = 0.0

    # --- Varios ---
    log_level: str = "INFO"

    @model_validator(mode="after")
    def _revisar_valores(self):
        """Valida la configuración apenas se carga, para fallar temprano y claro."""
        obligatorios = {
            "WHATSAPP_TOKEN": self.whatsapp_token,
            "WHATSAPP_PHONE_NUMBER_ID": self.whatsapp_phone_number_id,
            "WHATSAPP_VERIFY_TOKEN": self.whatsapp_verify_token,
        }
        faltantes = [nombre for nombre, valor in obligatorios.items() if not valor]
        if faltantes:
            raise ValueError(
                "Faltan valores en el .env: " + ", ".join(faltantes)
            )

        # En modo IA con Gemini, la clave de Gemini es obligatoria.
        if self.modo_respuesta == "ia" and self.proveedor_ia == "gemini" and not self.gemini_api_key:
            raise ValueError("MODO_RESPUESTA=ia con Gemini requiere GEMINI_API_KEY en el .env")
        if self.modo_respuesta == "ia" and self.proveedor_ia == "openai" and not self.openai_api_key:
            raise ValueError("MODO_RESPUESTA=ia con OpenAI requiere OPENAI_API_KEY en el .env")

        # Si se pide verificar la firma, el App Secret es obligatorio.
        if self.verificar_firma and not self.meta_app_secret:
            raise ValueError(
                "VERIFICAR_FIRMA=true requiere completar META_APP_SECRET en el .env"
            )
        return self


@lru_cache
def obtener_configuracion() -> Configuracion:
    """
    Devuelve la configuración. Se lee una sola vez y queda en memoria
    (@lru_cache), así no se abre el .env en cada mensaje.
    """
    return Configuracion()
