# Comandos y pruebas

Todo lo que hace falta para levantar el bot, reconstruirlo y probarlo.
Los comandos son de **PowerShell en Windows**, desde la carpeta del proyecto.

> Para armarlo **desde cero** en una máquina nueva: [LEVANTAR-DESDE-CERO.md](LEVANTAR-DESDE-CERO.md).
> Los comandos que se le mandan **al bot por WhatsApp** (`/ayuda`, `/perfil`, `/uso`…) están en
> [GUIA-DEL-BOT.md](GUIA-DEL-BOT.md), que es la guía para quien lo usa.

```powershell
cd "G:\whatsapp Cumbrar"
```

---

## 1. Levantar

| Qué | Comando |
|---|---|
| Solo el bot (ngrok aparte) | `docker compose up -d --build` |
| El bot **y** el túnel ngrok | `docker compose --profile tunel up -d --build` |
| ngrok a mano, en su terminal | `ngrok http --url=grant-impending-proven.ngrok-free.dev 8000` |

Para el perfil `tunel` hacen falta `NGROK_AUTHTOKEN` y `NGROK_DOMINIO` en el `.env`, y hay que cerrar
antes cualquier otro ngrok que use el mismo dominio.

## 2. Reconstruir y reiniciar

| Qué cambió | Comando | Por qué |
|---|---|---|
| El **código** | `docker compose up -d --build` | Hay que volver a armar la imagen |
| El **`.env`** | `docker compose up -d` | No se reconstruye, pero el contenedor se recrea con los valores nuevos |
| Las **skills** o los **autorizados** | *nada* | Esas carpetas están montadas y se leen en cada mensaje |
| Nada, solo reiniciar | `docker compose restart bot` | |
| Quedó algo raro | `docker compose build --no-cache` | Reconstruye ignorando la caché |

## 3. Ver qué está pasando

| Qué | Comando |
|---|---|
| Estado (la columna STATUS tiene que decir `healthy`) | `docker compose ps` |
| Logs en vivo | `docker compose logs -f bot` |
| Últimas 50 líneas y vuelve a la terminal | `docker compose logs --tail 50 bot` |
| Solo los errores | `docker compose logs bot \| Select-String -Pattern "ERROR\|Traceback"` |

## 4. Comprobar que responde

El bot en la máquina:

```powershell
Invoke-RestMethod http://localhost:8000/salud
```

La URL pública, que es la que ve Meta:

```powershell
Invoke-RestMethod https://grant-impending-proven.ngrok-free.dev/salud
```

La verificación del webhook, igual que la hace Meta (tiene que devolver el número de `hub.challenge`):

```powershell
Invoke-RestMethod "https://grant-impending-proven.ngrok-free.dev/webhook/whatsapp?hub.mode=subscribe&hub.verify_token=$((Get-Content .env | Select-String '^WHATSAPP_VERIFY_TOKEN=').ToString().Split('=',2)[1])&hub.challenge=12345"
```

## 5. Apagar

```powershell
docker compose down
```

Si se levantó con el túnel: `docker compose --profile tunel down`.

## 6. Sin Docker (Python local, más cómodo para debuggear)

```powershell
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

Antes hay que apagar el contenedor, o los dos pelean por el puerto 8000.

## 7. Tests automáticos

| Qué | Comando |
|---|---|
| Todos, cortito | `.venv\Scripts\python.exe -m pytest -q` |
| Con el detalle de cada uno (para mostrar en la defensa) | `.venv\Scripts\python.exe -m pytest -v` |
| Solo un archivo | `.venv\Scripts\python.exe -m pytest tests/test_tareas.py -v` |

---

## 7.1. Probar la firma del webhook

```powershell
.venv\Scripts\python.exe scripts/probar_firma.py
```

Manda tres pedidos al webhook (bien firmado, con el cuerpo cambiado y sin firma) y dice qué contestó
cada uno. No manda ningún mensaje de WhatsApp: usa un aviso de estado, de los que el bot ignora.

Para activar la verificación: poner en el `.env` `VERIFICAR_FIRMA=true` y `META_APP_SECRET=<la clave
secreta de la app de Meta>`, y después `docker compose up -d`. En el arranque, el log tiene que decir
`verificación de firma: ACTIVADA`.

## 7.2. Mirar el registro de uso

Lo más cómodo es desde WhatsApp: mandarle `/uso` al bot y muestra el resumen del día.

Para verlo desde la PC (la base es un archivo SQLite):

```powershell
.venv\Scripts\python.exe -c "import sqlite3; [print(f) for f in sqlite3.connect('registro/uso.sqlite').execute('SELECT fecha, numero, skill, tipo, tokens_entrada, tokens_salida FROM uso ORDER BY id DESC LIMIT 20')]"
```

El total por persona y por día:

```powershell
.venv\Scripts\python.exe -c "import sqlite3; [print(f) for f in sqlite3.connect('registro/uso.sqlite').execute('SELECT fecha, numero, COUNT(*), SUM(tokens_entrada+tokens_salida) FROM uso GROUP BY fecha, numero ORDER BY fecha DESC')]"
```

Para poner un tope: `LIMITE_CONSULTAS_DIA=30` en el `.env` y `docker compose up -d`.

## 8. Pruebas a mano, por WhatsApp

Los tests automáticos no llaman a Meta ni a la IA de verdad: estas pruebas son las que comprueban
que el circuito completo funciona. Hay que mandarle los mensajes al bot **desde un número que esté
en `data/autorizados.txt`**.

Conviene tener los logs a la vista mientras se prueba (`docker compose logs -f bot`).

### Antes de empezar

| # | Prueba | Tiene que pasar |
|---|---|---|
| 0.1 | `docker compose ps` | STATUS `healthy` |
| 0.2 | `Invoke-RestMethod http://localhost:8000/salud` | Responde sin error |
| 0.3 | `Invoke-RestMethod https://grant-impending-proven.ngrok-free.dev/salud` | Lo mismo, pero desde afuera: confirma que ngrok está apuntando al 8000 |

### Lo básico

| # | Mandar | Tiene que pasar |
|---|---|---|
| 1.1 | `/ayuda` | La lista de las skills con su comando |
| 1.2 | `hola` | Responde con la skill elegida automáticamente. En el log: `SKILL: ... (automático)` |
| 1.3 | Un mensaje desde un número **que no esté** en la lista | **No contesta nada.** En el log: `NO AUTORIZADO` |
| 1.4 | `/perfil YPF` | Un perfil con **fuentes reales** al final (links de verdad, no inventados) |

### Memoria de la conversación

| # | Mandar | Tiene que pasar |
|---|---|---|
| 2.1 | `/copy mejorame este título: Soluciones integrales` | Propuestas de título |
| 2.2 | Enseguida: `más corto` | Sigue trabajando sobre lo anterior, no arranca de cero. En el log: `memoria: N mensajes` |
| 2.3 | `/nuevo` | "empezamos de cero"; después de esto ya no se acuerda de lo anterior |
| 2.4 | Empezar algo con `/copy`, después `docker compose restart bot`, y seguir con `más corto` | **Sigue el hilo**: la memoria aguanta el reinicio (`MEMORIA_EN_DISCO=true`) |
| 2.5 | Con `MEMORIA_EN_DISCO=false` y `docker compose up -d`, repetir la 2.4 | Ahora **no** se acuerda: la memoria estaba solo en RAM |

### Confirmar antes de actuar

| # | Mandar | Tiene que pasar |
|---|---|---|
| 2.6 | Una consulta cualquiera y después `/mandar <nombre de otro autorizado>` | Muestra lo que le va a mandar y pregunta. **A esa persona no le llega nada todavía** |
| 2.7 | Contestar `dale` | Recién ahí le llega, con el encabezado "De parte de…". El bot confirma |
| 2.8 | Repetir y contestar `no` | No le llega nada: "Listo, no lo hice" |
| 2.9 | Repetir y contestar otra cosa (`mejor armame un resumen`) | Avisa que canceló lo pendiente y responde el mensaje nuevo. **No manda nada** |
| 2.10 | `/mandar Pedro` (alguien que no está en la lista) | "No encontré a «Pedro»" |
| 2.11 | `/mandar` sin nombre | Explica cómo se usa |
| 2.12 | Esperar 10 minutos sin contestar y después decir `dale` | Ya venció: no manda nada |

### La fecha de hoy

| # | Mandar | Tiene que pasar |
|---|---|---|
| 3.1 | `qué día es hoy?` | La fecha correcta |
| 3.2 | `/reunion Martín manda la propuesta el viernes` | En las tareas, el **día y el mes** (por ejemplo "vie 27/11"). **No** tiene que decir "fecha exacta: No mencionado" |

### Tareas y calendario

| # | Mandar | Tiene que pasar |
|---|---|---|
| 4.1 | `/reunion Quedamos en que Martín manda la propuesta el viernes, Laura llama al proveedor el lunes a las tres de la tarde y hay que revisar el presupuesto en algún momento.` | El resumen, y abajo `📅 Tareas detectadas` con las 3 numeradas |
| 4.2 | Mirar la tarea de Laura | Dice la hora (`lun .. 15:00`) |
| 4.3 | Mirar la del presupuesto | Dice `sin fecha` y **no** tiene link (no hay día que agendar) |
| 4.4 | **Tocar el link** de la tarea de Martín | Se abre Google Calendar con el evento ya cargado: el título, el día correcto y "Responsable: Martín" en los detalles |
| 4.5 | Guardar ese evento y abrir el calendario | El evento quedó en el día que decía el mensaje |
| 4.6 | Tocar el link de la tarea de Laura | El evento es de **una hora**, a las 15 (no de todo el día) |
| 4.7 | `/copy mejorame este título: Soluciones integrales` | **No** aparece el bloque de tareas: solo la skill `reunion` las saca (`tareas: si` en su encabezado) |

### Documentos PDF

| # | Mandar | Tiene que pasar |
|---|---|---|
| 5.6 | El PDF `docs/ejemplos/contrato_ejemplo.pdf`, con la leyenda *cuánto hay que pagar y cuándo?* | El aviso de "Recibí el documento", y después la respuesta con el monto y **la página citada** (pág. 3) |
| 5.7 | El mismo PDF **sin leyenda** | Un resumen: qué es, puntos principales, fechas y montos, a tener en cuenta |
| 5.8 | Después de eso, preguntar `y si quiero cortarlo antes?` | Contesta sobre el mismo documento, sin tener que mandarlo de nuevo (memoria) |
| 5.9 | El PDF `docs/ejemplos/remito_escaneado.pdf` (es un escaneo: no tiene texto), preguntando *cuántos bultos y qué faltó?* | Lo lee igual, mirando las páginas, y **avisa al final** que lo leyó como imágenes. En el log: `PDF sin texto` y después `PDF escaneado leído con visión` |
| 5.10 | Un archivo `.zip` o `.xlsx` | No contesta nada. En el log: `Mensaje de tipo 'document' ... ignorado` |

### Imágenes

| # | Mandar | Tiene que pasar |
|---|---|---|
| 5.11 | La foto `docs/ejemplos/pizarron.jpg` **sin leyenda** | La describe y transcribe el texto tal cual |
| 5.12 | La misma foto con la leyenda *pasame las tareas con el responsable* | Las tres tareas con su responsable y la fecha resuelta (vie 27/11, lun 30/11) |
| 5.13 | Una foto de una factura, preguntando *cuánto es el total?* | El monto. Si no está nítido, tiene que decirlo en vez de arriesgar |
| 5.14 | Una foto movida o muy oscura | Avisa que no se lee y pide otra |
| 5.15 | Un GIF | No contesta nada (los modelos no aceptan ese formato) |

### Registro de uso y tope

| # | Mandar | Tiene que pasar |
|---|---|---|
| 4.8 | `/uso` | El resumen del día: tus consultas y tokens, y el total del bot |
| 4.9 | Una consulta cualquiera y después `/uso` otra vez | El número de consultas subió en 1 |
| 4.10 | Con `LIMITE_CONSULTAS_DIA=2`: tres consultas seguidas | La tercera avisa del límite y **no** llega a la IA (en el log: `TOPE DIARIO alcanzado`) |
| 4.11 | Con el tope alcanzado: `/ayuda` y `/uso` | Siguen funcionando |
| 4.12 | `docker compose restart bot` y después `/uso` | Los números **no** se perdieron (la base está fuera del contenedor) |

### Audios

| # | Mandar | Tiene que pasar |
|---|---|---|
| 5.1 | Una **nota de voz** de 20 a 30 segundos, hablando dos personas, que se presenten por el nombre y dejen una tarea con fecha | 1) El aviso "Recibí el audio…" enseguida. 2) El resumen. 3) Las tareas con sus links. 4) El **acta en Word** |
| 5.2 | Abrir el acta | Título, fecha, duración, el resumen, la **tabla de tareas** y la transcripción completa |
| 5.3 | Mirar la transcripción del acta | Los **nombres reales** en vez de "Hablante A" y "Hablante B" |
| 5.4 | Mirar el log de esa prueba | Las cuatro líneas: transcripción, hablantes identificados, SKILL, y `Tareas detectadas` |
| 5.5 | Un audio de más de 25 MB | Avisa que es muy largo y pide mandarlo en partes |

### Opcional: el archivo .ics

Solo si se quiere importar las tareas en la computadora. Hay que poner `TAREAS_ARCHIVO_ICS=true` en el
`.env` y correr `docker compose up -d`.

| # | Prueba | Tiene que pasar |
|---|---|---|
| 6.1 | Mandar de nuevo la prueba 4.1 | Llega además un archivo `tareas_....ics` |
| 6.2 | Abrirlo en el **teléfono** | WhatsApp lo muestra como un texto: **es el problema conocido**, y por eso existen los links |
| 6.3 | Pasarlo a la computadora y hacer Google Calendar → Importar | Los eventos entran bien |

### Planillas de Excel (`/planilla`)

| # | Prueba | Tiene que pasar |
|---|---|---|
| 7.1 | `/planilla objetivos del trimestre para Acomat, con indicador y meta` | En ~10 s: un mensaje con el título y la cantidad de filas, y un archivo `.xlsx` |
| 7.2 | Abrir el Excel | Encabezado en negrita con filtros, la primera fila queda fija al bajar, fechas como fechas |
| 7.3 | `/planilla agregale una columna de presupuesto` | La **misma** planilla con una columna más (no una nueva desde cero) |
| 7.4 | Pedir algo con `/plan` y después mandar `/planilla` solo | Pasa a Excel esa última respuesta |
| 7.5 | `/planilla` solo, sin haber hablado antes | Explica cómo usarlo, sin consultar a la IA |

---

## 9. Qué anotar de cada prueba

Para la defensa sirve tener el dato, no la impresión:

- Cuánto tardó (los logs lo dicen: `IA (...) respondió en X s`, `Audio transcripto en X s`).
- Los tokens de entrada y salida, que es lo que se paga.
- Qué salió mal y qué se cambió por eso. Los tres problemas que aparecieron en la primera prueba de
  las tareas están en [BITACORA.md](BITACORA.md).
