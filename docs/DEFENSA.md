# Preparación de la defensa

Guion de la demo, qué código mostrar, la comparación con n8n y las preguntas probables.

> Lo que se evalúa no es que el bot ande: es que puedas explicar **por qué está hecho así**.
> Una demo perfecta sin decisiones explicadas vale menos que una demo con un problema bien contado.

---

## 1. Las tres frases de arranque

Si solo entra esto, que entre esto:

> Armé un asistente interno por WhatsApp para una consultora de marketing: nueve personas le
> escriben como a un contacto más y les contesta con IA. Hay dos versiones, una en n8n y una con
> código propio en Python; esta es la de código, con 315 pruebas automáticas.
>
> Hace cuatro cosas que n8n no me daba: controlar el costo por persona, manejar los errores raros de
> la API de Meta, agregar habilidades sin tocar código, y cambiar de proveedor de IA con una línea
> del `.env`.
>
> Lo más interesante no es lo que funciona: es lo que falló y por qué.

---

## 2. El guion de la demo (8 minutos)

**Antes de empezar:** levantar el bot, los logs a la vista en una terminal grande, y el teléfono
compartiendo pantalla o con la cámara apuntada.

| Min | Qué hacer | Qué señalar |
|---|---|---|
| 0:00 | Mandar `/ayuda` | Las habilidades son archivos `.md`, no código. Agregar una es escribir un archivo |
| 0:30 | `/perfil YPF` | Mientras responde, mostrar el **log**: `RECIBIDO`, `SKILL: perfil (comando)`, los tokens. Al llegar: **las fuentes son links reales y se abren** |
| 2:00 | Escribir sin comando: *"necesito un post para LinkedIn sobre auditorías de marca"* | En el log: `SKILL: contenido (automático)`. La IA eligió la habilidad |
| 3:00 | Responder *"más corto"*, sin comando | `memoria: 2 mensajes`. Sigue el hilo |
| 3:30 | Mandar una **nota de voz** de una reunión corta, de dos personas | Mientras transcribe, explicar el flujo: webhook → 200 inmediato → segundo plano |
| 5:00 | Llega el resumen, las tareas con su link y el **acta en Word** | Abrir el acta: logo de DuE, tabla de tareas, transcripción con los nombres reales de quienes hablaron |
| 6:30 | Tocar el **link de una tarea** | Se abre el calendario con el evento cargado. **El bot no agenda solo**: deja el link |
| 7:00 | `/uso` | Consultas, tokens y **costo del día en dólares** |
| 7:30 | `/mandar <nombre>` y contestar **no** | Lo más importante de mostrar: **el bot no manda nada sin confirmación** |

**Si falla internet o la API:** no improvisar. Tener preparado de antes:

- Capturas de pantalla de cada paso (sacarlas el día anterior, con el chat real).
- Un acta de ejemplo abierta en una pestaña (`docs/ejemplos/`).
- La salida de `pytest -v` guardada en un archivo.
- Decirlo de frente: *"se cayó la conexión, les muestro la corrida de ayer"*. Pasa, y manejarlo bien
  suma más que esconderlo.

---

## 3. Qué código mostrar (3 lugares, no más)

Elegir pocos y explicarlos bien. Nadie quiere ver 3.700 líneas.

**1. `app/main.py`, la función del webhook.** Por qué responde 200 **antes** de hacer el trabajo: si
tardás, Meta reintenta y el usuario recibe la respuesta dos veces. Se ve `BackgroundTasks` y el
registro de duplicados por si igual reintenta. Es la decisión más de "sistemas" de todo el proyecto.

**2. `app/ia/base.py`, la interfaz `ProveedorIA`.** Dos implementaciones (Gemini y OpenAI) y una
fábrica que elige con una variable del `.env`. Y el caso real: cuando Gemini dejó de permitir
búsqueda web en el plan gratuito, cambiar de proveedor fue **una línea**. Mostrar también
`ProveedorContado`, el decorador que cuenta los tokens sin que las demás funciones se enteren.

**3. `app/skills.py` + la carpeta `skills/`.** Una habilidad es un `.md` con un encabezado. Se leen
en cada consulta, así que se pueden cambiar **sin reiniciar**. Es lo que permite que la consultora
agregue habilidades sin programar: el argumento más fuerte frente a "esto lo hacés con ChatGPT".

Si piden más: `app/telefonos.py` es chiquito y se entiende solo, y es el caso del 131030.

---

## 4. n8n vs. código propio

No decir que n8n es malo. Decir **para qué sirve cada uno**: n8n fue más rápido para saber si la idea
servía; el código fue necesario para dejarlo andando.

| | n8n | Código propio |
|---|---|---|
| Cómo se arma | Nodos que se conectan arrastrando | Funciones en Python |
| Velocidad para prototipar | **Más rápido** | Más lento al principio |
| Pruebas automáticas | Difícil | 315 tests con pytest |
| Control de versiones | Exportar un JSON | Git, con un commit por etapa |
| Casos especiales (549/54/15, duplicados, firma) | Nodos de código sueltos | Módulos propios, cada uno con sus tests |
| Cambiar de IA | Cambiar nodos | Una línea del `.env` |
| Agregar una habilidad | Armar un flujo nuevo | Un `.md`, sin tocar código |
| Control del costo | Lo que muestre la plataforma | Registro propio por persona y por día |
| Dependencias | n8n corriendo (o su plan pago) | Solo Python o Docker |

**La frase para cerrar:** *"n8n me sirvió para descubrir qué tenía que construir. El código me sirvió
para poder entregarlo."*

---

## 5. Los errores que conviene contar

Son lo mejor que tenés. Los tres, en orden de calidad:

**1. Los tests pasaban y la función estaba rota.** Agregué soporte de imágenes: lo puse en la
interfaz y en los dos proveedores, pero me olvidé del decorador que cuenta los tokens, que es por
donde pasa todo. Los 269 tests seguían verdes porque los de imágenes usaban un proveedor falso
**directo**, sin el decorador en el medio: probaban la pieza, no el camino. Lo descubrí mandando una
foto de verdad. Agregué dos tests: uno compara las firmas de las dos clases, y otro manda una foto
por el camino completo.
*Lo que muestra:* la diferencia entre "los tests pasan" y "está probado".

**2. Diseñé bien y elegí mal.** Para agendar las tareas de una reunión elegí mandar un archivo `.ics`
—formato estándar, sin credenciales, funciona con cualquier calendario—. Comprobé que Meta lo
aceptara. Pero cuando el usuario lo tocó en el teléfono, **WhatsApp lo abrió como un archivo de
texto**. Lo reemplacé por un link que abre el calendario con el evento cargado.
*Lo que muestra:* lo que no se puede verificar desde la computadora, no está verificado.

**3. La API dijo que sí y el mensaje nunca llegó.** El reenvío a un compañero devolvió éxito en el
log y no le llegó nada. Es la ventana de 24 horas de WhatsApp: si la persona no te escribió
recientemente, Meta acepta el pedido y después descarta el mensaje. El fallo llega como un aviso de
estado que el bot estaba ignorando.
*Lo que muestra:* un "200 OK" no es una entrega, y un sistema tiene que poder ver sus propios fallos.

Y si hay tiempo, el cuarto: **el tope de consultas se miraba tarde**. Elegir la habilidad
automáticamente ya es una consulta a la IA, y el tope se revisaba después: quien llegaba al límite
seguía gastando. El código hacía lo que decía, pero no lo que servía.

---

## 6. Preguntas probables

**¿Por qué no usaste directamente ChatGPT o n8n?**
Para la consultora, ChatGPT no responde por WhatsApp ni filtra quién pregunta ni controla el gasto
por persona. n8n sí lo hacía, pero sin pruebas automáticas, sin control de versiones real y sin
poder manejar los casos raros de la API de Meta. Las dos versiones existen; esta es la que se puede
entregar.

**¿Cuánto cuesta?**
Medido, no estimado: una reunión grabada de 30 minutos cuesta unos **USD 0,18**, y casi todo es la
transcripción del audio, no la IA. Una consulta de texto, menos de medio centavo. El bot lo informa
con `/uso`. Todo junto, entre 10 y 50 dólares por mes según el uso.

**¿Qué pasa si la IA se equivoca?**
Tres cosas, a propósito: las respuestas que buscan en la web traen **los links** para verificar; lo
que se lee de una foto o de un PDF escaneado trae un **aviso** de que hay que revisarlo; y **nada
sale para afuera sin confirmación**. El bot propone, la persona decide.

**¿Y la seguridad?**
Solo responde a números de una lista. Las claves van en un `.env` que nunca se sube al repositorio;
lo verifiqué sobre todo el historial de git. Y está programada la verificación de firma de Meta
(HMAC-SHA256 sobre el cuerpo crudo, comparada en tiempo constante), que falta activar porque depende
de una clave de la cuenta de Meta de la empresa.

**¿Cómo sabés que funciona si no lo usaron nueve personas todavía?**
No lo sé del todo, y es honesto decirlo. Lo que tengo es: 315 pruebas automáticas, pruebas reales de
punta a punta por WhatsApp de cada función, y un piloto planificado con 2 o 3 personas antes de
abrirlo. Lo que aprendí es que lo que falla no es el código: es lo que no se puede probar desde la
computadora.

**¿Qué harías distinto?**
Probar antes en el teléfono. Los tres errores que conté salieron todos de ahí. Y armar el mecanismo
de confirmación desde el principio, en vez de agregarlo cuando ya había funciones que escribían.

**¿Esto queda funcionando?**
Esa es la parte que no es código: el número, la tarjeta y las cuentas todavía son personales. El plan
de migración está escrito, con las opciones y los costos
([Migracion-a-la-consultora.pdf](Migracion-a-la-consultora.pdf)).

---

## 7. Lo que no hay que hacer

- Decir "la IA lo hace" sin poder explicar qué hace tu código alrededor. **Tu trabajo es el
  alrededor**: el filtro, el enrutador, el control de costo, los reintentos, la confirmación.
- Prometer lo que no está: la firma no está activada, los audios de más de 25 MB no entran, el bot
  no crea eventos solo. Decirlo antes de que lo pregunten queda mejor que que lo descubran.
- Mostrar código línea por línea. Tres lugares, bien explicados.
- Esconder los errores. Son la parte más interesante.

## 8. Checklist del día

- [ ] Bot levantado y probado **una hora antes**, no diez minutos antes.
- [ ] Capturas de todos los pasos de la demo, por si se cae la conexión.
- [ ] Un acta de ejemplo abierta, y la salida de `pytest -v` guardada.
- [ ] El teléfono cargado y con la pantalla compartida probada.
- [ ] Una nota de voz de reunión ya grabada, por si no se puede grabar en el momento.
- [ ] Los tres errores repasados, con el "qué muestra" de cada uno.
- [ ] El número de tests y el costo por reunión, de memoria.
