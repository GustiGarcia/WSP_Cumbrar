# Guía para usar el bot

Para las personas de la consultora que van a usar el asistente por WhatsApp.
No hace falta saber nada de programación.

El bot es un contacto más de WhatsApp: **+54 9 261 389-2309** ("DuE Consultora").
Le escribís como a cualquiera. Solo responde a los números autorizados.

---

## Lo primero

```
/ayuda
```

Te devuelve la lista de lo que sabe hacer. Si no te acordás de nada de esta guía, con eso alcanza.

---

## Comandos

| Comando | Qué hace |
|---|---|
| `/ayuda` | La lista de habilidades. También `/help` o `/start` |
| `/nuevo` | Borra la conversación y empieza de cero. También `/reset` o `/borrar` |
| `/uso` | Cuántas consultas y tokens se gastaron hoy, tuyos y de todo el bot, con el costo aproximado. También `/consumo` o `/gasto` |
| `/mandar <nombre>` | Le reenvía a esa persona lo último que te contestó el bot. **Te pregunta antes de mandarlo** |

## Habilidades

| Comando | Para qué | ¿Busca en internet? |
|---|---|---|
| `/perfil` | El perfil de una empresa, **cada dato con su fuente** | Sí |
| `/competencia` | Los competidores de una marca: posicionamiento, mensajes, oportunidades y amenazas | Sí |
| `/general` | Consultas sueltas del día a día | Sí |
| `/copy` | Textos de una web o landing: títulos, propuesta de valor, llamados a la acción | No |
| `/contenido` | Una pieza para un canal: post de redes, mail, artículo, gacetilla, caso de éxito | No |
| `/plan` | Un plan de campaña: objetivo, público, mensajes, canales, calendario y métricas | No |
| `/reunion` | Resumen de notas de una reunión, **con las tareas y un link para agendarlas** | No |
| `/documento` | Leer un PDF (no suele hacer falta: se activa sola al mandar el archivo) | No |
| `/imagen` | Mirar una foto (igual: se activa sola al mandar la foto) | No |

Se usan poniendo el comando y después el pedido, en el mismo mensaje:

```
/perfil YPF
```
```
/copy mejorame este título: Soluciones integrales para tu empresa
```
```
/plan campaña de lanzamiento para una app de turnos médicos, 3 meses, presupuesto chico
```

---

## No hace falta usar comandos

Si le escribís directamente, el bot **elige solo** la habilidad que corresponde:

> *necesito un post para LinkedIn sobre auditorías de marca*

Los comandos sirven para cuando querés asegurarte de cuál va a usar.

## Se acuerda de lo que venías hablando

Si el bot te pregunta algo y le contestás **sin comando**, sigue con el mismo tema:

> **Vos:** `/copy mejorame este título: Soluciones integrales`
> **Bot:** ¿A qué tipo de cliente apuntan?
> **Vos:** `pymes de Mendoza`
> **Bot:** *(tres títulos para pymes de Mendoza)*

- Se olvida sola a los **30 minutos** sin mensajes.
- Un comando nuevo (`/perfil …`) arranca otro tema, sin arrastrar lo anterior.
- `/nuevo` borra todo y empieza de cero.

---

## Pasarle algo a un compañero

Si el bot te contestó algo que le sirve a otra persona del equipo:

> **Vos:** `/mandar Laura`
>
> **Bot:** 📨 Le voy a mandar esto a *Laura Perez*:
> *(lo que te había contestado)*
> ¿Lo mando? Contestá *sí* o *no*.
>
> **Vos:** dale
>
> **Bot:** ✅ Listo, se lo mandé a *Laura Perez*.

A Laura le llega con un *"De parte de…"* con tu nombre. **Nunca manda nada sin tu confirmación**, y
si contestás cualquier otra cosa, lo cancela. Solo se le puede mandar a gente de la lista.

## Mandarle archivos

No necesitan comando. Lo importante: **escribí lo que querés en la leyenda del archivo**, al adjuntarlo.

### Una nota de voz o un audio de reunión

Se la mandás y te devuelve:

1. El **resumen**: participantes, temas, decisiones, tareas y próximos pasos.
2. Las **tareas detectadas**, cada una con un link que abre el calendario con el evento ya cargado.
3. Un **acta de reunión en Word**, editable, con el resumen, la tabla de tareas y la transcripción
   completa.

Distingue quién habló y, si se presentan por el nombre ("hola, soy Laura"), usa los nombres reales.

> **Avisá siempre a los participantes antes de grabar una reunión.**

### Un PDF

Se lo mandás con lo que querés saber en la leyenda:

> *cuánto hay que pagar y cuándo?*

Responde **citando la página** de cada dato ("pág. 3"), así lo podés verificar. Sin leyenda, lo
resume. Después podés seguir preguntando sobre el mismo documento sin volver a mandarlo.

### Una foto

El pizarrón después de una reunión, una factura, la captura de un error:

> *pasame las tareas con el responsable*

Sin leyenda, describe la foto y transcribe el texto que se lea.

---

## Qué tener en cuenta

| | |
|---|---|
| **Revisá siempre los datos** | Es una IA: puede equivocarse. En las consultas con fuentes, abrí los links. En las actas y en las fotos, chequeá nombres, montos y fechas |
| **Los números de una foto** | Si un monto o un CUIT no están nítidos, el bot avisa en vez de arriesgar. Si no avisó pero la foto estaba borrosa, verificalo igual |
| **Audios** | Hasta 25 MB (alcanza para una reunión de alrededor de una hora) |
| **PDF** | Hasta 20 MB. Si está **escaneado** (son fotos de páginas) igual lo lee, mirando las páginas: en ese caso te avisa y conviene revisar los números |
| **Fotos** | Hasta 5 MB, en JPG, PNG o WebP |
| **Tarda** | Un texto, unos segundos. Un audio largo, unos minutos: el bot avisa que lo recibió y después manda el resumen |
| **Si no contesta** | Puede que tu número no esté en la lista de autorizados, o que se haya llegado al tope de consultas del día. Probá con `/uso` |

## Privacidad

- Lo que le mandás **pasa por la IA** (OpenAI) para poder responderte. Antes de mandarle documentos o
  fotos de clientes, confirmá con la consultora que está bien hacerlo.
- Los audios, los PDF y las fotos **no se guardan**: se procesan y se descartan.
- Las conversaciones se guardan hasta 30 minutos, para poder seguir el hilo, y después se borran.
- Queda registrado quién hizo cuántas consultas y cuántos tokens gastó, **sin el texto** de los
  mensajes.

---

¿Algo no anda o te falta una habilidad? Avisale a Gustavo.
