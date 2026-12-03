# Imagen del asistente de WhatsApp.
#
# Construir:  docker compose build
# Correr:     docker compose up -d
#
# La imagen NO lleva claves ni la lista de autorizados:
# - las claves se pasan desde el .env (env_file en docker-compose.yml)
# - data/ y skills/ se montan como carpetas, para editarlas sin reconstruir

# Python oficial, versión "slim" (más liviana)
FROM python:3.12-slim

# PYTHONUNBUFFERED: los logs salen al instante en "docker compose logs"
# PYTHONDONTWRITEBYTECODE: no genera archivos .pyc dentro del contenedor
# TZ: hora de Argentina en los logs (UTC-3, sin horario de verano).
#     Se escribe en formato POSIX porque la imagen slim no trae la base de zonas horarias.
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    TZ="<-03>3"

WORKDIR /app

# ffmpeg: parte los audios largos en bloques para transcribirlos en paralelo
# (ver app/partir_audio.py). Sin ffmpeg el bot funciona igual, pero manda el
# audio entero a OpenAI y una reunión larga tarda bastante más.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# 1) Primero solo las dependencias: Docker guarda este paso en caché y no
#    reinstala todo cada vez que cambia el código.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 2) Después el código y la skill por defecto
COPY app/ ./app/
COPY skills/ ./skills/

# 3) Usuario sin privilegios: si alguien vulnerara el bot, no sería root
RUN useradd --create-home bot && mkdir -p data registro && chown -R bot /app
USER bot

EXPOSE 8000

# Docker revisa cada 30 s que el servidor responda en /salud
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/salud', timeout=4)"

# 0.0.0.0: escucha conexiones que vienen de fuera del contenedor
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
