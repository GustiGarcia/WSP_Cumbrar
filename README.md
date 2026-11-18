# Asistente de WhatsApp (FastAPI)

Servidor en Python que recibe mensajes de WhatsApp por la **WhatsApp Cloud API** de Meta y los responde.
Es la versión "con código propio" del prototipo hecho en n8n.

**Estado actual: Etapa 1 — verificación del webhook + eco** (responde el mismo texto que recibe).

| Etapa | Contenido | Estado |
|---|---|---|
| 1 | Verificación de Meta, recepción, eco, duplicados, firma opcional, números AR | ✅ |
| 2 | Filtro de números autorizados (archivo; después Google Sheets) | pendiente |
| 3 | Respuestas con IA (GPT Luna / Gemini) + skill "perfil de empresa" | pendiente |
| 4 | Docker + docker-compose | pendiente |

---

## 1. Cómo funciona

```
WhatsApp ──> Meta ──POST──> ngrok ──> FastAPI /webhook/whatsapp
                                         │
                                         ├─ (opcional) verifica firma X-Hub-Signature-256
                                         ├─ extrae solo mensajes de TEXTO (ignora statuses)
                                         ├─ descarta duplicados (por id de mensaje)
                                         ├─ responde 200 a Meta ENSEGUIDA
                                         └─ en segundo plano: genera respuesta y la envía
                                                     │
                                         Graph API <─┘  POST /{phone_number_id}/messages
```

### Estructura

```
app/
  main.py            rutas GET/POST del webhook; responde 200 y agenda el trabajo
  config.py          lee el .env y valida que no falte nada
  meta_parser.py     extrae los mensajes de texto del JSON de Meta
  procesador.py      decide qué responder (hoy: eco)
  whatsapp_client.py envía mensajes por la Graph API (con reintento 549/54)
  telefonos.py       normalización de números de Argentina
  seguridad.py       verificación de la firma X-Hub-Signature-256
  duplicados.py      recuerda ids de mensajes ya procesados
  logs.py            formato de los logs en consola
tests/               tests con pytest
```

---

## 2. Instalación (Windows, Python local)

Requisitos: Python 3.10 o superior y ngrok.

En PowerShell, dentro de la carpeta del proyecto:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

> Si `Activate.ps1` da error de "ejecución de scripts deshabilitada", correr una vez:
> `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

### ¿Python local o Docker?

- **Python local (recomendado para desarrollar):** se instala en un minuto, `--reload` aplica los cambios al guardar y se depura fácil desde VS Code.
- **Docker (etapa 4):** empaqueta todo en una imagen que corre igual en cualquier máquina o servidor. Es lo que conviene para dejarlo funcionando en un VPS o en una PC de la oficina.

---

## 3. Configurar el `.env`

```powershell
copy .env.example .env
```

Completar:

| Variable | Dónde se obtiene |
|---|---|
| `WHATSAPP_TOKEN` | Meta for Developers → tu app → WhatsApp → Configuración de la API → token de acceso |
| `WHATSAPP_PHONE_NUMBER_ID` | Misma pantalla: "Identificador del número de teléfono" |
| `WHATSAPP_VERIFY_TOKEN` | Lo inventás vos. **Usá el mismo que tenías en n8n** |
| `GRAPH_API_VERSION` | La versión que aparece en los ejemplos de curl del panel (ej. `v24.0`) |
| `VERIFICAR_FIRMA` / `META_APP_SECRET` | Ver sección 7 |

> ⚠️ El token temporal del panel **vence a las 24 h**. Si un día el bot deja de responder y el log dice
> "Token de WhatsApp vencido o inválido", hay que renovarlo. Para dejarlo funcionando: Business Manager →
> Usuarios del sistema → crear uno con permisos `whatsapp_business_messaging` y `whatsapp_business_management`
> → generar token sin vencimiento.

---

## 4. Correr el servidor

```powershell
uvicorn app.main:app --reload --port 8000
```

Debería aparecer:

```
17:40:01 | INFO    | app.main | Servidor listo. Webhook en /webhook/whatsapp | verificación de firma: desactivada
```

Si falta algo en el `.env`, el servidor no arranca y dice qué variable falta.

---

## 5. Apuntar el webhook de Meta a este servidor (en vez de n8n)

Meta tiene **una sola URL de webhook por app**: o recibe n8n o recibe este servidor, no los dos a la vez.
Como la URL pública (ngrok) y la ruta son las mismas, solo cambia **a qué puerto apunta ngrok**.

1. Cortar el ngrok que apunta a n8n (puerto 5678).
2. Levantar ngrok apuntando al puerto 8000, con tu dominio fijo:
   ```powershell
   ngrok http --url=grant-impending-proven.ngrok-free.dev 8000
   ```
   (en versiones viejas de ngrok el parámetro es `--domain=` en lugar de `--url=`)
3. En Meta for Developers → tu app → WhatsApp → Configuración → Webhook → **Editar**:
   - URL de devolución de llamada: `https://grant-impending-proven.ngrok-free.dev/webhook/whatsapp`
   - Token de verificación: el mismo valor que `WHATSAPP_VERIFY_TOKEN`
   - **Verificar y guardar**. En la consola del servidor tiene que aparecer `Webhook verificado por Meta`.
4. En "Campos del webhook", tener suscripto el campo **messages**.

**Volver a n8n:** cortar este servidor y volver a correr ngrok apuntando al 5678. Si n8n usa el mismo verify token, no hace falta tocar Meta.

---

## 6. Cómo probar la Etapa 1

**a) Tests automáticos**

```powershell
pytest -v
```

**b) Verificación a mano (sin Meta)**, con el servidor corriendo:

```powershell
curl.exe "http://localhost:8000/webhook/whatsapp?hub.mode=subscribe&hub.verify_token=TU_VERIFY_TOKEN&hub.challenge=12345"
```
Tiene que devolver `12345`. Con un token incorrecto devuelve 403.

**c) Mensaje real:** desde un WhatsApp que esté en la lista de destinatarios del número de prueba,
mandá un texto al número de prueba. En la consola:

```
17:42:10 | INFO    | app.main | RECIBIDO <- 5491112345678 (Ana) | hola
17:42:11 | INFO    | app.whatsapp_client | ENVIADO  -> 541112345678 | hola
```

y te llega "hola" de vuelta. Un audio o una imagen se ignoran con un log.

---

## 7. Verificación de firma (opcional)

Meta firma cada POST con el **App Secret** de la app (cabecera `X-Hub-Signature-256`).
Si se activa, el servidor rechaza con 401 cualquier pedido que no venga de Meta.

```
VERIFICAR_FIRMA=true
META_APP_SECRET=<Meta for Developers → Configuración de la app → Básica → Clave secreta de la app>
```

---

## 8. Números de Argentina (549 vs 54)

Los celulares argentinos en formato internacional llevan un 9: `+54 9 11 1234-5678` → `5491112345678`.

- En el webhook, Meta manda el remitente **con** 9.
- Para enviar, Meta a veces solo acepta el número **sin** 9 (`541112345678`), según cómo quedó registrado
  (por ejemplo en la lista de destinatarios del número de prueba). Si no coincide, devuelve el error
  **131030** ("Recipient phone number not in allowed list").

Qué hace el código (`app/telefonos.py`):

1. **Para enviar:** prueba primero el número tal como vino; si Meta responde 131030, reintenta con la otra
   variante (con o sin 9) y lo deja en el log.
2. **Para comparar** (lista de autorizados, etapa 2): convierte todo a una forma única **con 9**, así
   `541112345678` y `5491112345678` cuentan como el mismo número.

Si ninguna de las dos variantes funciona, revisá cómo está cargado el número en la lista de destinatarios
del panel de Meta.

---

## 9. Límites a tener en cuenta

- **Número de prueba:** solo puede enviar a **5 destinatarios** registrados. Para 9 personas hace falta un número propio.
- **Duplicados:** los ids se recuerdan en memoria durante 1 hora. Si se reinicia el servidor, la lista empieza vacía.
- **Segundo plano:** `BackgroundTasks` corre dentro del mismo proceso. Alcanza para este volumen; si el servidor
  se apaga a mitad de una tarea, ese mensaje no se responde.
