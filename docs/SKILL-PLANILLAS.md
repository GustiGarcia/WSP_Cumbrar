# Skill: planillas de pedidos de Blow Max

Foto de una planilla en papel → faltantes y reemplazos registrados en Drive.

| | |
|---|---|
| Pedido original | Gerardo, en ClickUp. Prioridad urgente, "in progress", 9 días sin tocar ni asignar |
| Quién tiene la información | Diego Croceri |
| Estado | **Sin empezar.** Falta ver una planilla real |
| Encaja con | El asistente de WhatsApp: el armador saca la foto, la manda al bot y el bot registra |

> **Nada de esto se puede programar antes de ver una planilla completada de verdad.**
> Todo lo de la sección 3 son supuestos para confirmar o tirar.

---

## 1. Lo que hay que conseguir de Diego

Lo más importante es lo primero. Si de la charla salís solo con eso, ya sirve.

### Materiales (salir con los archivos, no con la descripción)

- [ ] **De 5 a 10 fotos de planillas ya completadas**, sacadas por los armadores con su celular,
      tal como las mandarían. De **distintos armadores** y, si hay, alguna **mal sacada**
      (movida, oscura, de costado, con sombra). Las fotos lindas no sirven para diseñar esto.
- [ ] La **planilla en blanco**: el PDF o el archivo de donde se imprime.
- [ ] El **catálogo de productos** de Blow Max: código, descripción y presentación, en Sheet o CSV.
      Sin esto, el bot no puede verificar lo que lee y va a inventar códigos.
- [ ] El **informe** que se alimenta con estos datos: una copia, aunque esté a medio hacer.
- [ ] Si hoy alguien carga esto a mano en algún lado, **el archivo donde lo carga**.

### Sobre la planilla

- [ ] ¿Es **siempre la misma** planilla, o hay versiones o cambia según el pedido?
- [ ] ¿Qué columnas tiene y **cuáles completa el armador a mano**?
- [ ] ¿Cómo se marca un **faltante**? ¿Tilde, cruz, círculo, tachado, una cantidad escrita?
      ¿Hay una convención escrita o cada uno hace la suya?
- [ ] ¿Cómo se anota un **reemplazo**? ¿En la misma línea, al margen, al pie?
      ¿Se escribe el código del producto que entra, o solo el nombre?
- [ ] Faltante y reemplazo, ¿van siempre juntos? ¿Puede haber faltante sin reemplazo y al revés?
- [ ] ¿La planilla tiene un **número de pedido** u otro dato que la identifique sin repetirse?
- [ ] ¿Cuántas **páginas** tiene? ¿Entra en una foto o son varias?
- [ ] ¿Cuántas planillas por día, en promedio y en un día pico?
- [ ] ¿Quién la completa, quién la firma y quién la guarda después?

### Sobre dónde se registra

- [ ] ¿**Qué Drive**? ¿De la consultora o de Blow Max? ¿Con qué cuenta de Google?
- [ ] ¿Un **Sheet que se va llenando** o un archivo por planilla? (ver sección 3: propongo un Sheet)
- [ ] ¿Se **archiva también la foto**? ¿Con qué nombre y en qué carpeta?
- [ ] ¿Quién mira el informe y **cada cuánto**? ¿Diario, semanal, por pedido?
- [ ] ¿Qué **preguntas tiene que contestar** el informe? Por ejemplo: qué productos faltan más
      seguido, cuántos reemplazos por pedido, qué armador marca más faltantes.
- [ ] ¿Hay un **formato ya acordado** con el cliente, o lo definimos nosotros?

### Sobre el proceso y las personas

- [ ] ¿Quiénes son los armadores, cuántos son y **usan WhatsApp en el trabajo**?
- [ ] Hoy el bot responde **solo a 9 personas autorizadas de la consultora**. ¿Los armadores
      son de Blow Max? Si sí, hay que autorizar gente de afuera: es una decisión, no un trámite.
- [ ] Cuando el bot lea algo mal, **¿quién lo corrige y cuándo?** ¿El armador en el momento,
      o alguien después revisando el Sheet?
- [ ] **¿Qué pasa hoy sin esto?** ¿Alguien lo carga a mano, se pierde, se avisa por teléfono?
      Sirve para saber si esto mejora algo de verdad.
- [ ] ¿Hay una **fecha**? ¿El cliente ya lo está esperando?

### Sobre los datos (esta conviene hacerla aunque incomode)

- [ ] Las planillas son de **un cliente**, no de la consultora. ¿Blow Max sabe y aprueba que sus
      pedidos de compra pasen por la API de un tercero (OpenAI) para ser leídos?
- [ ] ¿Las fotos tienen datos de personas (nombres, firmas, teléfonos)?
- [ ] ¿Las fotos se guardan o se descartan después de registrar?

### Cómo encarar la charla

Pedile que te **muestre el proceso una vez**, en vivo o por videollamada, en vez de contártelo.
Media hora mirando a un armador completar una planilla vale más que la lista entera de arriba.
Y preguntale **qué sale mal hoy**: ahí está el valor real, no en digitalizar por digitalizar.

---

## 2. Lo que esta tarea necesita del bot y todavía no existe

| Falta | Por qué | Tamaño |
|---|---|---|
| **Escribir en Google Sheets** | Hoy el bot no escribe en ningún lado. Necesita una cuenta de servicio de Google y un Sheet compartido con ella. **Es la misma decisión que quedó abierta con Calendar** | Medio |
| **Guardar archivos en Drive** | Si hay que archivar la foto | Chico, una vez resuelto lo anterior |
| **Conversación de confirmación** | El bot tiene que mostrar lo que leyó y esperar el "ok" antes de escribir (ver 3.3). Hoy la memoria existe, pero no hay un "pendiente de confirmar" | Medio |
| **Autorizar a los armadores** | Son números nuevos, posiblemente de Blow Max | Chico (una línea en el archivo), pero es una decisión |

La parte de **mirar la foto ya está hecha** (`app/imagenes.py`): se le manda al modelo con visión
y responde. Lo nuevo es sacar **datos estructurados** en vez de texto, y escribirlos.

---

## 3. Diseño preliminar

Todo esto es **para confirmar con una planilla en la mano**.

### 3.1. El flujo

```
Armador saca la foto  ->  la manda al bot por WhatsApp
                          |
                          v
                   el bot lee la planilla (modelo con visión)
                          |
                          v
                   contesta lo que entendió, marcando lo dudoso
                          |
                          v
                   el armador confirma ("ok") o corrige ("el 3 son 250")
                          |
                          v
                   recién ahí se escribe en el Sheet y se archiva la foto
```

**Nunca escribe sin confirmación.** Es la regla del proyecto y acá tiene un motivo concreto: un
código de producto mal leído es un pedido de compra mal registrado.

### 3.2. Contrato de datos

Lo que sale de una planilla. **Una planilla = una cabecera + N líneas con novedad.** No se registran
las líneas sin faltante ni reemplazo: el informe es sobre lo que falló.

```json
{
  "planilla": {
    "numero_pedido": "12345",
    "cliente": "Blow Max",
    "sucursal": "",
    "fecha": "2026-11-26",
    "armador": "Martín",
    "paginas": 1
  },
  "lineas": [
    {
      "orden": 3,
      "codigo": "BM-0471",
      "descripcion": "Lavandina 1L",
      "cantidad_pedida": 24,
      "cantidad_enviada": 12,
      "faltante": 12,
      "reemplazo_codigo": "BM-0478",
      "reemplazo_descripcion": "Lavandina 2L",
      "reemplazo_cantidad": 6,
      "observacion": "",
      "confianza": "alta",
      "dudas": []
    }
  ],
  "lectura": {
    "modelo": "gpt-6-luna",
    "momento": "2026-11-26T18:20:00",
    "calidad_foto": "buena",
    "lineas_no_legibles": 0
  }
}
```

`confianza` es **por línea**: `alta`, `media` o `baja`. `dudas` dice qué campo no se leyó bien
(`["cantidad_enviada"]`), para poder mostrárselo al armador y marcarlo en el Sheet.

### 3.3. Las reglas de incertidumbre (lo más importante del diseño)

Leer letra manuscrita y tildes en papel es lo más difícil que le podés pedir a un modelo con visión.
El diseño no tiene que evitar el error: tiene que **hacerlo visible**.

1. **Nunca inventar un código.** Si el código leído no está en el catálogo de Blow Max, no se
   corrige por el parecido: se marca como duda y se le pregunta al armador.
2. **Los números van con desconfianza.** Cantidades y códigos son lo que más daño hace si sale mal.
   Si un dígito no está nítido, la línea sale con `confianza: baja` y se pregunta.
3. **Lo que no se lee, se dice.** Nada de completar con lo más probable. Va `null` y queda en `dudas`.
4. **Si la foto está mal, se pide otra** antes de leer nada: movida, cortada, muy oscura, de costado.
5. **Si no se encuentra el número de pedido**, no se registra: sin identificador no se puede
   cruzar con nada después, y se duplicaría al reintentar.
6. El mensaje de confirmación muestra **primero lo dudoso**, no el total. El armador tiene que poder
   mirar tres líneas, no veinte.
7. En el Sheet queda **qué se corrigió a mano**: sirve para saber si el bot está funcionando y para
   mejorar las instrucciones.

### 3.4. La salida en Drive

Propongo **un solo Sheet que se va llenando**, con dos hojas. Un archivo por planilla no sirve para
hacer un informe: habría que abrir ciento cincuenta archivos para contar faltantes.

**Hoja `planillas`** — una fila por foto procesada:

| numero_pedido | fecha | armador | cargado_por | momento | foto | lineas_con_novedad | calidad | estado |
|---|---|---|---|---|---|---|---|---|

**Hoja `novedades`** — una fila por producto con faltante o reemplazo, que es lo que alimenta el informe:

| numero_pedido | fecha | orden | codigo | descripcion | pedida | enviada | faltante | reemplazo_codigo | reemplazo_descripcion | reemplazo_cantidad | observacion | confianza | corregido_a_mano |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|

Con eso, el informe sale con una tabla dinámica: faltantes por producto, por fecha, por armador.

La **foto** se archiva en una carpeta del mismo Drive, con el nombre
`pedido-12345_2026-11-26.jpg`, y el link va en la columna `foto`. Así cualquier dato se puede
verificar contra el papel sin buscar a nadie.

### 3.5. Lo que quedaría afuera de la primera versión

- Varias páginas por planilla (si una planilla entra en una foto, mejor).
- Corregir el Sheet desde WhatsApp después de confirmado.
- El informe en sí: esto deja los datos, el informe es otra tarea.

---

## 4. Riesgos

| Riesgo | Qué hacer |
|---|---|
| **El bot lee mal un código y nadie lo nota** | Confirmación obligatoria, el link a la foto en cada fila, y la columna de confianza para filtrar |
| **Las fotos reales son peores de lo esperado** | Por eso se piden 10 fotos reales **antes** de programar. Si la mitad no se lee, el proyecto cambia de forma (o se cambia la planilla) |
| **Los armadores no son de la consultora** | Autorizarlos es una decisión de Gerardo, y suma costo por consulta |
| **Las planillas son de un cliente** | Confirmar con Blow Max que sus pedidos pueden pasar por la API de OpenAI |
| **Depende de la cuenta de servicio de Google** | Es la misma decisión abierta de Calendar: conviene resolverla una vez para las dos cosas |
| **Nadie tocó la tarea en 9 días estando "urgente"** | Antes de pelearla, preguntar si sigue siendo urgente y para cuándo la espera el cliente |

---

## 5. Próximo paso

Conseguir las fotos. Con 10 planillas reales en la mano, en una tarde se sabe si esto es
una semana de trabajo o un mes.
