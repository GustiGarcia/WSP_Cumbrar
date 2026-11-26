# Levantar el bot desde cero

De una PC con nada instalado al bot contestando por WhatsApp.
Todo en **PowerShell, en Windows**.

> Si ya está todo configurado y solo querés prenderlo, saltá al [atajo](#atajo-si-ya-está-configurado).
> Para el día a día (reconstruir, logs, apagar) está [COMANDOS.md](COMANDOS.md).
> Para usar el bot por WhatsApp, [GUIA-DEL-BOT.md](GUIA-DEL-BOT.md).

---

## Atajo (si ya está configurado)

```powershell
cd "G:\whatsapp Cumbrar"
```

```powershell
docker compose --profile tunel up -d --build
```

```powershell
docker compose logs -f bot
```

Listo. Lo de abajo es para cuando falta algo, o para armarlo en otra máquina.

---

## 1. Lo que hace falta tener

| Qué | Dónde | Para qué |
|---|---|---|
| **Docker Desktop** | docker.com | Corre el bot. Tiene que estar **abierto** antes de cualquier comando |
| **Git** | git-scm.com | Traer el proyecto |
| **Cuenta de ngrok** con dominio fijo | dashboard.ngrok.com | Darle al bot una dirección pública para que Meta le mande los mensajes |
| **App de Meta** con un número de WhatsApp | developers.facebook.com | El número desde el que responde el bot |
| **Clave de OpenAI** con saldo | platform.openai.com | Las respuestas y la transcripción de audios |

Para comprobar que Docker está andando:

```powershell
docker version
```

Si da error, abrí Docker Desktop y esperá a que el ícono deje de moverse.

## 2. Traer el proyecto

Si ya está en `G:\whatsapp Cumbrar`, saltá al paso 3. En una máquina nueva:

```powershell
git clone <url-del-repositorio> "G:\whatsapp Cumbrar"
```

```powershell
cd "G:\whatsapp Cumbrar"
```

## 3. Crear el `.env`

El `.env` tiene las claves y **no está en el repositorio**. Se arma copiando el ejemplo:

```powershell
Copy-Item .env.example .env
```

```powershell
notepad .env
```

Lo mínimo para que arranque:

| Variable | De dónde sale |
|---|---|
| `WHATSAPP_TOKEN` | Meta → tu app → WhatsApp → Configuración de la API. **Usar el token permanente** del System User: el del panel vence a las 24 h |
| `WHATSAPP_PHONE_NUMBER_ID` | La misma pantalla, "Identificador del número de teléfono". **No** es el número |
| `WHATSAPP_VERIFY_TOKEN` | Lo inventás vos. Tiene que ser **igual** al que cargues en Meta en el paso 6 |
| `MODO_RESPUESTA` | `ia` (con `eco` solo repite el mensaje, sirve para probar) |
| `PROVEEDOR_IA` | `openai` |
| `OPENAI_API_KEY` | platform.openai.com → API keys. Se muestra **una sola vez** |

Si vas a levantar también el túnel con Docker:

| Variable | De dónde sale |
|---|---|
| `NGROK_AUTHTOKEN` | dashboard.ngrok.com → Your Authtoken |
| `NGROK_DOMINIO` | El dominio fijo de ngrok, **sin** `https://` |

> El `.env` nunca se sube a git ni se pega en un chat.

## 4. Cargar los números autorizados

El bot **solo responde** a los números de esta lista:

```powershell
Copy-Item data\autorizados.example.txt data\autorizados.txt
```

```powershell
notepad data\autorizados.txt
```

Un número por línea, con el nombre como comentario:

```
+54 261 15 346-9521   # Gustavo Garcia
```

Para Argentina conviene ese formato (código de área + 15), que es el que acepta Meta para enviar.
Igual el bot prueba las otras variantes solo. Los cambios se toman **sin reiniciar**.

## 5. Levantar

Con el túnel incluido (recomendado en una PC sin IP pública):

```powershell
docker compose --profile tunel up -d --build
```

O solo el bot, si vas a correr ngrok aparte:

```powershell
docker compose up -d --build
```

```powershell
ngrok http --url=grant-impending-proven.ngrok-free.dev 8000
```

La primera vez tarda unos minutos (baja Python y las dependencias). Después es casi instantáneo.

**Comprobar que arrancó:**

```powershell
docker compose ps
```

En STATUS tiene que decir `healthy`.

```powershell
Invoke-RestMethod http://localhost:8000/salud
```

```powershell
Invoke-RestMethod https://grant-impending-proven.ngrok-free.dev/salud
```

Si la primera anda y la segunda no, el problema es el túnel, no el bot.

## 6. Apuntar el webhook en Meta

**Solo la primera vez, o si cambia la URL pública.** Con el bot ya levantado:

1. Entrá a developers.facebook.com → tu app → **WhatsApp** → **Configuración**.
2. En **Webhook**, tocá **Editar**.
3. URL de devolución de llamada:
   `https://grant-impending-proven.ngrok-free.dev/webhook/whatsapp`
4. Token de verificación: el mismo que pusiste en `WHATSAPP_VERIFY_TOKEN`.
5. **Verificar y guardar**. Si da error, el bot no está levantado o la URL está mal.
6. En **Campos del webhook**, suscribite a **messages**.

Para comprobarlo sin entrar a Meta (tiene que devolver el número que mandás en `hub.challenge`):

```powershell
Invoke-RestMethod "https://grant-impending-proven.ngrok-free.dev/webhook/whatsapp?hub.mode=subscribe&hub.verify_token=$((Get-Content .env | Select-String '^WHATSAPP_VERIFY_TOKEN=').ToString().Split('=',2)[1])&hub.challenge=12345"
```

## 7. Probar

Dejá los logs a la vista en otra terminal:

```powershell
docker compose logs -f bot
```

Y desde un número autorizado, mandale al bot:

```
/ayuda
```

Tiene que llegar la lista de habilidades. En el log vas a ver `RECIBIDO <-` y después `ENVIADO ->`.

El plan de pruebas completo está en [COMANDOS.md](COMANDOS.md), sección 8.

## 8. Apagar

```powershell
docker compose --profile tunel down
```

---

## Si algo falla

| Lo que ves | Qué suele ser | Qué hacer |
|---|---|---|
| `docker version` da error | Docker Desktop cerrado o todavía arrancando | Abrilo y esperá |
| El contenedor no queda `healthy` | Falta algo en el `.env` | `docker compose logs bot`: el error dice qué variable falta |
| `Faltan valores en el .env` | Una variable obligatoria vacía | Completala y `docker compose up -d` |
| Meta rechaza el webhook al verificar | El bot no está levantado, la URL está mal, o el verify token no coincide | Probá primero el `/salud` público |
| El bot no contesta nada | El número no está en `data/autorizados.txt` | En el log aparece `NO AUTORIZADO` |
| `Recipient phone number not in allowed list` (131030) | El formato del número | Cargalo con el formato del paso 4 |
| `401` en los logs y ninguna respuesta | La firma está activada y el App Secret está mal | Revisá `META_APP_SECRET`, o poné `VERIFICAR_FIRMA=false` |
| "Se agotó la cuota de la IA" | Sin saldo en OpenAI, o demasiadas consultas por minuto | Revisá el saldo en platform.openai.com |
| Todo anda pero no llegan mensajes | ngrok caído o apuntando a otro puerto | `docker compose ps`, o mirá la terminal de ngrok |

Para mirar los logs de un error puntual:

```powershell
docker compose logs bot | Select-String -Pattern "ERROR|Traceback"
```

---

## Sin Docker (Python local)

Sirve para desarrollar, porque recarga solo al guardar un archivo.

```powershell
python -m venv .venv
```

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

```powershell
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

Antes hay que apagar el contenedor, o los dos pelean por el puerto 8000.
El `.env`, los autorizados y ngrok funcionan igual.
