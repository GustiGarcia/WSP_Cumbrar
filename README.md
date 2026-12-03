# Asistente de WhatsApp (FastAPI)

Servidor en Python que recibe mensajes de WhatsApp por la **WhatsApp Cloud API** de Meta y los responde.
Es la versión "con código propio" del prototipo hecho en n8n.

**Estado actual: funcionando con el número real de la consultora** (+54 9 261 389-2309), probado
por WhatsApp de punta a punta. 272 tests.

| Etapa | Contenido | Estado |
|---|---|---|
| 1 | Verificación de Meta, recepción, eco, duplicados, firma, números AR | ✅ |
| 2 | Filtro de números autorizados (archivo; después Google Sheets) | ✅ |
| 3 | Respuestas con IA (Gemini y OpenAI, intercambiables) + skills en Markdown | ✅ |
| 4 | Docker + docker-compose (con túnel ngrok opcional) | ✅ |
| 5 | Varias skills con enrutador y memoria de conversación | ✅ |
| 6 | Audios de reuniones: transcripción con hablantes, resumen y acta en Word | ✅ |
| 7 | Tareas de la reunión con link al calendario | ✅ |
| 8 | Registro de uso, costo y tope diario por persona (`/uso`) | ✅ |
| 9 | Documentos PDF e imágenes | ✅ |

Falta activar la **verificación de firma** (el código está, falta el App Secret de Meta) y pasar la
memoria de conversación a disco, para que no se borre al reiniciar. Lo demás pendiente, en la
bitácora.

Registro de trabajo, decisiones, costos y tareas pendientes: [docs/BITACORA.md](docs/BITACORA.md).
Decisiones pendientes (IA, número, pagos, alojamiento) con opciones y costos: [docs/DECISIONES.md](docs/DECISIONES.md).
Levantarlo desde cero, paso a paso: [docs/LEVANTAR-DESDE-CERO.md](docs/LEVANTAR-DESDE-CERO.md).
Comandos del día a día (reconstruir, logs, tests) y el plan de pruebas: [docs/COMANDOS.md](docs/COMANDOS.md).
**Guía para las personas que usan el bot** (comandos, archivos, límites y privacidad): [docs/GUIA-DEL-BOT.md](docs/GUIA-DEL-BOT.md).
Preparación de la defensa (guion de la demo, qué mostrar, preguntas probables): [docs/DEFENSA.md](docs/DEFENSA.md).

---

## 1. Cómo funciona

```
WhatsApp ──> Meta ──POST──> ngrok ──> FastAPI /webhook/whatsapp
                                         │
                                         ├─ (opcional) verifica firma X-Hub-Signature-256
                                         ├─ extrae solo mensajes de TEXTO (ignora statuses)
                                         ├─ descarta duplicados (por id de mensaje)
                                         ├─ responde 200 a Meta ENSEGUIDA
                                         └─ en segundo plano:
                                              ├─ ¿autorizado? si no, no responde
                                              ├─ genera respuesta: eco, o IA + skill (Markdown)
                                              └─ la envía (dividida si supera 4000 caracteres)
                                                     │
                                         Graph API <─┘  POST /{phone_number_id}/messages
```

### Estructura

```
app/
  main.py            rutas GET/POST del webhook; responde 200 y agenda el trabajo
  config.py          lee el .env y valida que no falte nada
  meta_parser.py     extrae del JSON de Meta los mensajes de texto y de audio
  procesador.py      filtra autorizados y decide qué responder (eco o IA)
  respuestas.py      lo que se contesta: el texto y los archivos que lo acompañan
  autorizados.py     lista de números autorizados (fuente archivo; preparado para Sheets)
  skills.py          lee las skills (.md con encabezado)
  enrutador.py       elige la skill: comando, conversación en curso o elección de la IA
  memoria.py         memoria de conversación por persona (en RAM o en SQLite)
  confirmacion.py    acciones que esperan un "sí" antes de ejecutarse
  audio.py           audios: descarga, transcripción, resumen, acta y tareas
  hablantes.py       "Hablante A" -> el nombre real, deducido de lo que se dice
  tareas.py          tareas de la reunión: JSON de la IA, links al calendario y .ics
  pdf.py             documentos PDF: descarga, lectura del texto y respuesta
  imagenes.py        fotos: descarga y consulta a un modelo con visión
  documentos.py      el acta de reunión en Word (python-docx)
  uso.py             registro de consumo en SQLite, tope diario y costo estimado
  ia/
    base.py          interfaz común de proveedores, formato para WhatsApp, fecha de hoy
    gemini.py        proveedor Gemini (con búsqueda en Google para las fuentes)
    openai_api.py    proveedor OpenAI (GPT Luna), con búsqueda web y citas
    transcripcion.py transcripción de audio con OpenAI, separando quién habló
    fabrica.py       elige el proveedor según PROVEEDOR_IA
  whatsapp_client.py envía mensajes y archivos por la Graph API (formatos 549 / 54 / 15)
  telefonos.py       normalización de números de Argentina
  seguridad.py       verificación de la firma X-Hub-Signature-256
  duplicados.py      recuerda ids de mensajes ya procesados
  logs.py            formato de los logs en consola
skills/              una skill por archivo .md (perfil, reunión, competencia, copy...)
data/
  autorizados.example.txt  modelo de la lista (la real, autorizados.txt, no se sube a git)
registro/            base SQLite con el uso (no se sube a git; se crea sola)
plantillas/          acta.docx con el logo de DuE (se arma con scripts/armar_plantilla_acta.py)
scripts/
  probar_firma.py    comprueba la verificación de firma sin esperar un mensaje real
tests/               tests con pytest
docs/BITACORA.md     registro de trabajo, decisiones y pendientes
docs/LEVANTAR-DESDE-CERO.md  de una PC sin nada al bot contestando, con los errores comunes
docs/COMANDOS.md     comandos del día a día (Docker, ngrok, tests) y pruebas por WhatsApp
docs/GUIA-DEL-BOT.md guía para quien USA el bot por WhatsApp (sin tecnicismos)
docs/DEFENSA.md      guion de la demo, qué código mostrar y preguntas probables
docs/DECISIONES.md   decisiones abiertas, con opciones y costos
Dockerfile           receta de la imagen de Docker
docker-compose.yml   cómo levantar el bot (y el túnel ngrok opcional) con Docker
requirements.txt     dependencias para correr el bot
requirements-dev.txt lo anterior + herramientas de desarrollo (pytest)
```

---

## 2. Instalación (Windows, Python local)

Requisitos: Python 3.10 o superior y ngrok.

En PowerShell, dentro de la carpeta del proyecto:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
```

> Si `Activate.ps1` da error de "ejecución de scripts deshabilitada", correr una vez:
> `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

### ¿Python local o Docker?

- **Python local (recomendado para desarrollar):** se instala en un minuto, `--reload` aplica los cambios al guardar y se depura fácil desde VS Code.
- **Docker (etapa 4):** empaqueta todo en una imagen que corre igual en cualquier máquina o servidor. Es lo que conviene para dejarlo funcionando en un VPS o en una PC de la oficina. Ver la sección 10.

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
| `ARCHIVO_AUTORIZADOS` | Ruta de la lista de números (por defecto `data/autorizados.txt`) |
| `MODO_RESPUESTA` | `eco` para probar la conexión; `ia` para responder con Gemini |
| `GEMINI_API_KEY` | [Google AI Studio](https://aistudio.google.com) → Get API key |
| `GEMINI_MODELO` | Un nombre concreto, por ejemplo `gemini-3.5-flash` o `gemini-3.5-flash-lite` (los alias `...-latest` fallan con la API v1) |
| `IA_BUSQUEDA_WEB` | `true` para que Gemini busque en Google y devuelva fuentes reales |
| `CARPETA_SKILLS` / `SKILL_POR_DEFECTO` / `SKILLS_AUTOMATICO` | Skills de la IA (ver sección "Skills") |

### Lista de autorizados

```powershell
copy data\autorizados.example.txt data\autorizados.txt
```

Cargar un número por línea, con código de país; lo que va después de `#` es un comentario.
**Formato recomendado para Argentina:** el que acepta Meta para enviar, `+54 + área sin 0 + 15 + número`:

```
+54 261 15 346-9521   # Gus - Mendoza
+54 11 15 2345-6789   # Ana - CABA
```

Escrito así, el bot responde **al primer intento**. También se aceptan `+54 9 261 346-9521` o
`+54 261 346-9521` (con `+`, espacios o guiones): la persona queda autorizada igual, pero el bot prueba
formatos hasta dar con el que acepta Meta (ver sección 8).

- Los cambios se toman **sin reiniciar** el servidor (se relee el archivo cuando cambia su fecha de modificación).
- Si el archivo no existe, **nadie** está autorizado (falla "cerrado", que es lo seguro).
- A los números que no están en la lista **no se les responde nada**; solo queda un log `NO AUTORIZADO`.
- `autorizados.txt` está en `.gitignore` porque contiene datos personales.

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

### Cómo probar la Etapa 2 (filtro)

1. Con tu número en `data/autorizados.txt`, mandá un mensaje: responde igual que antes.
2. Comentá tu número (poné `#` adelante) y guardá, **sin reiniciar el servidor**. En la consola aparece
   `Lista de autorizados cargada: N números` al llegar el próximo mensaje.
3. Mandá otro mensaje: no llega respuesta y en la consola aparece:
   ```
   17:50:02 | INFO    | app.procesador | NO AUTORIZADO: 5491112345678 (Ana) -> no se responde
   ```
4. Sacá el `#`, guardá y volvé a probar: responde de nuevo.

Tests específicos: `pytest tests/test_autorizados.py tests/test_procesador.py -v`

### Cómo probar la Etapa 3 (Gemini)

1. En el `.env`: `MODO_RESPUESTA=ia` y tu `GEMINI_API_KEY`. Reiniciar el servidor; tiene que mostrar
   `Modo IA: proveedor=gemini | modelo=... | búsqueda web=sí | skill=skills/perfil_empresa.md`.
2. Mandá por WhatsApp: `perfil de Mercado Libre`. En la consola:
   ```
   RECIBIDO <- 5491112345678 (Ana) | perfil de Mercado Libre
   IA (gemini) respondió en 6.3 s | tokens entrada=812 salida=402 | fuentes=4
   ENVIADO  -> 541112345678 | *Perfil: Mercado Libre* ...
   ```
   La respuesta trae cada dato con su fuente y, al final, *Fuentes web consultadas* con los links.
3. Probá un dato que no exista (por ejemplo una empresa inventada): tiene que decir **No encontrado**.
4. Editá `skills/perfil_empresa.md` (por ejemplo agregá un campo) y volvé a preguntar: el cambio se aplica
   **sin reiniciar**.
5. Poné una `GEMINI_API_KEY` inválida: el usuario recibe "No pude procesar tu consulta..." y el error queda en el log.

---

## La IA: skills y proveedores

### Skills

Cada skill es un archivo Markdown en `skills/` con un encabezado y, abajo, las instrucciones para la IA.
Es el mismo formato que usan las skills de Claude (encabezado + instrucciones), pero las lee nuestro bot:
**no se descargan de Claude**. Se puede copiar el texto de una skill de Claude si es solo instrucciones
(las que traen scripts no funcionan acá).

```
---
nombre: perfil
descripcion: Arma el perfil de una empresa con datos públicos y la fuente de cada dato.
comando: /perfil          (opcional; por defecto "/" + nombre)
busqueda_web: si          (opcional; "no" para skills que no buscan en la web)
---
# Instrucciones para la IA...
```

| Skill | Comando | Busca en la web | Para qué |
|---|---|---|---|
| `perfil_empresa.md` | `/perfil` | sí | Perfil de una empresa, cada dato con su fuente |
| `resumen_reunion.md` | `/reunion` | no | Resumen de notas o transcripción: temas, decisiones, tareas |
| `documento.md` | `/documento` | no | Lee un PDF y lo resume o responde preguntas, citando las páginas |
| `imagen.md` | `/imagen` | no | Mira una foto (pizarrón, factura, captura) y la describe o transcribe |
| `general.md` | `/general` | sí | Consultas generales (es la skill por defecto) |
| `competencia.md` | `/competencia` | sí | Competidores: posicionamiento, mensajes, oportunidades y amenazas |
| `contenido.md` | `/contenido` | no | Post de redes, mail o newsletter, blog, gacetilla o caso de éxito |
| `plan_campana.md` | `/plan` | no | Plan de campaña: objetivo, público, mensajes, canales, calendario, métricas |
| `copy.md` | `/copy` | no | Textos de una página o landing orientados a conversión |

Las últimas cuatro están **adaptadas** (traducidas, resumidas y con formato de WhatsApp) de skills públicas del
catálogo de DuE: `competitive-brief`, `draft-content` y `campaign-plan` de *anthropics/knowledge-work-plugins*
(licencia Apache-2.0) y `copywriting` de *coreyhaines31/marketingskills* (licencia MIT). El origen figura en el
campo `origen:` de cada archivo.

**Ficha de la consultora** (`data/ficha_consultora.md`, modelo en `data/ficha_consultora.example.md`): qué hace
DuE, servicios, clientes, equipo y tono. Se suma al final de las instrucciones de **todas** las skills, así las
respuestas tienen contexto propio. Los comentarios `<!-- -->` del archivo no se le mandan a la IA, y la ficha se
corta en 4000 caracteres porque va en cada consulta. No se sube a git (puede tener nombres de clientes).

**Lista de comandos automática:** en las instrucciones de una skill, `{{SKILLS_DISPONIBLES}}` se reemplaza por la
lista real de comandos. La skill `general` la usa para contar qué sabe hacer el bot: si se agrega una skill, ya la
menciona sin tocar nada.

**Cómo elige el bot la skill** (`app/enrutador.py`):

1. `/ayuda` → lista de comandos, sin usar la IA.
2. `/comando consulta` → esa skill (por ejemplo `/perfil Acomat Mendoza`).
3. `/nuevo` → borra la memoria de la conversación.
4. Sin comando y con una conversación en curso → sigue con la **misma skill** (ver "Memoria de conversación").
5. Sin comando y sin conversación, con `SKILLS_AUTOMATICO=true` → la IA elige la skill con una consulta corta,
   sin búsqueda web.
6. Si no se puede elegir → `SKILL_POR_DEFECTO` (`general`).

**Agregar una skill:** crear otro `.md` en `skills/` con su encabezado. No hay que tocar código ni reiniciar:
las skills se leen en cada mensaje (en Docker, la carpeta está montada). El log de arranque muestra las skills
cargadas: `Skills: /competencia, /contenido, /copy, /general, /perfil, /plan, /reunion | ...`.

### Memoria de conversación

El bot recuerda los últimos mensajes de cada persona (`app/memoria.py`), así una conversación puede tener
varias idas y vueltas:

- **Si el bot pregunta algo y respondés sin comando**, la respuesta va a **la misma skill**, con lo que se habló
  antes. Ejemplo: `/copy mejorame este título…` → *"¿A qué cliente apuntan?"* → `marketing digital` → 3 títulos.
- **Un comando** (`/perfil …`, `/reunion …`) empieza un tema nuevo, sin arrastrar lo anterior.
- **`/nuevo`** borra la memoria y empieza de cero.
- **Después de resumir un audio** se puede preguntar sobre esa reunión (*"¿qué tareas le quedaron a Martín?"*).
- Se olvida a los `MEMORIA_MINUTOS` (30) sin mensajes, o con `/nuevo`. Se le pasan a la IA los
  últimos `MEMORIA_MAX_MENSAJES` (10).
- En los logs: `SKILL: copy (conversación) | memoria: 2 mensajes`.

**Dónde se guarda** (`MEMORIA_EN_DISCO`):

| | `true` (por defecto) | `false` |
|---|---|---|
| Dónde | Un archivo SQLite (`registro/memoria.sqlite`) | Solo en RAM |
| Al reiniciar el bot | **Se mantiene**: reconstruir el contenedor no corta el hilo de nadie | Se pierde |
| Con varios procesos | Todos ven la misma conversación | Cada proceso tiene la suya, y las respuestas salen inconsistentes |
| El texto en el disco | **Queda escrito** en la PC donde corre el bot | Nunca toca el disco |

Las dos formas son clases con la misma interfaz (`MemoriaConversaciones` y `MemoriaEnDisco`), y el
procesador usa la que diga el `.env` sin saber cuál es. Hay un test que compara las dos interfaces
para que no se desfasen.

**Por qué es una decisión y no una mejora obvia:** guardar en disco es lo que hace que la
conversación aguante un reinicio, pero también es el **único lugar donde se persiste el texto** de lo
que se habla con el bot, que puede incluir datos de clientes. (El registro de uso, a propósito, no
guarda texto.) Por eso la memoria en disco **borra sola lo vencido** en cada consulta: el archivo
tiene las conversaciones de los últimos 30 minutos, no un historial. Si la consultora prefiere que
nada se escriba, `MEMORIA_EN_DISCO=false` y vuelve a ser como antes.

### Confirmar antes de actuar

**El bot no manda, no agenda y no escribe en ningún lado por su cuenta.** Prepara la acción, muestra
lo que va a hacer y espera un "sí" (`app/confirmacion.py`).

El primer uso es reenviarle algo a otra persona de la consultora:

```
Vos:  /mandar Laura
Bot:  📨 Le voy a mandar esto a *Laura Perez*:

      [tu última respuesta]

      ¿Lo mando? Contestá *sí* o *no*.
Vos:  dale
Bot:  ✅ Listo, se lo mandé a *Laura Perez*.
```

A Laura le llega con el encabezado *"📨 De parte de Gus"*, así sabe de dónde salió.

| Detalle | |
|---|---|
| Qué cuenta como "sí" | `sí`, `dale`, `ok`, `confirmo`, `mandalo`, `de una`… (ver `CONFIRMACIONES`) |
| Qué cuenta como "no" | `no`, `cancelá`, `mejor no`, `olvidalo`, `todavía no`… |
| Cualquier otra cosa | **Se cancela la acción** y el mensaje sigue su camino normal. Ante la duda, no se actúa |
| Mensajes largos | No se leen como respuesta: *"no sé si mandarlo"* empieza con "no" pero es otro mensaje, no una negación |
| Si no se contesta | La acción se vence sola a los `MINUTOS_CONFIRMACION` (10) |
| A quién se le puede mandar | Solo a gente de `data/autorizados.txt`, buscada **por nombre** (lo que está después del `#`) |
| Si hay dos "Laura" | Se piden las dos y se pide que se aclare: el bot no elige por su cuenta |

**Por qué las acciones pendientes viven en RAM** (a diferencia de la memoria de conversación): si el
bot se reinicia, se pierden, y eso es lo correcto. Es preferible que alguien tenga que volver a pedir
algo a que el bot ejecute, media hora después y tras un reinicio, algo que la persona ya dio por
cancelado.

Este mecanismo es la base de todo lo que escriba hacia afuera: agendar en Google Calendar, registrar
planillas en un Sheet o mandar un mail van a usar el mismo camino, agregando un tipo de
`AccionPendiente` y su ejecución.

### Audios de reuniones

Se le puede mandar al bot **una nota de voz o un archivo de audio** (MP3, M4A, OGG, WAV…) con una reunión grabada:

1. El bot responde enseguida: *"🎙️ Recibí el audio. Lo estoy transcribiendo y resumiendo…"*.
2. Descarga el audio de Meta (`descargar_media` en `app/whatsapp_client.py`).
3. Lo transcribe con OpenAI (`app/ia/transcripcion.py`) **separando quién habló** (Hablante A, B…) y,
   con `IDENTIFICAR_HABLANTES=true`, les pone **el nombre real** (`app/hablantes.py`): una consulta corta
   deduce quién es quién de lo que se dice ("hola, soy Laura"). Quien no se pueda identificar queda
   como "Hablante A".
4. Le pasa la transcripción a la skill `reunion` y manda el resumen: participantes, temas, decisiones,
   tareas con responsable y fecha, y próximos pasos.
5. Con `EXTRAER_TAREAS=true`, saca **las tareas** de la reunión y manda **un link por tarea** para
   agregarla al calendario (ver "Tareas al calendario" abajo).
6. Manda un **acta de reunión en Word** con el resumen, las tareas y la transcripción completa
   (ver `AUDIO_TRANSCRIPCION` abajo).

| Detalle | |
|---|---|
| Nombres | `IDENTIFICAR_HABLANTES=true` reemplaza "Hablante A" por el nombre real cuando se deduce de la conversación |
| Tamaño máximo | 25 MB (límite de OpenAI). Una nota de voz de 1 hora suele entrar |
| Tiempo | El bot avisa al recibirlo cuánto dura el audio y cuánto va a tardar. Pruebas reales: 11 min sin partir, 5,2 min; 6,6 min partido en 2 bloques, 2,3 min y 3,2 min en dos corridas del mismo audio (la API varía bastante). El piso lo marca el bloque más largo, así que cuanto más largo el audio, más se nota |
| Audios largos | Desde `AUDIO_PARTIR_DESDE_SEGUNDOS` (6 min) el audio se parte con **ffmpeg** en bloques de `AUDIO_BLOQUE_SEGUNDOS` (4 min) y se transcriben `AUDIO_BLOQUES_EN_PARALELO` (4) a la vez. Sin ffmpeg, o si falla, se manda entero |
| Modelos | `TRANSCRIPCION_MODELO=gpt-4o-transcribe-diarize` (separa hablantes, baja anunciada el 26/02/2027) y respaldo automático `gpt-transcribe` (sin hablantes) |
| Formatos no soportados | AMR y AAC sin contenedor: el bot pide mandarlo como nota de voz o MP3/M4A/OGG |
| Privacidad | El audio **no se guarda**: se procesa en memoria. Avisar a los participantes antes de grabar |
| Requisito | `OPENAI_API_KEY` (aunque las respuestas usen Gemini) y `MODO_RESPUESTA=ia` |

**Transcripción completa** (`AUDIO_TRANSCRIPCION`):

| Valor | Qué manda |
|---|---|
| `docx` (por defecto) | El resumen y, después, un **acta de reunión en Word (`.docx`) editable**: fecha, duración, el resumen (con negritas y viñetas), la tabla de tareas y la transcripción completa con el minuto en gris y el hablante en negrita. Ejemplo: [docs/ejemplos/acta_reunion_ejemplo.docx](docs/ejemplos/acta_reunion_ejemplo.docx) |
| `txt` | El resumen y un **`.txt`** con la transcripción completa (`[01:15] Hablante B: ...`) |
| `mensaje` | La transcripción pegada debajo del resumen (en varios mensajes si es larga) |
| `no` | Solo el resumen |

**Transcripción más legible.** Con un solo micrófono, un "sí, sí" corta en varios pedazos a quien está
hablando. Si entre dos tramos de la misma persona hay una intervención corta de otra, esa intervención se mete
entre corchetes dentro del párrafo y el texto sigue de corrido:

```
Hablante D: Sí, está [Hablante C: un poquito más.] la parte [Hablante A: Bueno, bueno.] de control,
```

No se borra nada: queda quién dijo cada cosa. En una reunión real de 11 minutos, la transcripción pasó de
**90 intervenciones a 20**.

**Glosario** (`data/glosario.txt`, modelo en `data/glosario.example.txt`). Los nombres propios y la jerga son lo
que peor transcribe cualquier modelo: en una prueba, "ClickUp" salió "clip-up" y "Acomat" salió "a Comat". El
glosario es una lista de términos (clientes, herramientas, gente del equipo) que se edita sin tocar código.

Se usa de dos formas. Primero se manda en el pedido de transcripción; **el modelo que separa voces
(`gpt-4o-transcribe-diarize`) no lo acepta** (probado el 03/12/2026: responde 400), así que en ese caso se
transcribe sin él y se avisa en el log. Y después, siempre, se corrigen los términos sobre la transcripción: la
IA devuelve el mapa de errores (`{"a Comat": "Acomat"}`) y el reemplazo se hace en Python, así no puede
reescribir la reunión. Es una consulta corta: ~2 s.

**`/nombres`: el acta con los nombres reales.** Si nadie se presentó en la reunión, el acta queda con
"Hablante A", "Hablante B"... y el bot avisa cómo corregirlo. Con `/nombres A=Laura, B=Martín` rehace el acta del
último audio con esos nombres: en la transcripción, en el resumen y en el responsable de cada tarea. No consulta a
la IA, así que es instantáneo y no gasta.

- Sirve también para corregir un nombre que la IA dedujo mal: `/nombres A=Sofía` pisa su "A = Laura".
- Se puede hacer de a partes: un segundo `/nombres C=Juan` suma a lo anterior.
- Avisa qué letras no existen en la reunión y cuáles siguen sin nombre.
- El último audio de cada persona se recuerda 6 horas, solo en memoria (`app/ultimo_audio.py`). El audio en sí
  nunca se guarda: solo el texto.

**`/planilla`: un Excel con lo que pidas.** `/planilla objetivos del trimestre para Acomat, con indicador y meta`
o `/planilla plan de contenidos de diciembre` devuelven un `.xlsx` listo para usar (ejemplo:
[docs/ejemplos/planilla_objetivos_ejemplo.xlsx](docs/ejemplos/planilla_objetivos_ejemplo.xlsx)). También responde
a `/excel` y `/tabla`.

- **La IA no arma el archivo:** devuelve solo los datos en JSON (título, hojas, columnas y filas). El bot los
  valida (hasta 5 hojas, 500 filas y 20 columnas) y arma el Excel con openpyxl (`app/planillas.py`): encabezado
  en negrita, filtros, primera fila fija, ancho de columnas, fechas como fechas, números y porcentajes como números.
- **Sin fórmulas:** una celda que empieza con `=` se guarda como texto. Así un dato raro no se convierte en una
  fórmula que se ejecuta al abrir el archivo.
- **Solo, `/planilla`** pasa a Excel la última respuesta del bot (por ejemplo, un plan de campaña).
- **Se puede ir corrigiendo:** `/planilla agregale una columna de presupuesto` recibe la planilla anterior y la
  devuelve modificada. La última planilla de cada persona se recuerda 6 horas, solo en memoria.
- Usa la IA (sin búsqueda web), así que cuenta para el tope diario. En la prueba real tardó 6,5 s y 3,5 s el cambio.

**Audios largos.** Transcribir una reunión entera es lento, así que desde 6 minutos el bot la parte en bloques
y los transcribe en paralelo (`app/partir_audio.py`, con ffmpeg, que viene en la imagen de Docker).

Cada bloque numera sus hablantes por su cuenta, así que el "Hablante A" del bloque 2 pasa a llamarse `A2`: no se
puede dar por hecho que sea la misma persona. Después, la identificación de hablantes puede unificarlos por nombre
(a la IA se le muestran trozos de toda la reunión, no solo el principio). Si no se los puede identificar, el acta
aclara que las etiquetas con número son de otra parte del audio.

El acta se arma con `python-docx` (`app/documentos.py`) **sobre `plantillas/acta.docx`**, que lleva el
logo de DuE en el encabezado y el pie de la consultora. Esa plantilla se genera con
`scripts/armar_plantilla_acta.py` a partir de `plantillas/DUE_G.jpg` (el script recorta el margen del
logo y le pasa el fondo gris a blanco). Si se borra la plantilla, las actas salen igual, sin el logo. El archivo se sube a Meta
(`POST /{phone_number_id}/media`) y se manda como documento (`enviar_documento` en `app/whatsapp_client.py`). Se guarda en UTF-8 con marca, para que los acentos se vean bien en el Bloc de notas.

### Documentos PDF

Se le puede mandar al bot **un PDF** y, en la leyenda del archivo, lo que quiere que haga con él
(`app/pdf.py`):

1. Responde enseguida: *"📄 Recibí el documento. Lo estoy leyendo…"*.
2. Lo descarga de Meta y le saca el texto con **pypdf**. Este paso no usa IA: es lectura del archivo.
   Las páginas quedan numeradas en el texto, así la IA puede citar "(pág. 3)".
3. Le pasa el texto a la skill `documento` junto con el pedido de la leyenda. Sin leyenda, resume.

Ejemplo real, con el contrato de prueba de [docs/ejemplos/contrato_ejemplo.pdf](docs/ejemplos/contrato_ejemplo.pdf)
y la leyenda *"cuánto hay que pagar y cuándo?"*:

```
📄 _contrato_acomat.pdf (5 páginas)_

Hay que pagar *USD 2.500 por mes*, entre el día 1 y el 10 de cada mes (pág. 3).
El contrato empieza el *1/12/2026* y dura 6 meses (págs. 2 y 4).

Si se paga fuera de término, se aplica una mora del 2% mensual (pág. 3).
```

| Detalle | |
|---|---|
| Qué acepta | PDF, por tipo (`application/pdf`) o por la extensión del nombre |
| Tamaño máximo | 20 MB |
| Largo máximo | 60.000 caracteres (unos 15.000 tokens). Si el PDF es más largo se lee el principio, se le avisa a la IA y el mensaje lo aclara |
| **PDF escaneado** | Un PDF hecho de imágenes no tiene texto que sacar. Con `PDF_ESCANEADO_VISION=true` (por defecto), cada página se convierte en imagen y se la mira con el modelo de visión. La respuesta avisa que se leyó así. Si el modelo no acepta imágenes, se dice con claridad en vez de inventar |
| PDF con contraseña o dañado | Avisa que no pudo abrirlo y sugiere mandarlo sin contraseña |
| Privacidad | El PDF **no se guarda**: se procesa en memoria y se descarta. Igual pasa por la IA, así que conviene acordarlo con la consultora antes de mandar documentos de clientes |
| Memoria | El documento queda en la conversación: se puede seguir preguntando sobre él sin volver a mandarlo |
| Tope diario | Se mira **antes de descargar** el archivo |

### PDF escaneados

Un PDF hecho de fotos de páginas no tiene texto adentro: `pypdf` no devuelve nada. Antes el bot
avisaba y no hacía nada más; ahora convierte cada página en una imagen (`pypdfium2`) y se las manda
al modelo de visión, que es la misma capacidad que usa para las fotos.

Prueba real con [docs/ejemplos/remito_escaneado.pdf](docs/ejemplos/remito_escaneado.pdf), un remito
simulado, preguntando *"cuántos bultos y qué faltó?"*:

```
📄 _remito_escaneado.pdf (1 página)_

El remito indica *22 bultos* en total. (pág. 1)

Figuran como faltantes *12 lavandinas de 1 L* y *6 jabones en polvo de 3 kg*.
El detergente se entregó completo. (pág. 1)

📷 _El PDF no tiene texto: lo leí mirando las páginas como imágenes.
Revisá los números y los nombres antes de darlos por ciertos._
```

| Detalle | |
|---|---|
| Cuántas páginas | Las primeras **5** (`PAGINAS_MAXIMAS_ESCANEADO`). Cada página cuesta como una foto, y la respuesta avisa si el documento tenía más |
| Calidad | Se renderiza a unos 144 puntos por pulgada y se manda en JPEG: alcanza para leer y no infla el costo |
| El aviso | **Siempre** se agrega al final: leer de una imagen es menos confiable que leer texto, y quien lo recibe tiene que saberlo |
| Si el modelo no ve imágenes | Se avisa que el PDF está escaneado, como antes. No se inventa nada |
| Para apagarlo | `PDF_ESCANEADO_VISION=false` |

### Imágenes

Se le puede mandar **una foto** con lo que quiere que haga en la leyenda (`app/imagenes.py`). Sirve
para lo que aparece todo el tiempo en una consultora: la foto de un pizarrón después de una reunión,
una factura, la captura de un error. Sin leyenda, la describe y transcribe lo que se lea.

Prueba real con [docs/ejemplos/pizarron.jpg](docs/ejemplos/pizarron.jpg) y la leyenda
*"pasame las tareas con el responsable"*:

```
🖼️ - Martin: propuesta — vie 27/11.
- Laura: llamar al proveedor — lun 30/11, 15 hs.
- Gus: armar el informe.
```

Resolvió "viernes" y "lunes" en fechas porque a la skill se le agrega **qué día es hoy**, igual que
a las demás.

**Cómo viaja la foto:** no se sube a ningún lado. Va dentro de la propia consulta, en base64 (una
"data URL" en OpenAI, los bytes directos en Gemini). Para eso, `responder()` recibe ahora un
parámetro `imagenes` (`app/ia/base.py`), que los dos proveedores implementan.

| Detalle | |
|---|---|
| Formatos | JPEG, PNG y WebP. Otros (GIF, por ejemplo) se ignoran, porque los modelos no los aceptan |
| Tamaño máximo | 5 MB, que es también el límite de WhatsApp |
| Cómo puede llegar | Como foto o adjuntada como archivo |
| Si el modelo no ve | Se explica que hay que configurar un modelo con visión, en vez de dejar a la persona sin respuesta |
| Privacidad | La foto **no se guarda**: se procesa en memoria. Igual pasa por la IA |
| Qué pide la skill | Transcribir **tal cual**, no completar lo tapado o borroso ("[no se lee]") y avisar cuando un número no está nítido: un monto o un CUIT mal leído causa un problema de verdad |

### Tareas al calendario

Con `EXTRAER_TAREAS=true` (por defecto), después del resumen se le hace a la IA **una segunda consulta corta**
que devuelve las tareas como datos, no como texto (`app/tareas.py`):

```json
[{"titulo": "Mandar la propuesta económica", "responsable": "Martín", "fecha": "2026-11-27", "hora": null}]
```

A la consulta se le dice **qué día es hoy**, así la IA resuelve las fechas habladas ("el viernes",
"la semana que viene"). Las fechas que caen fuera de la ventana razonable (de ayer a un año) se descartan
y la tarea queda "sin fecha", para que un año mal puesto por la IA no termine en el calendario.

Con esas tareas se arman tres cosas:

1. **La lista en el mensaje de WhatsApp**, con la fecha a la vista y **un link por tarea** que abre
   Google Calendar con el evento ya cargado: la persona solo toca "Guardar".

   ```
   *📅 Tareas detectadas*
   _Tocá el link de cada una para agregarla al calendario._

   1. Martín — Mandar la propuesta económica — _vie 27/11_
   https://calendar.google.com/calendar/render?action=TEMPLATE&text=...
   ```
2. **La tabla de tareas en el acta de Word** (tarea, responsable, para cuándo).
3. Si se activa `TAREAS_ARCHIVO_ICS=true`, además un **archivo `.ics`** para importar en la computadora.
   Ejemplo: [docs/ejemplos/tareas_ejemplo.ics](docs/ejemplos/tareas_ejemplo.ics)

**El bot no agenda nada por su cuenta**: deja el link y la persona decide. Es a propósito, porque la IA se
puede equivocar con una fecha hablada.

**Por qué links y no el archivo `.ics`:** el `.ics` es el formato estándar de calendario (RFC 5545) y era
la primera versión, pero en la prueba real **WhatsApp lo abrió como si fuera un texto** en lugar de
ofrecer el calendario. El link funciona en cualquier teléfono y no necesita credenciales ni conectar el bot
a ningún calendario: es una URL armada a mano, con la zona horaria de Argentina incluida para que un evento
con hora no se corra.

| Detalle | |
|---|---|
| Qué no hace | No crea el evento solo: eso necesita la API de Google Calendar, una cuenta de servicio y decidir de quién es el calendario (etapa 7 en [docs/DECISIONES.md](docs/DECISIONES.md)) |
| Tareas sin fecha | Van en la lista y en el acta, pero sin link: no hay día que poner |
| Hora | Si en la reunión se dice una hora, el evento dura 1 hora; si no, es un evento de todo el día |
| Si la IA falla | Se manda el resumen igual, sin tareas (`tareas_y_archivo` en `app/tareas.py`) |
| Costo | Una consulta corta extra por reunión, sin búsqueda web |
| Desde texto | También funciona con notas escritas, no solo con audios: la skill lo pide con `tareas: si` en su encabezado (ver `skills/resumen_reunion.md`) |

Si se activa el `.ics`, el archivo se escribe a mano (son unas pocas líneas de texto con formato fijo) para no
agregar dependencias. Lo único delicado: las líneas van separadas por `

`, no pueden pasar de 75 bytes
(si pasan se cortan y la siguiente empieza con un espacio) y hay que escapar la coma, el punto y coma y la barra.
Además, **Meta rechaza `text/calendar`** al subir documentos (error 100): el mismo archivo declarado como
`text/plain` sí lo acepta.

### La IA sabe qué día es hoy

Los modelos se entrenaron hace meses y **no saben la fecha**. En la primera prueba real, ante "Martín manda la
propuesta el viernes", el resumen contestaba *"fecha exacta: No mencionado"*. Por eso a las instrucciones de
cada skill se les agrega la fecha de hoy antes de mandarlas (`con_fecha_de_hoy` en `app/ia/base.py`), con el
pedido de escribir las fechas con día y mes.

### Fuentes reales

Con `IA_BUSQUEDA_WEB=true`, Gemini usa la herramienta **Google Search** antes de responder ("grounding").
La API devuelve qué páginas consultó y el bot las agrega al final del mensaje. Sin búsqueda, el modelo
respondería de memoria y podría inventar fuentes.

**Si no hay búsqueda** (`IA_BUSQUEDA_WEB=false`, o se agotó la cuota de búsqueda y Google devuelve el error
**429 RESOURCE_EXHAUSTED**), el bot vuelve a preguntar sin búsqueda, le indica al modelo que no cite fuentes
(escribe "sin verificar") y agrega al final del mensaje: *"Respuesta sin búsqueda web: los datos no están
verificados"*. Si tampoco hay cuota para eso, el usuario recibe "Se agotó por ahora la cuota de consultas a la IA".
El consumo y los límites se ven en https://ai.dev/rate-limit; para más cuota hay que activar la facturación
en Google AI Studio.

> Los links que devuelve Google son redirecciones (`vertexaisearch.cloud.google.com/...`): funcionan, pero son largos.
> Revisá también las condiciones de uso de Grounding with Google Search (piden mostrar las sugerencias de búsqueda
> de Google en las interfaces que lo permitan).

### Proveedores de IA: Gemini u OpenAI

El procesador solo conoce la **interfaz** `ProveedorIA` (`app/ia/base.py`): un método
`responder(pregunta, instrucciones)` que devuelve un `RespuestaIA` (texto, fuentes, tokens, si buscó en la web).
Se elige con `PROVEEDOR_IA` en el `.env`:

| `PROVEEDOR_IA` | Archivo | Clave | Modelo | Búsqueda web |
|---|---|---|---|---|
| `gemini` | `app/ia/gemini.py` | `GEMINI_API_KEY` | `GEMINI_MODELO` | Google Search (grounding) |
| `openai` | `app/ia/openai_api.py` | `OPENAI_API_KEY` | `OPENAI_MODELO` | Herramienta `web_search` de la Responses API |

Con OpenAI, las fuentes salen de las citas (`url_citation`) que devuelve la API; se les saca el `?utm_source=openai`
y los links que el modelo pone dentro del texto se reducen al nombre del sitio (los links completos van al final).

### Elegir el modelo de OpenAI

1. **Ver qué modelos puede usar tu clave** (lista oficial de la cuenta):
   ```powershell
   curl.exe https://api.openai.com/v1/models -H "Authorization: Bearer <tu OPENAI_API_KEY>"
   ```
   o en https://platform.openai.com → Settings → Limits (muestra los modelos y sus límites).
2. **Comparar precios** en https://platform.openai.com/docs/pricing: para este bot alcanza un modelo chico y barato
   de la familia Luna (por ejemplo `gpt-6-luna`).
3. Ponerlo en `OPENAI_MODELO` y reiniciar (`docker compose up -d`). En el log de arranque se ve el modelo en uso:
   `Modo IA: proveedor=openai | modelo=... | búsqueda web=sí`.
4. Si ese modelo no acepta la búsqueda web, el bot responde igual pero marcado como *sin verificar*
   y deja un `WARNING` en el log: probar con otro modelo.

### Agregar otro proveedor

1. Crear `app/ia/<nombre>.py` con una clase que tenga `nombre = "<nombre>"` y `async responder(pregunta, instrucciones)`.
2. Agregar su clave y su modelo en `app/config.py` y en `.env.example`.
3. Registrarlo en `app/ia/fabrica.py` (un `if` y el nombre en `PROVEEDORES_DISPONIBLES`).

### Costos y privacidad

Precios de los modelos que usa el bot, de la página oficial de OpenAI
([developers.openai.com/api/docs/pricing](https://developers.openai.com/api/docs/pricing),
consultada el 25/11/2026 — conviene volver a mirarla antes de presupuestar):

| Modelo | Para qué | Precio |
|---|---|---|
| `gpt-6-luna` | Las respuestas | USD 0,10 por millón de tokens de entrada · USD 0,50 por millón de salida |
| `gpt-4o-transcribe-diarize` | Transcribir separando hablantes | USD 0,006 por minuto de audio |
| `gpt-transcribe` | Respaldo, sin separar hablantes | USD 0,0045 por minuto |

Esos son los tres valores que van en `PRECIO_ENTRADA_USD`, `PRECIO_SALIDA_USD` y
`PRECIO_AUDIO_MINUTO_USD` para que `/uso` muestre el costo del día.

**Lo que se aprende al mirar los números:** en una reunión grabada, **casi todo el costo es la
transcripción**, no la IA. Una reunión de 30 minutos sale alrededor de USD 0,18 de transcripción, y
las tres consultas a Luna (hablantes, resumen y tareas) suman menos de un centavo. Para las consultas
de texto, con Luna hacen falta más de mil para gastar un dólar. Es un cálculo aproximado, hecho sobre
unos 150 tokens por minuto de habla: el dato exacto de cada día lo da `/uso`.

Otras cosas a tener en cuenta:

- Cada consulta registra en el log los tokens de entrada y salida, y queda anotada en el registro de
  uso (sección 6.5), que es lo que permite saber el gasto real en vez de estimarlo.
- Los tokens de la transcripción **no** se cuentan como tokens: el precio por minuto ya los incluye,
  así que si se contaran los dos se estaría cobrando dos veces.
- El nivel **gratuito** de la API de Gemini puede usar los datos para mejorar los productos de Google.
  Con datos de clientes de la consultora, conviene activar la facturación (nivel pago).
- A los números no autorizados no se les consulta la IA: no generan costo.
- `gpt-4o-transcribe-diarize` tiene **baja anunciada para el 26/02/2027**. El reemplazo que separa
  hablantes hay que elegirlo antes de esa fecha; `gpt-transcribe` es más barato pero no los separa.

---

## 6.5. Registro de uso y tope diario

El bot anota en una base SQLite (`registro/uso.sqlite`) cuántas consultas hace cada persona y
cuántos tokens gasta (`app/uso.py`). Sirve para dos cosas distintas:

- **Un tope por persona y por día** (`LIMITE_CONSULTAS_DIA`, 0 = sin tope). Sin esto, con la clave de
  OpenAI de la consultora y nueve personas, nada impide que alguien mande veinte audios de 25 MB.
  Cuando alguien llega al tope, el bot se lo dice y **no consulta a la IA**; `/ayuda`, `/nuevo` y `/uso`
  siguen funcionando igual.
- **Saber cuánto cuesta de verdad**, con datos en vez de estimaciones. El comando `/uso` muestra:

```
*📊 Uso de hoy*

*Vos:* 7 de 30 consultas · 21.500 tokens
      1 audio, 2 min
*Todo el bot:* 23 consultas · 71.000 tokens
      3 audios, 14 min

_Costo aproximado del día: USD 0.37_
```

Si todavía no hubo consultas, lo dice con esas palabras en vez de mostrar una fila de ceros, que
parecía un error. El costo solo aparece si se cargan los precios en el `.env` (`PRECIO_ENTRADA_USD` y
`PRECIO_SALIDA_USD` por millón de tokens, `PRECIO_AUDIO_MINUTO_USD` por minuto de audio). Se dejan
en 0 por defecto porque cambian seguido y dependen del modelo: hay que copiarlos de la página de
precios del proveedor.

| Detalle | |
|---|---|
| Qué se guarda | Número, skill, fecha y hora, tipo (texto o audio), tokens y segundos de audio |
| Qué **no** se guarda | Ni el texto de los mensajes ni las respuestas |
| Dónde | `registro/uso.sqlite`, montado como carpeta en Docker: sobrevive a `docker compose down` y a reconstruir la imagen. Está en `.gitignore` |
| Cuándo se mira el tope | Antes de consultar a la IA, y en los audios **antes de descargarlos** (es lo más caro) |
| Si la base falla | Se avisa en el log y el bot responde igual. Si no se puede leer, no se bloquea a nadie: es mejor una consulta de más que un bot mudo |

**Un detalle que importa para que el número sea real:** por cada mensaje puede haber varias consultas
a la IA (elegir la skill, identificar hablantes, resumir, sacar las tareas). Si se contara solo la
principal, el costo quedaría muy por debajo: en un audio, la consulta de las tareas es casi tan grande
como la del resumen. Por eso el proveedor va envuelto en `ProveedorContado` (`app/uso.py`), que suma
los tokens de **todas** las consultas del mensaje. Es un decorador: por fuera se usa igual que un
proveedor, así que no hubo que cambiar ninguna de las funciones que lo reciben.

---

## 7. Verificación de firma

Meta firma cada POST con el **App Secret** de la app, en la cabecera `X-Hub-Signature-256`:

    X-Hub-Signature-256: sha256=<HMAC-SHA256 del cuerpo, en hexadecimal>

El servidor calcula la misma firma con su App Secret y, si no coincide, responde **401** y no procesa
nada. Sin esto, cualquiera que conozca la URL del webhook puede mandarle un POST y hacer que el bot
responda (y gaste consultas de IA).

Dos detalles que importan (`app/seguridad.py`):

- La firma se calcula sobre el **cuerpo crudo**, los bytes tal como llegaron. Si se usara el JSON ya
  interpretado y vuelto a escribir, cualquier diferencia de espacios o de orden rompería la firma.
- La comparación va con `hmac.compare_digest`, que compara en **tiempo constante**: si se comparara con
  `==`, el tiempo de respuesta dejaría adivinar la firma carácter por carácter.

Para activarla:

```
VERIFICAR_FIRMA=true
META_APP_SECRET=<Meta for Developers → Configuración de la app → Básica → Clave secreta de la app>
```

Y después `docker compose up -d` (alcanza con recrear el contenedor: no cambió el código).

**Cómo saber que quedó bien:** en el arranque, el log dice `verificación de firma: ACTIVADA`. Para
probarla sin esperar un mensaje real:

```powershell
.venv\Scripts\python.exe scripts/probar_firma.py
```

Manda tres pedidos al webhook (bien firmado, con el cuerpo cambiado y sin firma) y comprueba que
den 200, 401 y 401. Usa un aviso de estado, de los que el bot ignora, así que no le manda ningún
mensaje de WhatsApp a nadie.

**Si el App Secret queda mal copiado**, el bot deja de procesar *todos* los mensajes. Por eso el log
distingue los dos casos: sin cabecera avisa que el pedido no vino de Meta, y con una firma que no
coincide dice directamente que hay que revisar `META_APP_SECRET`.

---

## 8. Números de Argentina (549 vs 54)

Los celulares argentinos en formato internacional llevan un 9: `+54 9 11 1234-5678` → `5491112345678`.

- En el webhook, Meta manda el remitente **con** 9.
- Para enviar, Meta compara contra cómo quedó registrado el número (por ejemplo en la lista de destinatarios
  del número de prueba), y puede estar en otro formato. Si no coincide, devuelve el error
  **131030** ("Recipient phone number not in allowed list").

Formatos que se prueban, en orden (ejemplo de Mendoza, 261):

| Formato | Ejemplo |
|---|---|
| Con 9 (como llega) | `5492613469521` |
| Sin 9 | `542613469521` |
| Sin 9 y con **15** después del código de área (formato local viejo) | `54261153469521` |

**Caso real (19/11/2026):** con el número cargado en Meta como `+54 9 261 ...`, Meta rechazó "con 9" y "sin 9".
Con el formato con 15 agregado, el envío funcionó (confirmado el mismo día).

Qué hace el código (`app/telefonos.py` y `app/whatsapp_client.py`):

1. **Para enviar:** prueba primero el número tal como vino; si Meta responde 131030, reintenta con las otras
   variantes. Como el código de área puede tener 2, 3 o 4 dígitos (11, 261, 2954), el 15 se prueba en las tres
   posiciones. El formato que funcionó **se recuerda**, así los próximos mensajes salen al primer intento.
2. **Para comparar** (lista de autorizados): convierte todo a una forma única **con 9 y sin 15**, así
   `5492613469521`, `542613469521` y `54261153469521` cuentan como el mismo número.
3. **Formato preferido:** si en `autorizados.txt` el número está escrito distinto de como llega
   (por ejemplo `+54 261 15 346-9521`), el bot envía **primero en ese formato**. Así no hay reintentos,
   ni siquiera después de reiniciar el servidor.

Si ninguna variante funciona, revisá cómo está cargado el número en la lista de destinatarios del panel de Meta.
Con un número propio en producción (no el de prueba) no hay lista de destinatarios, y normalmente el primer
intento funciona.

---

## 9. Límites a tener en cuenta

- **Número de prueba:** solo puede enviar a **5 destinatarios** registrados. Para 9 personas hace falta un número propio.
- **Duplicados:** los ids se recuerdan en memoria durante 1 hora. Si se reinicia el servidor, la lista empieza vacía.
- **Google Sheets (pendiente):** el filtro no depende de dónde sale la lista. Para usar una planilla hay que
  escribir una clase `FuenteGoogleSheets` con el método `obtener_numeros()` (con caché de unos minutos para no
  consultar la planilla en cada mensaje) y elegirla en `obtener_filtro()` de `app/procesador.py`.
- **Memoria solo en RAM:** si se reinicia el bot, se olvidan las conversaciones en curso.
- **Texto y audio:** imágenes, videos y documentos que no son audio se ignoran por ahora.
- **Segundo plano:** `BackgroundTasks` corre dentro del mismo proceso. Alcanza para este volumen; si el servidor
  se apaga a mitad de una tarea, ese mensaje no se responde.

---

## 10. Docker

Docker empaqueta el bot con su Python y sus librerías en una **imagen**. Esa imagen corre igual en esta PC,
en una PC de la oficina o en un VPS: no hace falta instalar Python ni crear el entorno virtual.

Requisito: Docker Desktop abierto (en Windows) o Docker instalado (en Linux).

### Qué lleva la imagen y qué no

| Dentro de la imagen | Fuera (se pasa al correrla) |
|---|---|
| Python 3.12, las librerías de `requirements.txt` | Las claves: se leen del `.env` |
| El código (`app/`) y la skill por defecto | La lista de autorizados: se monta la carpeta `data/` |
| | Las skills: se monta `skills/`, así se editan sin reconstruir |

La imagen corre con un usuario sin privilegios (`bot`), revisa sola cada 30 s que el servidor responda
(`/salud`) y muestra los logs con la hora de Argentina.

### Levantar solo el bot (puerto 8000)

```powershell
docker compose up -d --build
docker compose logs -f bot
```

El primer `--build` tarda un par de minutos; después es casi instantáneo. Con el bot en Docker, ngrok
se corre como siempre (`ngrok http --url=... 8000`) en otra terminal.

> No se puede tener a la vez el servidor local (`uvicorn ... --port 8000`) y el de Docker: los dos usan el puerto 8000.

### Levantar el bot + el túnel ngrok (todo en Docker)

Sirve para dejarlo corriendo en una PC de la oficina sin terminales abiertas. En el `.env`:

```
NGROK_AUTHTOKEN=<tu authtoken de https://dashboard.ngrok.com/get-started/your-authtoken>
NGROK_DOMINIO=grant-impending-proven.ngrok-free.dev
```

```powershell
docker compose --profile tunel up -d --build
```

Antes hay que cerrar cualquier otro ngrok que use el mismo dominio.

### Comandos útiles

| Para | Comando |
|---|---|
| Ver los logs en vivo | `docker compose logs -f bot` |
| Ver si está sano | `docker compose ps` (columna STATUS: `healthy`) |
| Aplicar cambios del código | `docker compose up -d --build` |
| Aplicar cambios del `.env` | `docker compose up -d` (recrea el contenedor) |
| Apagar | `docker compose down` (o `docker compose --profile tunel down`) |

Los cambios en `data/autorizados.txt` y en `skills/` se toman **sin reiniciar**.

`restart: unless-stopped`: si el bot se cae, o se reinicia la PC y Docker Desktop arranca solo,
el bot vuelve a levantarse. Para eso, en Docker Desktop activá *Settings → General → Start Docker Desktop when you sign in*.

### En un VPS (Linux)

1. Instalar Docker (`curl -fsSL https://get.docker.com | sh`).
2. Copiar el proyecto (por ejemplo con `git clone`), crear el `.env` y `data/autorizados.txt` en el servidor.
3. `docker compose up -d --build`.
4. Para HTTPS: un dominio propio con un proxy como Caddy delante del puerto 8000, o el perfil `tunel` con ngrok.
5. En Meta, cambiar la URL del webhook por la del servidor.
