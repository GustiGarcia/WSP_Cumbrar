# Bitácora del proyecto: Asistente de WhatsApp (código propio)

Registro de lo hecho, las decisiones tomadas y lo que queda por hacer **fuera del código y del `.env`**.
Sirve como apoyo para la defensa y para retomar el trabajo.

---

## 1. Resumen del proyecto

- **Qué es:** asistente de WhatsApp de uso interno para la consultora (unas 9 personas autorizadas).
- **Por qué con código:** comparar con el prototipo hecho en n8n y mostrar programación en la defensa.
- **Tecnología:** Python 3.10 + FastAPI, WhatsApp Cloud API (Meta), Gemini (Google AI Studio), pytest, git.
- **Carpeta:** `G:\whatsapp Cumbrar`
- **URL pública (ngrok):** `https://grant-impending-proven.ngrok-free.dev/webhook/whatsapp`

---

## 2. Registro de trabajo

### 18/11/2026: Etapas 1, 2 y 3

| Etapa | Qué se hizo | Rama / commit | Tests |
|---|---|---|---|
| 1 | Verificación del webhook (GET), recepción (POST), 200 inmediato + trabajo en segundo plano, descarte de duplicados, solo mensajes de texto, eco, firma `X-Hub-Signature-256` opcional, manejo de números 549/54 | `main` · `a0bf86d` | 32 |
| 2 | Filtro de números autorizados (archivo `data/autorizados.txt`, se relee solo, falla "cerrado"), diseño con fuente intercambiable para Google Sheets | `etapa-2-autorizados` · `fc98cad` | 43 |
| 3 | Respuestas con Gemini + skill `skills/perfil_empresa.md`, búsqueda en Google para fuentes reales, interfaz para sumar otros proveedores (GPT Luna), división de mensajes largos, log de tokens | `etapa-3-ia` · `08fd128` | 63 |

**Verificado:** tests automáticos y arranque del servidor (incluida la verificación GET con `curl`).
**No verificado todavía:** mensajes reales con Meta y consultas reales a Gemini (falta el `.env` con las claves).

### 19/11/2026: Primera prueba real con Meta

- Token del número de prueba cargado y validado contra la Graph API (número +1 555-167-9724, calidad GREEN).
- Servidor levantado con ngrok apuntando al puerto 8000: **el webhook recibió el mensaje y el filtro de
  autorizados funcionó**.
- **Problema:** Meta rechazó la respuesta con el error 131030 tanto "con 9" (`549 261...`) como "sin 9" (`54 261...`).
- **Causa probable:** para Argentina, la lista de destinatarios del número de prueba suele aceptar el formato
  local viejo `54 + código de área + 15 + número` (`54 261 15 ...`). **Confirmado: con las variantes con 15 el eco llegó bien.**
- **Cambio:** se agregó la variante con 15 (probando códigos de área de 2, 3 y 4 dígitos) y el bot recuerda
  qué formato funcionó para cada número. 68 tests.
- Además, los errores de configuración ya no muestran valores del `.env` (para no exponer el token en la consola).

### 19/11/2026: Unión de ramas y Etapa 4 (Docker)

- Con el eco funcionando en WhatsApp real, las etapas 1 a 3 se unieron a `main` (sin conflictos: cada
  rama estaba encima de la anterior).
- **Etapa 4** en la rama `etapa-4-docker`: `Dockerfile`, `.dockerignore` y `docker-compose.yml`, con un
  perfil opcional `tunel` que levanta ngrok también en Docker (para una PC de la oficina).
- Dependencias separadas: `requirements.txt` (para correr) y `requirements-dev.txt` (más pytest).
- **Verificado:** la imagen se construye, el contenedor arranca, responde `/salud` y la verificación del
  webhook, Docker lo marca `healthy` y corre con un usuario sin privilegios. Probado en el puerto 8010
  y después borrado.
- **No verificado:** el perfil `tunel` (necesita el authtoken de ngrok) ni un mensaje real pasando por Docker.
- **Pendiente de probar:** el filtro con WhatsApp real y las respuestas con Gemini.

### 19/11/2026: Gemini en Docker y cuota de búsqueda

- El bot en Docker respondió con Gemini (`gemini-3.5-flash-lite`). Se cambió el modelo por defecto a un
  nombre concreto y se fijó `google-genai<3`, porque los alias `...-latest` fallan con la API v1.
- **Problema:** con la búsqueda web desactivada, las respuestas salían sin fuentes reales (`fuentes=0`).
  Al activarla, Google devolvió **429 RESOURCE_EXHAUSTED**: la key no tiene cuota para la búsqueda.
- **Cambio:** si la búsqueda falla por cuota, el bot responde sin búsqueda, le pide al modelo que no
  invente fuentes y marca la respuesta como *sin verificar*. Si no hay cuota en absoluto, avisa con un
  mensaje claro. 74 tests.
- **Pendiente:** revisar la cuota en https://ai.dev/rate-limit y decidir si se activa la facturación
  para tener fuentes reales.

### 19/11/2026: Formato del número en la lista de autorizados

- Después de cada reinicio, el primer mensaje volvía a probar formatos (la memoria de "qué formato
  funcionó" se pierde).
- **Cambio:** la lista de autorizados acepta el formato que acepta Meta (`+54 261 15 346-9521`) y el bot
  envía primero en ese formato. Se cargó así el número de prueba. 82 tests.

### 19/11/2026: Cuotas de Gemini en el plan gratuito (causa del 429)

Revisado en https://ai.dev/rate-limit con la key de prueba:

| Modelo | Consultas por día (gratis) | Búsqueda en Google (gratis) |
|---|---|---|
| Gemini 3.x (3.1/3.5 Flash Lite) | 500 | **0**: "Gemini 3 and newer" tiene límite 0/0 |
| Gemini 3.6 / 3.8 Flash | 20 | **0** |
| Gemini 2.5 Flash / Flash Lite | 20 | 1.500, pero dan **404**: "no longer available to new users" |

**Conclusión:** con el plan gratuito y una cuenta nueva **no hay forma de tener búsqueda en Google**
(fuentes reales). Opciones:
1. **Activar la facturación** en Google AI Studio (decisión de la consultora): habilita la búsqueda en Gemini 3.
2. Seguir con `gemini-3.5-flash-lite` y `IA_BUSQUEDA_WEB=false`: responde, pero marcado como *sin verificar*.
3. Sumar una API de búsqueda aparte con plan gratis y pasarle los resultados a Gemini como contexto
   (fuentes reales sin pagar Gemini; requiere programarlo).

### 19/11/2026: Primer mensaje con el número real

- Se compró un chip y se registró en Meta: **+54 9 261 389-2309**, nombre visible **"DuE Consultora"**,
  estado CONNECTED en la Cloud API. Método de pago cargado (tarjeta prepaga).
- **La cuenta de WhatsApp no estaba suscripta a la app** (`subscribed_apps` vacío), por lo que no llegaban los
  mensajes entrantes. Se suscribió con `POST /{waba_id}/subscribed_apps`.
- Se cambió `WHATSAPP_PHONE_NUMBER_ID` y la lista de autorizados volvió al formato con 9
  (`+54 9 261 ...`): con un número real no hay lista de destinatarios y se envía al primer intento.
- **Verificado con WhatsApp real:** el mensaje llegó al bot, Gemini respondió y se envió a `5492613469521`
  **sin reintentos de formato**.
- **Problema abierto:** "Generar token" (permanente) exige verificar el correo del portfolio. Hasta
  resolverlo se usa el token temporal, que vence a las **21:00 del 19/11**.
- **Pendiente:** el número quedó dentro de una cuenta de WhatsApp de otro negocio (el local del
  desarrollador), con su tarjeta. Hay que migrarlo a una cuenta de la consultora antes de entregarlo.

### 20/11/2026: Token permanente

- La verificación por SMS de Meta no llegaba: la cuenta de Facebook tenía el celular guardado **sin el 9**
  (`+54 261 ...`) y Meta no permitía agregarlo de nuevo con el 9 ("ya figura en tu cuenta"). Se resolvió
  corrigiendo el teléfono de la cuenta.
- Se generó el token desde **Usuarios del sistema → "Employee"**: tipo `SYSTEM_USER`, **no vence**, con permisos
  `whatsapp_business_messaging` y `whatsapp_business_management`.
- Verificado: el token ve el número (+54 9 261 389-2309, DuE Consultora, CONNECTED), la cuenta sigue suscripta a
  la app "Asistente DuE", el bot quedó `healthy` y la URL pública de ngrok responde.
- **Pendiente:** reactivar la autenticación en dos pasos de la cuenta de Facebook (mejor con app de autenticación).

### 20/11/2026: IA con OpenAI (GPT Luna) y fuentes reales

- **Decisión:** se cargó saldo en la API de OpenAI (platform.openai.com; no es lo mismo que una suscripción de
  ChatGPT) y se pasó el bot a `PROVEEDOR_IA=openai` con el modelo **`gpt-6-luna`**.
- Se programó `app/ia/openai_api.py` (Responses API + herramienta `web_search`). Las fuentes salen de las
  citas `url_citation`. Gemini sigue disponible cambiando `PROVEEDOR_IA=gemini`.
- **Prueba real** ("perfil de Acomat hormigón Mendoza"): buscó en la web, **6 fuentes** (INPI, sitio oficial,
  CUIT…), 24 s, ~28.000 tokens de entrada y ~1.600 de salida (la búsqueda agrega contexto). En tokens es menos
  de 1 centavo de dólar por perfil, más el costo de la búsqueda web de OpenAI (ver su tabla de precios).
- Ajustes de formato: se borran las citas repetidas "([sitio](url))" que el modelo pone en el texto, y los
  títulos de las fuentes quedan en una sola línea. 95 tests.
- Ojo: la clave se crea en API keys y **el secreto `sk-...` se muestra una sola vez**; el `key_...` de la lista
  es solo el identificador.

### 20/11/2026: Varias skills con enrutador

- Las skills pasan a ser **varios `.md` en `skills/`**, con un encabezado (nombre, descripción, comando y si buscan
  en la web), en el mismo formato que las skills de Claude. No se descargan de Claude: son nuestras.
- **Enrutador** (`app/enrutador.py`): `/ayuda`, comandos (`/perfil`, `/reunion`, `/general`) y, sin comando, la IA
  elige la skill con una consulta corta sin búsqueda web; si no puede, usa la skill por defecto (`general`).
- Skills nuevas: **resumen de reunión** (sin búsqueda web, sin aviso de "sin verificar") y **general**.
- Prueba real con OpenAI: `/ayuda` respondió sin IA; un texto de reunión sin comando fue a `reunion` (elección
  automática) y se resumió en 2,7 s con ~300 tokens. 116 tests.

### 20/11/2026: Skills del catálogo de DuE

- Se revisó el catálogo de skills de DuE (49 skills): ~27 sirven en el bot (solo instrucciones o búsqueda web);
  las que ejecutan código o generan archivos (Word, PowerPoint, diseños) no sirven por WhatsApp.
- Se importaron 4, **adaptadas** al español y al formato de WhatsApp: `/competencia` (con búsqueda web),
  `/contenido`, `/plan` y `/copy`. Origen y licencia en el campo `origen:` de cada archivo
  (Apache-2.0 y MIT).
- **Prueba real de la elección automática:** 7 de 7 mensajes de ejemplo fueron a la skill correcta.
- Arreglo: una línea de hashtags (`#Marketing #DuE`) se tomaba como título de Markdown. 118 tests.
- **Pendiente:** las 6 skills propias de DuE (auditorías, inteligencia competitiva) no son públicas; para
  sumarlas hacen falta sus archivos.

### 20/11/2026: Etapa 6 — Resumen de audios de reuniones

- El bot ahora acepta **notas de voz y archivos de audio**: avisa que lo recibió, lo descarga de Meta, lo
  transcribe con OpenAI separando hablantes y lo resume con la skill `reunion`.
- Prueba de modelos con un audio de dos voces generado para la prueba:
  `gpt-transcribe` transcribe bien pero **no separa hablantes**; `gpt-4o-transcribe-diarize` sí (Hablante A/B),
  pero tiene **baja anunciada el 26/02/2027**. Se usa el segundo con el primero como respaldo automático.
- **Prueba real de punta a punta** (solo la descarga de Meta simulada): audio de 15 s → resumen en 14,6 s, con
  los participantes por nombre ("soy Laura", "perfecto, Martín") y "a Comat" corregido a "Acomat".
- El audio no se guarda. 135 tests.
- **Pendiente:** probar con una nota de voz real por WhatsApp; para reuniones de más de 25 MB habría que cortar
  el audio en partes (ffmpeg).

### 20/11/2026: Memoria de conversación

- **Problema visto en una prueba real:** `/copy` preguntó "¿a qué tipo de cliente ayudan?", la respuesta
  ("marketing digital") llegó suelta, fue a la skill `general` y la respuesta no tuvo sentido; un "Jajaja"
  posterior fue respondido sin contexto.
- **Solución:** memoria por número (`app/memoria.py`, en RAM, 30 min, últimos 10 mensajes). Sin comando y con una
  conversación en curso, se sigue con la misma skill y se le pasa el historial a la IA (OpenAI y Gemini).
  Un comando empieza un tema nuevo; `/nuevo` borra la memoria. El resumen de un audio queda en la memoria.
- **Prueba real con OpenAI** de la misma charla: "marketing digital" siguió en `copy` y dio 3 títulos; el "Jajaja"
  se respondió en contexto ("quedaron bastante de plantilla 😅"). 150 tests.

### 20/11/2026: Transcripción en archivo .txt

- Después del resumen de un audio, el bot manda la **transcripción completa en un `.txt`**: fecha, duración y
  cada intervención con su minuto y hablante (`[00:08] Hablante B: ...`).
- Nuevo en `app/whatsapp_client.py`: `subir_media` (sube el archivo a Meta) y `enviar_documento` (lo manda como
  documento, con los mismos reintentos de formato del número que los textos).
- `AUDIO_TRANSCRIPCION=archivo|mensaje|no` reemplaza a `AUDIO_ENVIAR_TRANSCRIPCION`.
- Si el archivo no se puede mandar, el bot avisa ("el resumen de arriba está completo").
- **Prueba real:** transcripción del audio de prueba → `.txt` con tiempos → subida a Meta aceptada (no se envió a
  nadie). 156 tests.

### 20/11/2026: Acta de reunión en Word

- Por pedido, la transcripción pasa a ir en un **acta de reunión en Word (`.docx`), editable**: título, fecha,
  duración, aviso de "revisar antes de compartir", el resumen (formato de WhatsApp convertido a negritas,
  subtítulos y viñetas) y la transcripción completa (minuto en gris, hablante en negrita).
- `app/documentos.py` con `python-docx`; admite una plantilla `plantillas/acta.docx` (logo, colores).
- `AUDIO_TRANSCRIPCION=docx|txt|mensaje|no` (por defecto `docx`).
- **Prueba real:** audio de prueba → resumen con OpenAI → acta de 37 KB → subida a Meta aceptada. Ejemplo en
  `docs/ejemplos/acta_reunion_ejemplo.docx`. 161 tests.
- Observado: la transcripción puede variar en nombres propios ("Acomat" salió como "Akomat" en esta prueba).

### 20/11/2026: Nombres reales en lugar de "Hablante A"

- `app/hablantes.py`: después de transcribir, una consulta corta (sin búsqueda web, solo los primeros 6000
  caracteres) le pide a la IA que deduzca el nombre de cada hablante de lo que se dice, y se reemplazan las
  etiquetas en la transcripción y en el acta. Quien no se identifica queda como "Hablante A".
- Si la consulta falla o no reconoce a nadie, se sigue con las etiquetas (no se rompe nada).
- Se activa o desactiva con `IDENTIFICAR_HABLANTES` (por defecto activado).
- **Prueba real:** "A=Laura, B=Martín" en 2,6 s; el acta quedó con los nombres en negrita y los minutos.
  174 tests.

### 20/11/2026: Tareas de la reunión al calendario (.ics)

- Pedido: que las tareas de la reunión se puedan agendar. De las cuatro opciones (archivo `.ics`,
  Google Calendar con cuenta de servicio, el calendario personal de cada uno con OAuth, u Outlook),
  se eligió el **`.ics`**: no necesita credenciales ni decidir de quién es el calendario, y funciona
  igual con Google, Outlook y el calendario del teléfono.
- `app/tareas.py`: después del resumen, una segunda consulta corta devuelve las tareas en JSON
  (`titulo`, `responsable`, `fecha`, `hora`). A la IA se le dice qué día es hoy, así resuelve
  "el viernes" o "la semana que viene". Las fechas fuera de la ventana de ayer a un año se descartan.
- Con las tareas se arma: la lista en el mensaje de WhatsApp, la tabla de tareas en el acta de Word
  y el archivo `.ics`. El archivo se escribe a mano (RFC 5545) para no agregar dependencias.
- **El bot no agenda nada solo:** manda el archivo y la persona decide. A propósito, porque la IA se
  puede equivocar con una fecha hablada.
- `RespuestaAudio` ahora lleva una **lista** de adjuntos (acta + calendario) en vez de uno solo.
- **Problema y solución:** Meta **rechaza** `text/calendar` al subir documentos (error 100, con la lista
  de tipos aceptados). El mismo archivo declarado como `text/plain` lo acepta, y el teléfono elige la app
  por la extensión `.ics`. Comprobado contra la Graph API.
- **Prueba real:** con la transcripción del acta de ejemplo, OpenAI detectó "Mandar la propuesta económica
  — Martín — el viernes" y lo resolvió como **27/11/2026** (correcto). Ejemplos en
  `docs/ejemplos/tareas_ejemplo.ics` y `docs/ejemplos/acta_reunion_ejemplo.docx`. 198 tests.
- **Falta probarlo en el teléfono:** que WhatsApp ofrezca abrir el `.ics` con el calendario (no está
  garantizado: depende del teléfono).
- Observado: la IA no tomó como tarea "propongo empezar la auditoría el primero de diciembre", porque es
  una propuesta y no un compromiso. Es lo que pide el prompt, pero conviene mirarlo en reuniones reales.

### 20/11/2026: Prueba real de las tareas: dos cosas que no funcionaban

La prueba con WhatsApp mostró dos problemas, los dos arreglados:

1. **Las tareas no salían.** Se probó mandando las notas **escritas**, y las tareas y el calendario
   solo se armaban en el camino del audio. Ahora una skill declara `tareas: si` en su encabezado
   (`skills/resumen_reunion.md`) y las notas escritas reciben lo mismo que un audio.
2. **La IA no sabía qué día era hoy.** Ante "Martín manda la propuesta el viernes", el resumen
   contestaba "fecha exacta: No mencionado". Los modelos se entrenaron hace meses y no tienen la fecha.
   Ahora se les agrega a las instrucciones de cada skill (`con_fecha_de_hoy` en `app/ia/base.py`).
   Esto mejora todas las skills, no solo las reuniones.

Y un tercero, que cambió la decisión de fondo:

3. **WhatsApp abre el `.ics` como si fuera un texto**, en vez de ofrecer el calendario. O sea que la
   opción elegida (mandar el archivo) no servía en el teléfono. Se reemplazó por **un link de Google
   Calendar por tarea**: abre el calendario con el evento ya cargado y la persona toca "Guardar".
   Funciona en cualquier teléfono, sigue sin necesitar credenciales, y la zona horaria va en el link
   para que un evento con hora no se corra. El `.ics` quedó opcional (`TAREAS_ARCHIVO_ICS=false`),
   porque para importar en la computadora sigue sirviendo.

- `Adjunto` y `Respuesta` se mudaron a `app/respuestas.py`: ahora los usan los dos caminos (audio y
  texto) y así ninguno importa al otro.
- 208 tests.
- **Falta probar** el link desde el teléfono (el navegador de acá no está con sesión de Google: la URL
  redirige a la página de producto en vez de abrir el formulario del evento).

### 02/12/2026: Audios largos en bloques paralelos

- **Problema medido:** un audio real de 11 min tardó 5,2 min en transcribirse (el bot avisaba solo
  "puede tardar unos minutos" y después no daba señales).
- **Cambio:** desde `AUDIO_PARTIR_DESDE_SEGUNDOS` (6 min) el audio se parte con **ffmpeg** en bloques de 4 min
  y se transcriben de a 4 en paralelo (`app/partir_audio.py`). ffmpeg se agregó a la imagen de Docker; sin
  ffmpeg, o si falla, el audio se manda entero como antes.
- El primer mensaje ahora dice **cuánto dura el audio y cuánto va a tardar**.
- Cada bloque numera sus hablantes por su cuenta: los del bloque 2 pasan a ser `A2`, `B2`… para no dar por
  hecho que son la misma persona. La identificación por IA puede unificarlos por nombre, y para eso ahora se le
  muestran trozos de toda la reunión y no solo el principio. Si no se los identifica, el acta lo aclara.
- **Prueba real de punta a punta** (audio de 6,6 min con tres voces, 2 bloques):
  - Transcripción: 136 s en una corrida y 195 s en otra con el mismo audio. La API varía bastante, y el piso lo
    marca el bloque más largo (4 min), así que la ganancia se nota más cuanto más largo es el audio.
  - **Los hablantes se unificaron entre bloques:** `A=Laura, B=Martín, C=Sofía, A2=Sofía, B2=Laura, C2=Martín`.
    En el acta no quedó ninguna etiqueta con número.
  - Resumen, tareas (con link al calendario) y acta en Word: 206 s en total.
- Ajuste a partir de la prueba: en los cortes el modelo devolvió una etiqueta rara (`Hablante @`) para un pedazo
  de frase suelto; ahora esas etiquetas se descartan y la frase va sin hablante.

### 03/12/2026: Transcripción más legible y glosario de términos

A partir del acta de una reunión real de 11 min: el texto quedaba picado y los nombres propios mal escritos.

- **Interrupciones:** 48 de 90 intervenciones tenían menos de 45 caracteres, porque las muletillas de los demás
  cortaban al que hablaba. Ahora esas intervenciones cortas se meten entre corchetes dentro del párrafo.
  Aplicado sobre esa misma transcripción: **de 90 intervenciones a 20**, y de 52 líneas muy cortas a 3.
- **Glosario** (`app/glosario.py`, `data/glosario.txt`): lista de clientes, herramientas y jerga.
  - Se manda como `keywords` en la transcripción, pero **el modelo con hablantes no lo acepta**
    (probado: responde 400). El código lo detecta, transcribe sin glosario y lo avisa en el log.
  - Por eso la corrección real se hace después: la IA devuelve el mapa `{"a Comat": "Acomat"}` y el reemplazo
    se hace en Python (más barato que pedir el texto corregido, y no puede reescribir la reunión).
  - **Prueba real:** "a Comat" → "Acomat" en 1,8 s. También corrige diferencias de mayúsculas.
- 364 tests.

### 03/12/2026: El bot se presenta como el asistente de DuE

- **Problema visto en los logs:** a "¿qué sabés hacer?" la skill general respondía como una IA genérica
  ("traducir, hacer cálculos...") en vez de contar lo que hace este bot.
- **Skill general:** se presenta como el asistente de DuE, cuenta 4 o 5 funciones con su comando, sugiere
  `/ayuda`, y ante un saludo suelto responde corto. La lista de comandos se completa sola
  (`{{SKILLS_DISPONIBLES}}`).
- **Ficha de la consultora** (`data/ficha_consultora.md`): contexto de DuE que se suma a todas las skills.
- **Prueba real:** "Hola, qie sabes hacer?" → "Soy el asistente de DuE Consultora. Puedo investigar competidores
  (/competencia), armar perfiles de empresas (/perfil)... Escribí /ayuda para ver todos los comandos." 370 tests.
- **Pendiente:** completar la ficha con los datos reales de la consultora.

### 03/12/2026: /nombres para el acta

- En la reunión real de 11 min nadie se presentó y el acta quedó con "Hablante A" a "Hablante E".
- **`/nombres A=Laura, B=Martín`** rehace el acta del último audio con esos nombres (transcripción, resumen y
  responsables de las tareas), sin consultar a la IA. Corrige también nombres que la IA dedujo mal y se puede
  hacer de a partes. Cuando la IA no identifica a nadie, el mensaje del audio ya sugiere el comando.
- El último audio de cada persona se guarda 6 h en memoria (solo el texto, nunca el audio): `app/ultimo_audio.py`.
- **Prueba real:** audio de dos voces sin presentaciones → acta con "Hablante A/B" y la sugerencia →
  `/nombres A=Laura, B=Martín` → acta nueva con "Laura:", "Martín:" y la tarea a nombre de Martín.
- De paso: el modelo que separa voces rechaza el glosario en cada pedido; ahora se recuerda y no se gasta un
  pedido fallido por transcripción (ni uno por bloque en los audios largos). 384 tests.

### 03/12/2026: /planilla (Excel)

- Pedido: que objetivos o reuniones salgan en Excel o Sheets. Se empezó por Excel (un archivo por WhatsApp, sin
  cuentas de Google); Sheets queda para después si hace falta editar entre varios.
- **`/planilla <qué>`** (también `/excel`, `/tabla`): la IA devuelve los datos en JSON y el bot arma el `.xlsx`
  con openpyxl (`app/planillas.py`). Solo, pasa a Excel la última respuesta. Con un segundo pedido corrige la
  planilla anterior ("agregale una columna...").
- Decisión: la IA no genera el archivo ni fórmulas. Se validan límites (5 hojas, 500 filas, 20 columnas) y las
  celdas que empiezan con `=` quedan como texto.
- **Prueba real:** "objetivos del trimestre para Acomat, con indicador y meta" → 4 objetivos con trimestre,
  indicador, meta, responsable y fecha, en 6,5 s. "agregale una columna de presupuesto estimado" → la misma
  planilla con la columna nueva, en 3,5 s. Ejemplo en `docs/ejemplos/planilla_objetivos_ejemplo.xlsx`. 399 tests.

### 04/12/2026: guía completa en PDF

- `docs/Guia-completa-desde-cero.pdf` (sale de `scripts/armar_guia_desde_cero.py`): para gente que no programa.
  Requisitos, paso a paso de Meta y OpenAI, dónde hacerlo correr (PC de la oficina, VPS y otras), instalación,
  costos, seguridad, mantenimiento, lista de control y mejoras posibles.
- Costos recalculados con precios del 04/12/2026: uso medio ~56 a 72 USD por mes. Es más que la estimación
  anterior porque ahora suma las búsquedas web (10 USD cada 1.000) y el cobro de WhatsApp por respuesta pasadas
  las 1.000 gratis. **Lo que más pesa es WhatsApp, no la IA.**
- Anotado: el modelo de transcripción con hablantes se apaga el 26/02/2027; y desde enero de 2026 Meta prohíbe
  los chatbots de IA de uso general en la API (este bot es una herramienta interna, pero hay que tenerlo en cuenta).

**Estado de las ramas:** queda solo `main`, con todo unido (etapas 1 a 6, audios, memoria, acta en Word, nombres de hablantes y tareas al calendario). Cada etapa se trabajó en su rama y se unió con `git merge --ff-only`, así el historial queda derecho.

---

### 25/11/2026: Firma del webhook lista para activar

- Antes de activarla, se revisó el código (`app/seguridad.py`): estaba bien, calcula el HMAC sobre el
  **cuerpo crudo** y compara con `compare_digest` (tiempo constante). Se le hicieron dos arreglos:
  acepta el hexadecimal en mayúsculas, y compara como bytes (con texto, una cabecera con un carácter
  no ASCII hacía fallar `compare_digest`, y eso habría sido un error 500 en vez de un rechazo limpio).
- El log ahora distingue los dos motivos de rechazo, porque la causa es muy distinta: **sin cabecera**
  el pedido no vino de Meta; **con una firma que no coincide** lo más probable es que `META_APP_SECRET`
  esté mal copiado, y en ese caso NINGÚN mensaje se procesa. El log lo dice con esas palabras.
- `scripts/probar_firma.py`: manda tres pedidos al webhook (bien firmado, cuerpo cambiado, sin firma) y
  comprueba 200 / 401 / 401, sin esperar un mensaje real. Usa un aviso de estado, de los que el bot
  ignora, así que no le manda nada a nadie por WhatsApp.
- **Prueba real:** con un servidor aparte en el puerto 8001 y `VERIFICAR_FIRMA=true`, los cinco casos
  dieron lo esperado (bien firmado 200, cuerpo cambiado 401, secreto equivocado 401, sin cabecera 401,
  firma en mayúsculas 200). 210 tests.
- **Falta que yo haga:** copiar el App Secret de Meta al `.env` y activar `VERIFICAR_FIRMA=true`.
- Se actualizó el bloque de estructura del README, que no tenía los módulos nuevos.

---

### 25/11/2026: Registro de uso y tope diario

- `app/uso.py`: base SQLite (`registro/uso.sqlite`) con una fila por consulta: fecha, número, skill,
  tipo (texto o audio), tokens y segundos de audio. **No** se guarda el texto de los mensajes.
- `LIMITE_CONSULTAS_DIA` (0 = sin tope) corta las consultas de una persona cuando llega al límite.
  En los audios se mira **antes de descargar el archivo**, que es lo más caro. `/ayuda`, `/nuevo` y
  `/uso` siguen funcionando con el tope alcanzado.
- Comando `/uso`: consultas y tokens del día, propios y de todo el bot, y el costo aproximado si se
  cargan los precios en el `.env` (quedan en 0 por defecto: cambian seguido y dependen del modelo).
- **Un problema que había que resolver para que el número sirva:** por mensaje hay varias consultas a
  la IA (elegir skill, hablantes, resumen, tareas). Contando solo la principal, el costo quedaba muy
  por debajo del real. Se resolvió con `ProveedorContado`, un decorador que envuelve al proveedor y
  suma los tokens de todas las consultas; no hubo que cambiar ninguna función que recibe un proveedor.
- La base va en una carpeta montada aparte (`./registro`), porque `./data` está montada como solo
  lectura. Así los datos sobreviven a `docker compose down` y a reconstruir la imagen.
- Si la base falla, se avisa en el log y el bot responde igual; si no se puede **leer**, no se bloquea
  a nadie (es mejor una consulta de más que un bot mudo).
- Los tests usan una base en carpeta temporal, para no dejar datos en el proyecto. 229 tests.

**Pendiente de la firma:** no se pudo activar. Meta pide la contraseña de Facebook para mostrar el App
Secret y la está rechazando. Hay que recuperar el acceso a la cuenta (y volver a activar la
autenticación en dos pasos, que se desactivó el 20/11 para resolver el problema del teléfono).

---

### 25/11/2026: Lectura de documentos PDF

- Se le puede mandar un PDF al bot y, en la leyenda del archivo, el pedido ("cuánto hay que pagar").
  Sin leyenda, resume. `app/pdf.py` + skill `documento`.
- El texto lo saca **pypdf**, sin IA: se numeran las páginas en el texto que recibe el modelo, así
  puede citar "(pág. 3)". Eso es lo que hace verificable la respuesta.
- **Un PDF escaneado no tiene texto** (es imágenes): el bot lo dice con claridad y **no consulta a la
  IA**, en vez de responder cualquier cosa. Leerlo necesitaría OCR o un modelo con visión.
- Topes: 20 MB de archivo y 60.000 caracteres de texto (unos 15.000 tokens). Si se pasa, se lee el
  principio, se le avisa al modelo y el mensaje lo aclara.
- El PDF no se guarda: se procesa en memoria. Igual pasa por la IA, así que conviene acordarlo con la
  consultora antes de mandar documentos de clientes.
- **Prueba real:** un contrato de 5 páginas. Sin leyenda devolvió el resumen con montos y plazos,
  cada dato con su página; con la leyenda "cuánto hay que pagar y cuándo?" contestó
  "USD 2.500 por mes, del 1 al 10 (pág. 3)". Ejemplo en `docs/ejemplos/contrato_ejemplo.pdf`.
  251 tests.
- Los PDF de los tests se arman a mano (`pdf_minimo` en `tests/test_pdf.py`), así no hacen falta
  archivos de ejemplo ni una dependencia para crearlos.
- **Falta:** las imágenes. Necesitan un modelo con visión y cambiar la interfaz de los proveedores
  (`responder` hoy solo recibe texto). Es el paso siguiente.

---

### 25/11/2026: Imágenes (modelo con visión)

- Se le puede mandar una foto con el pedido en la leyenda: pizarrón de una reunión, factura, captura
  de un error. `app/imagenes.py` + skill `imagen`.
- Para esto hubo que **cambiar la interfaz de los proveedores**: `responder()` ahora recibe
  `imagenes`. La foto no se sube a ningún lado: va dentro de la consulta, en base64 ("data URL" en
  OpenAI, bytes directos en Gemini). Los dos proveedores lo implementan.
- **Dos errores en la primera prueba real**, los dos arreglados:
  1. Mandé las partes (texto + foto) como entrada suelta y la API las tomó por una lista de
     mensajes: *"Invalid value: 'input_text'"*. Las partes van siempre dentro de un mensaje.
  2. Peor: ese error se reportó como "el modelo no puede mirar imágenes", porque yo buscaba la
     palabra "image" en el texto del error y la respuesta de la API listaba "image_generation_call"
     entre los valores válidos. **Un error de formato quedó disfrazado de otra cosa.** Ahora se
     buscan frases ("does not support image input"), no palabras sueltas, y hay un test con ese
     error exacto.
- **Prueba real:** foto de un pizarrón con temas y tareas. Sin leyenda, lo transcribió completo;
  con la leyenda "pasame las tareas con el responsable", devolvió las tres tareas y resolvió
  "viernes" y "lunes" en fechas (vie 27/11, lun 30/11). Ejemplo en `docs/ejemplos/pizarron.jpg`.
  269 tests.
- La skill pide transcribir **tal cual** y avisar cuando un número no está nítido: un monto o un CUIT
  mal leído causa un problema de verdad, y es el riesgo principal de esta función.
- **Tercer error, este en la prueba por WhatsApp:** `ProveedorContado` (el decorador que cuenta los
  tokens) no aceptaba el parámetro `imagenes`, así que toda foto fallaba con "No pude procesar tu
  consulta". Los 269 tests pasaban porque los de imágenes usan un proveedor falso **directo**, sin
  pasar por el contador. Es el costo de un decorador: hay que mantener su firma igual a la de la
  interfaz. Se agregaron dos tests que lo cubren: uno compara las firmas de `ProveedorContado.responder`
  y `ProveedorIA.responder`, y otro manda una foto por el camino completo (procesador → contador →
  proveedor). 271 tests.
- **Confirmado por WhatsApp real (25/11):** andan los PDF, las imágenes, `/uso` con el costo y los
  links al calendario. Lo único de estas etapas que quedó sin probar en el teléfono es el `.ics`
  (está apagado por defecto).

### 26/11/2026: La memoria de conversación aguanta el reinicio

- `MemoriaEnDisco` en `app/memoria.py`: la conversación se guarda en SQLite
  (`registro/memoria.sqlite`) en vez de en RAM, así reconstruir el contenedor no corta el hilo de
  las 9 personas. También hace falta si algún día el bot corre con varios procesos: con la memoria
  en RAM, cada uno tendría la suya y las respuestas saldrían inconsistentes.
- Son **dos clases con la misma interfaz** (RAM y disco) y el procesador usa la que diga
  `MEMORIA_EN_DISCO`, sin saber cuál es. Hay un test que compara las dos interfaces para que no se
  desfasen, igual que el del contador de tokens.
- **La contra, que se habló antes de hacerlo:** es el único lugar donde se persiste el **texto** de
  las conversaciones, que puede tener datos de clientes. El registro de uso, a propósito, no guarda
  texto. Por eso la memoria en disco **borra sola lo vencido en cada consulta**: el archivo tiene lo
  de los últimos 30 minutos, no un historial. Si la consultora prefiere que nada se escriba,
  `MEMORIA_EN_DISCO=false` y vuelve a ser como antes.
- Se usa la hora del reloj y no un contador interno, porque el vencimiento tiene que seguir valiendo
  después de un reinicio.
- Si la base falla, el bot responde igual y se sigue sin conversación anterior: perder el contexto
  molesta, quedarse sin respuesta es peor.
- 284 tests. **Falta probarlo por WhatsApp:** empezar una conversación, reiniciar el contenedor y
  seguir el hilo (pruebas 2.4 y 2.5 de COMANDOS.md).

### 26/11/2026: Repaso de todo el código

Lectura crítica de los 20 módulos (unas 3.700 líneas) antes de que lo vea un profesor.
**Dos cosas con efecto real:**

1. **El tope diario se miraba tarde.** Elegir la skill automáticamente ya es una consulta a la IA, y
   el tope se revisaba *después*: quien había llegado al límite seguía gastando una consulta por
   cada mensaje. Ahora se mira antes, y `/ayuda`, `/nuevo` y `/uso` quedan exentos
   (`es_comando_libre` en `app/enrutador.py`).
2. **`subir_media` podía romper feo.** Si Meta contestaba algo que no es JSON (un proxy, un 502),
   `respuesta.json()` largaba un `ValueError` suelto y el usuario veía "error inesperado" en vez del
   aviso de siempre. Ahora se lee el JSON una sola vez y con cuidado.

**Arreglos menores:**

- La transcripción simple (el respaldo, cuando falla el modelo con hablantes) no trae la duración
  del audio, así que esos minutos **no se suman al costo** del día. No se puede sacar de otro lado
  sin agregar una librería, así que ahora al menos queda un aviso en el log y escrito en el código.
- El arranque validaba solo `SKILL_POR_DEFECTO`. Ahora valida también `SKILL_AUDIO`,
  `SKILL_DOCUMENTO` y `SKILL_IMAGEN`: mejor fallar al arrancar que al mandar el primer audio.
- El log de los mensajes entrantes no distinguía las imágenes (salía solo la leyenda, sin decir que
  venía una foto).
- `descargar_media` decía "Audio descargado" para cualquier archivo, también para PDF y fotos.
- `logs.py` silenciaba un logger llamado "httpx2", que no existe. Van `httpcore` y `openai`.
- `TIMEOUT_DESCARGA` se usaba 70 líneas antes de definirse; subido con las demás constantes.
- El docstring de `fabrica.py` describía la firma vieja de `responder`.

**Mirado y dejado como está, a propósito:**

- `formatos_que_funcionaron` (el formato de número que aceptó Meta) es un diccionario global que
  nunca se limpia. Con 9 personas no crece; ponerle un tope sería complejidad sin motivo.
- `obtener_proveedor` guarda un solo proveedor global y no se entera si cambia la configuración.
  En producción la configuración no cambia sin reiniciar, y en los tests se reemplaza la función.
- Si alguien sigue una conversación de la skill de reuniones, las tareas se vuelven a sacar del
  último mensaje suelto. Es raro que pase y el costo es una consulta corta.

288 tests.

### 30/11/2026: Confirmar antes de actuar, y el acta con el logo

**Plantilla con el logo.** `plantillas/acta.docx` se genera con `scripts/armar_plantilla_acta.py` a
partir del logo que pasó Gustavo. El script recorta el margen (el original era 779x499 y casi todo
fondo) y pasa el gris a blanco, para que en el encabezado no quede un recuadro gris. El cuerpo de la
plantilla va vacío a propósito: si tuviera texto, cada acta empezaría con ese texto. Hubo que montar
`./plantillas` en docker-compose: si no, dentro del contenedor la plantilla no existe y las actas
salen sin logo, sin que nada falle.

**Confirmar antes de actuar** (`app/confirmacion.py`). El bot prepara la acción, muestra qué va a
hacer y espera un "sí". Decisiones:

- **Ante la duda no se actúa:** cualquier respuesta que no sea claramente un sí o un no **cancela**
  lo pendiente. Y los mensajes de más de tres palabras no se leen como respuesta, porque
  "no sé si mandarlo" empieza con "no" y no es una negación.
- Las acciones pendientes viven **en RAM**, al revés que la memoria de conversación: si el bot se
  reinicia se pierden, y está bien que así sea. Ejecutar media hora después algo que la persona ya
  dio por cancelado es peor que pedírselo de nuevo.
- Se vencen solas a los 10 minutos (`MINUTOS_CONFIRMACION`).
- Una sola acción pendiente por persona.

**El primer uso real: `/mandar <nombre>`.** Un mecanismo de confirmación sin nada que confirmar no se
puede probar ni mostrar, así que se enganchó a una acción que hoy se puede hacer sin Google:
reenviarle a otra persona de la consultora la última respuesta del bot. Para eso, la lista de
autorizados ahora guarda también el **nombre** (lo que está después del `#`), y se puede buscar por
nombre sin acentos ni mayúsculas. Si hay dos "Laura", el bot pide que se aclare en vez de elegir.

Este mecanismo es la base de lo que viene: agendar en Calendar, registrar planillas en un Sheet o
mandar un mail son un tipo nuevo de `AccionPendiente` y su ejecución.

312 tests. **Falta probarlo por WhatsApp** (pruebas 2.6 a 2.12 de COMANDOS.md) y ver el acta con el
logo en el teléfono.

### 30/11/2026: PDF escaneados, leídos con visión

- Un PDF hecho de fotos de páginas no tiene texto adentro. Antes el bot avisaba y no hacía nada más;
  ahora convierte cada página en imagen (`pypdfium2`, que no necesita nada instalado en el sistema,
  a diferencia de `pdf2image`, que pide poppler) y usa el modelo de visión que ya teníamos.
- Topes: **5 páginas** y unos 144 puntos por pulgada en JPEG. Cada página cuesta como una foto, así
  que el tope es de costo, no técnico. Si el documento tiene más, se le avisa al modelo y la
  respuesta lo aclara.
- La respuesta **siempre** termina con el aviso de que se leyó mirando imágenes: es menos confiable
  que leer texto y quien recibe el dato tiene que saberlo.
- Si el modelo no acepta imágenes, se vuelve al mensaje de antes. No se inventa nada.
- **Prueba real:** un remito simulado de 1 página (texto dibujado como imagen, sin texto adentro).
  Sacó bien el número de remito, la fecha, las tres líneas con pedido/enviado/faltante, el reemplazo
  y los 22 bultos; además notó que el espacio de la firma estaba vacío. Ejemplo en
  `docs/ejemplos/remito_escaneado.pdf`. 315 tests.
- **De paso:** esto es media solución de la skill de planillas de Blow Max. Lo que falta ahí no es
  leer la imagen, es el contrato de datos, la confirmación (ya hecha hoy) y escribir en el Sheet.

---

## 3. Decisiones tomadas (y por qué)

| Decisión | Motivo |
|---|---|
| FastAPI + Python local (venv) para desarrollar; Docker al final | Más rápido para iterar y depurar; Docker queda para dejarlo instalado en un servidor |
| Responder 200 enseguida y procesar en segundo plano | Si Meta no recibe el 200 a tiempo, reintenta y se duplican mensajes |
| Además, descartar duplicados por id de mensaje | Meta igual puede reenviar un mensaje aunque haya recibido el 200 |
| Números argentinos: comparar siempre "con 9"; enviar probando 549, 54 y 54 + área + 15 ante el error 131030 | Meta manda 549 pero la lista de prueba puede tener otro formato (caso real: solo aceptó el de 15) |
| A los no autorizados no se les responde nada | No confirmar que el número es un bot y no gastar IA ni mensajes |
| Sin archivo de autorizados, nadie está autorizado | Ante un error, es más seguro bloquear que dejar pasar a todos |
| La lista de autorizados no se sube a git | Son datos personales |
| La skill en un Markdown aparte | Se ajusta sin programar y se puede explicar fácil |
| Gemini con búsqueda en Google (grounding) | Sin búsqueda, el modelo podría inventar las fuentes |
| Interfaz `ProveedorIA` + fábrica | Cambiar a GPT Luna u otro proveedor sin tocar el resto del bot |
| Solo Gemini por ahora | Elección del usuario; Luna queda documentado para sumar después |
| Claves solo en `.env` (en `.gitignore`) | Nunca dejar claves en el código ni en git |

---

## 4. Supuestos que se corrigieron

- **El número de prueba solo envía a 5 destinatarios.** Para las 9 personas hace falta un número propio.
- **El token del panel de Meta vence a las 24 h.** Para producción hace falta un token de System User.
- **Meta acepta una sola URL de webhook por app:** o recibe n8n o recibe este servidor.
- **Una IA sin búsqueda no garantiza fuentes reales.** Por eso se usa la búsqueda en Google.

---

## 5. Costos estimados (a confirmar)

Supuesto: 9 personas, unas 2.000 consultas por mes. Los precios son de fuentes secundarias de noviembre de 2026.

| Concepto | Costo mensual aproximado (USD) |
|---|---|
| WhatsApp: desde el 1/10/2026 se cobran las respuestas; 1.000 gratis por número y por mes, después ~0,03 c/u (AR) | 0 a 30 |
| IA: Gemini Flash (o GPT-6 Luna, más barato) | 1 a 15 |
| Búsqueda en Google (5.000 por mes gratis en Vertex) | 0 |
| Alojamiento: VPS (o PC de la oficina = 0) | 0 a 7 |
| Línea telefónica del bot | ~3 |
| **Total** | **~10 (uso bajo), ~40 a 50 (uso medio), ~110 (uso alto)** |

---

## 6. Qué tengo que hacer (fuera del código y del `.env`)

> Las opciones, beneficios y costos de cada decisión están en [DECISIONES.md](DECISIONES.md).
> Última revisión de esta lista: **26/11/2026**.

### Ya hecho (queda como registro)
- [x] `.env` y `data/autorizados.txt` creados y funcionando.
- [x] ngrok apuntando al puerto 8000, con dominio fijo; el webhook verificado en Meta.
- [x] Probado de punta a punta: eco, filtro de autorizados e IA.
- [x] API key de Gemini creada (hoy el bot usa OpenAI; Gemini quedó como alternativa).
- [x] API key de OpenAI con saldo, modelo `gpt-6-luna`.
- [x] Línea nueva conseguida y conectada: **+54 9 261 389-2309**, nombre visible "DuE Consultora".
- [x] **System User con token permanente** (no vence).
- [x] Probado por WhatsApp real: audios, acta en Word, tareas al calendario, PDF, imágenes y `/uso`.

### Trabado (necesita que recupere el acceso)
- [ ] **Entrar a la cuenta de Facebook**: Meta rechaza la contraseña, y la pide siempre para mostrar
      el App Secret. Sin eso no se puede activar la firma.
- [ ] Copiar el **App Secret** (Configuración de la app → Básica) y poner `VERIFICAR_FIRMA=true`.
      El código ya está listo y probado; se comprueba con `scripts/probar_firma.py`.
- [ ] **Volver a activar la autenticación en dos pasos** del Facebook, que se desactivó el 20/11 para
      resolver el problema del teléfono. Con app de autenticación, no por SMS.

### En Meta (para dejarlo funcionando de verdad)
- [ ] **Migrar el número a una cuenta de la consultora.** Hoy la cuenta de WhatsApp Business (WABA)
      es la del local ("Flusty Tienda de Mascotas") y el medio de pago es una tarjeta personal.
      Esto es lo más importante que queda: el bot de la consultora no puede depender de eso.
- [ ] Una vez migrado: cargar el **medio de pago de la empresa** en WhatsApp Manager.
- [ ] **Verificar la empresa** en el Centro de seguridad (CUIT, constancia, dominio). Gratis, puede
      tardar de días a semanas. **Ojo:** elegir la empresa que corresponde; declarar otra puede hacer
      que Meta restrinja la cuenta.
- [ ] Revisar la **tabla oficial de precios** de Meta para Argentina (mensajes de servicio desde el
      1/10/2026). Hasta ahora los mensajes salieron sin costo porque los inicia el usuario.

### Con la consultora (decisiones)
- [ ] Aprobar el presupuesto mensual (sección 5). Dato real: una reunión de 30 min sale unos
      USD 0,18, y de eso casi todo es la transcripción. `/uso` muestra el gasto del día.
- [ ] Elegir el alojamiento: **PC de la oficina** (gratis, pero se cae si se apaga) o **VPS**
      (~5 a 7 USD por mes, recomendado).
- [ ] Definir quién mantiene el bot (renovar claves, altas y bajas de usuarios): 1 o 2 horas por mes.
- [ ] Confirmar la lista de las 9 personas autorizadas (hoy está cargado solo mi número).
- [ ] Decidir el **tope diario** por persona (`LIMITE_CONSULTAS_DIA`, hoy sin tope).
- [ ] Acordar que los **documentos y fotos pasan por la IA**: hace falta saber si pueden mandar
      material de clientes.
- [ ] Pedir los archivos de las **6 skills propias de DuE** (auditorías, inteligencia competitiva).
- [ ] Revisar con ellos la skill de perfil de empresa: ¿faltan o sobran campos?

### Si en algún momento se vuelve a Gemini
- [ ] Decidir si activar la facturación: **el nivel gratuito puede usar los datos** para mejorar los
      productos de Google. Con datos de clientes conviene el nivel pago.
- [ ] Revisar las condiciones de "Grounding with Google Search" (piden mostrar las sugerencias de
      búsqueda donde la interfaz lo permita).

### Para la defensa

Todo escrito en **[DEFENSA.md](DEFENSA.md)**: guion de la demo minuto a minuto con plan B, los tres
lugares del código para mostrar, la comparación con n8n terminada, los errores que conviene contar y
las preguntas probables con su respuesta. Lo que queda es practicarlo.

- [ ] Practicar la demo completa, cronometrada, al menos una vez.
- [ ] Sacar las capturas de cada paso, por si se cae la conexión.
- [ ] Guardar la salida de `pytest -v` y tener un acta de ejemplo a mano.

| | n8n | Código propio |
|---|---|---|
| Cómo se arma | Nodos que se conectan arrastrando | Funciones en Python |
| Pruebas automáticas | Difícil | 272 tests con pytest |
| Control de versiones | Exportar un JSON | Git, con un commit por etapa |
| Casos especiales (549/54, duplicados, firma) | Nodos de código sueltos | Módulos propios, cada uno con sus tests |
| Cambiar de IA | Cambiar nodos | Cambiar `PROVEEDOR_IA` en el `.env` |
| Agregar una habilidad | Armar un flujo nuevo | Un archivo `.md` en `skills/`, sin tocar código |
| Control del costo | Lo que muestre la plataforma | Registro propio por persona y por día (`/uso`) |
| Velocidad para prototipar | Más rápido | Más lento al principio |
| Dependencias | n8n corriendo (o su plan pago) | Solo Python o Docker |

---

## 7. Próximas etapas técnicas

Lo hecho está en el registro de trabajo (sección 2). Lo que queda, revisado el 03/12/2026:

| Prioridad | Qué | Por qué |
|---|---|---|
| Alta | **Ver los fallos de entrega de Meta** | En la prueba de `/mandar` el log dijo `REENVIADO` y al compañero no le llegó nada. Meta acepta el pedido y el fallo llega después como aviso de estado (`failed`), que el bot hoy **descarta en silencio**. Afecta a cualquier mensaje, no solo al reenvío |
| Alta | **Subir el tope de 25 MB cuando hay ffmpeg** | El audio ya se parte en bloques (`app/partir_audio.py`), pero `descargar_media` sigue rechazando todo lo que pasa de 25 MB **antes** de partirlo. Con ffmpeg disponible, el tope podría ser el de WhatsApp para documentos (100 MB) |
| Media | **Plantilla de Meta para fuera de las 24 h** | WhatsApp solo deja mandar mensajes libres a quien te escribió en las últimas 24 horas. Para reenviarle algo a cualquiera hace falta una plantilla aprobada por Meta. Es un trámite, no código |
| Media | **Unificar hablantes entre bloques** | Al partir el audio, cada bloque etiqueta sus voces por separado (A, B / A2, B2): la misma persona puede quedar con dos etiquetas. Hoy el acta lo aclara |
| Media | **Nombres cuando nadie se presenta** | En una reunión de 11 min los 5 hablantes quedaron como A a E. Se podría aceptar los participantes en la leyenda del audio, o preguntarlos después de transcribir |
| Media | **Google Calendar con cuenta de servicio** | Que el evento se cree solo, sin tocar el link. Necesita decidir de quién es el calendario. Ya puede usar el mecanismo de confirmación |
| Media | **Lista de autorizados en Google Sheets** | Para que la consultora dé altas y bajas sin tocar un archivo |
| Baja | **Reintento de envío a Meta** | Si falla el envío de un mensaje, hoy se pierde |
| Baja | **Respaldo del registro de uso** | Es un archivo SQLite en la PC; si se pierde, se pierde el historial de consumo |

### Para probar por WhatsApp

- [ ] `/mandar` a alguien que **sí** le haya escrito al bot en las últimas 24 horas (pruebas 2.6 a 2.12 de
      [COMANDOS.md](COMANDOS.md)). Así se separa si el problema es la ventana de Meta o es el bot.
- [ ] Un PDF escaneado (`docs/ejemplos/remito_escaneado.pdf`).
- [ ] Un audio de más de 6 minutos, para ver el aviso de cuánto va a tardar y el tiempo real.

### Documentos que hay que regenerar cuando cambia algo

- `docs/Migracion-a-la-consultora.pdf` sale de `scripts/armar_pdf_migracion.py`: el texto está en el script.
- `plantillas/acta.docx` sale de `scripts/armar_plantilla_acta.py`.
