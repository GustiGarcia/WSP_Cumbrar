# Decisiones pendientes y opciones

Guía para decidir con la consultora qué falta para dejar el bot funcionando de verdad.
Cada sección tiene las opciones, sus beneficios y desventajas, el costo aproximado y una recomendación.

> Precios y condiciones relevados el **19/11/2026**, en su mayoría de fuentes secundarias (blogs y foros),
> salvo donde se indica que son oficiales. **Confirmar en la página oficial de cada servicio antes de pagar.**
> Las fuentes están al final del documento.

**Resumen de decisiones:**

| # | Decisión | Opción recomendada | Costo aproximado |
|---|---|---|---|
| 1 | Proveedor de IA y carga de saldo | Gemini con saldo cargado (fuentes reales sin tocar código) | 10 USD de carga inicial; duran meses |
| 2 | Número de WhatsApp | Línea nueva (chip) solo para el bot | Lo que cueste el chip y mantener la línea |
| 3 | Pago a Meta (WhatsApp) | Tarjeta de crédito de la consultora cargada | 0 USD hasta 1.000 respuestas por mes |
| 4 | Alojamiento | VPS (o PC de la oficina con Cloudflare Tunnel si no quieren pagar) | 0 a 7 USD por mes |

---

## 1. Proveedor de IA y carga de saldo

**Situación actual:** el bot usa `gemini-3.5-flash-lite` en el plan gratuito, **sin búsqueda web**. Responde
(500 consultas por día), pero los datos salen marcados como *"sin verificar"*.

**Por qué no hay fuentes reales gratis:** en el plan gratuito, la búsqueda en Google tiene límite **0** para
"Gemini 3 and newer". Los modelos Gemini 2.5, que sí tenían búsqueda gratis, dan error 404
("no longer available to new users") para cuentas nuevas. Comprobado con la key de prueba.

### Opciones

| | **A. Gemini con saldo** | **B. GPT Luna (OpenAI)** | **C. Seguir gratis sin búsqueda** |
|---|---|---|---|
| Carga mínima | 10 USD (prepago desde oct-2026) | 5 USD (oficial; sugerido 10) | 0 |
| Costo por uso (2.000 consultas/mes) | ~1 a 15 USD/mes según el modelo | ~1 USD/mes (GPT-6 Luna) | 0 |
| Fuentes reales | ✅ Búsqueda en Google | ✅ Con su herramienta de búsqueda web (se cobra aparte) | ❌ "Sin verificar" |
| Trabajo de programación | **Ninguno**: cambiar `IA_BUSQUEDA_WEB=true` | Programar el proveedor (esqueleto en el README) y su búsqueda | Ninguno |
| Vencimiento del saldo | 12 meses | 12 meses | — |

**Beneficios y riesgos:**

- **A. Gemini con saldo**
  - ✅ Cero cambios en el código: el bot ya muestra las fuentes al final del mensaje.
  - ✅ Si la búsqueda falla, el bot ya responde "sin verificar" en vez de quedarse callado.
  - ⚠️ Si el saldo llega a 0, **se cortan todas las API keys de la cuenta**: activar la recarga automática o vigilar el saldo.
  - ⚠️ Hay reportes en el foro de Google de errores 429 con saldo cargado (demora en la sincronización).
- **B. GPT Luna**
  - ✅ Es el más barato por token y su carga mínima es menor.
  - ✅ Para la defensa suma: muestra que el diseño con `ProveedorIA` permite cambiar de IA.
  - ⚠️ Hay que programar el proveedor y el manejo de las citas de su búsqueda web.
- **C. Seguir gratis**
  - ✅ Sin costo.
  - ❌ No cumple el requisito de "cada dato con su fuente".

**Opción extra (sin pagar IA):** una API de búsqueda aparte con plan gratis. El bot busca primero, le pasa los
resultados a Gemini y muestra esos links como fuentes (esto se llama RAG). Fuentes reales sin pagar Gemini, pero
requiere programarlo, y no se verificaron los planes gratis de esas APIs.

**Recomendación:** **A (Gemini con 10 USD)**, por ser lo que menos trabajo lleva para tener fuentes reales.
B queda como mejora para mostrar el cambio de proveedor.

---

## 2. Número de WhatsApp real

El número de prueba (+1 555 167 9724) solo puede escribirle a 5 destinatarios y su token vence a las 24 h.
**Meta no da números**: la línea la consigue la consultora y después se conecta a Meta.

### Opciones

| | **A. Línea nueva solo para el bot** | **B. Coexistencia con un número que ya usa WhatsApp Business** |
|---|---|---|
| Qué es | Un chip prepago (o un fijo) que no tenga WhatsApp | El mismo número sigue en la app del celular y además se conecta a la API |
| Cómo se conecta | Desde el panel de desarrollador de Meta, como el número de prueba | Con "Embedded Signup", en la práctica **a través de un proveedor (BSP)** |
| Costo | Lo que cueste el chip y mantener la línea | El proveedor puede cobrar aparte |
| Requisitos | Que pueda recibir un SMS o una llamada | Que ya venga usando WhatsApp Business (las cuentas nuevas no califican enseguida), app 2.24.17 o superior, Business Manager |

**Beneficios y desventajas:**

- **A. Línea nueva**
  - ✅ Simple, sin intermediarios: es lo mismo que ya se probó.
  - ✅ No hace falta un celular prendido: el bot funciona por internet.
  - ⚠️ Ese número no se puede usar en la app de WhatsApp.
  - ⚠️ Mantener la línea activa (en un prepago, cargarle saldo cada tanto) por si Meta pide otro código.
- **B. Coexistencia**
  - ✅ El bot contesta en el número que la gente ya conoce y una persona puede seguir usando la app.
  - ❌ Se desvinculan los dispositivos vinculados (WhatsApp Web), las listas de difusión quedan en solo lectura y algunas funciones quedan solo en la app.
  - ❌ Más complejo, y suele requerir un proveedor.

**Recomendación:** **A (línea nueva)**: es un asistente interno de 9 personas. Que el chip esté **a nombre de la consultora**.

**Pasos** (detalle en la sección 6 de [BITACORA.md](BITACORA.md)):
1. Conseguir el chip, sin instalar WhatsApp con ese número.
2. En Meta for Developers → WhatsApp → **Agregar número de teléfono**: verificarlo con el código, cargar el nombre visible (Meta lo aprueba) y el PIN de 6 dígitos si lo pide.
3. Crear un **token permanente** (Usuario del sistema) y cargar el **medio de pago** (ver punto 3).
4. En el `.env`: `WHATSAPP_PHONE_NUMBER_ID` y `WHATSAPP_TOKEN` nuevos. Después, `docker compose up -d`.
5. Cargar las 9 personas en `data/autorizados.txt`: con un número real **cualquiera puede escribirle al bot**.
6. Activar la firma (`VERIFICAR_FIRMA=true` y `META_APP_SECRET`).
7. Si los mensajes no llegan al webhook, pasar la app a modo **Activo (Live)**, lo que pide una URL de política de privacidad.

---

## 3. Pago a Meta por los mensajes de WhatsApp

A diferencia de la IA, **no es con saldo cargado por adelantado**: se registra una **tarjeta de crédito** y
Meta cobra lo usado, cuando la deuda llega a un tope que fija Meta (por ejemplo 20 USD) o a fin de mes.

| Uso estimado | Respuestas por mes | Costo por mes |
|---|---|---|
| 9 personas × 4 consultas por día | ~800 | **0 USD** (entra en las 1.000 gratis por número) |
| 9 personas × 10 consultas por día | ~2.000 | ~30 USD (1.000 pagas × ~0,03 USD en Argentina) |

- Desde el **1/10/2026** también se cobran las respuestas dentro de la ventana de 24 h; los primeros **1.000 mensajes por mes de cada número son gratis**.
- Las fuentes no coinciden sobre qué pasa **sin tarjeta**: según unas, se pueden usar las 1.000 gratis; según otras, se bloquean las respuestas.

**Recomendación:** cargar una **tarjeta de crédito de la consultora**. Si no pasan de 1.000 mensajes, no se cobra nada.
Confirmar la tarifa de Argentina en la tabla oficial de Meta.

---

## 4. Alojamiento (dónde corre el bot)

| Opción | Costo por mes | Trabajo | ¿Depende de una PC prendida? |
|---|---|---|---|
| **A. PC + ngrok** (como se probó) | 0 | Ninguno | Sí |
| **B. PC + Cloudflare Tunnel** | 0 (más el dominio por año) | Poco | Sí |
| **C. VPS** (Hetzner, DigitalOcean) | ~5 a 7 USD | Poco: el mismo `docker compose up -d` | No |
| **D. Cloudflare Containers** | ~5 a 7 USD | Más: un Worker en JavaScript y `wrangler` | No |

**Beneficios y desventajas:**

- **A. PC + ngrok**
  - ✅ Gratis y ya funciona.
  - ❌ Si la PC se apaga, se reinicia por Windows Update o se corta la luz, el bot se cae.
  - ⚠️ Depende del plan gratis de ngrok.
- **B. PC + Cloudflare Tunnel**
  - ✅ El túnel es gratis, con dirección propia (por ejemplo `bot.cumbrar.com.ar`) y más profesional.
  - ❌ Requiere un dominio en Cloudflare, y la PC tiene que estar siempre prendida.
- **C. VPS**
  - ✅ Siempre encendido, en un datacenter.
  - ✅ **Corre el `docker-compose.yml` actual sin cambios.**
  - ⚠️ Hay que administrar un Linux básico (actualizaciones) y poner HTTPS (Caddy con dominio, o el perfil `tunel` de ngrok).
- **D. Cloudflare Containers**
  - ✅ Sin servidor que administrar.
  - ❌ Requiere el plan Workers Paid (**5 USD por mes**, sin plan gratis). Incluye 25 GiB-hora de memoria y 375 minutos de CPU; un contenedor prendido todo el mes se pasa de la memoria incluida (estimado 1 a 2 USD más).
  - ❌ Hace falta un Worker en JavaScript o TypeScript delante del contenedor: otra tecnología más para mantener y explicar.

**Recomendación:** si se paga hosting, **C (VPS)**: mismo precio que D y cero cambios. Si no se quiere pagar,
**B (PC de la oficina + Cloudflare Tunnel)**, siempre que esa PC esté siempre prendida y alguien se haga cargo.

---

## 5. Costo total estimado por mes

| Escenario | IA | WhatsApp | Hosting | Línea | **Total** |
|---|---|---|---|---|---|
| Mínimo (PC de la oficina, uso bajo) | ~1 | 0 | 0 | ~3 | **~4 USD** |
| Recomendado (VPS, uso medio ~800 respuestas) | ~1 a 5 | 0 | ~6 | ~3 | **~10 a 14 USD** |
| Uso alto (VPS, ~2.000 respuestas) | ~5 a 15 | ~30 | ~6 | ~3 | **~45 a 55 USD** |

Más la carga inicial de la IA (10 USD Gemini / 5 USD OpenAI), que dura meses.

**Costo que no figura en la tabla: alguien de la consultora tiene que mantener el bot** (claves, usuarios, saldo
y servidor): calcular 1 o 2 horas por mes.

---

## Fuentes

**IA**
- [Facturación de la API de Gemini (Google)](https://ai.google.dev/gemini-api/docs/billing?hl=tr)
- [Topes de gasto de Gemini (tokencost)](https://tokencost.app/blog/gemini-api-billing-caps-2026)
- [Precios de Gemini (findskill)](https://findskill.ai/blog/gemini-api-pricing-guide)
- [Reporte de 429 con saldo cargado (foro de Google)](https://discuss.ai.google.dev/t/prepay-balance-20-shown-but-api-still-returns-prepayment-credits-are-depleted-after-two-10-top-ups/176985)
- [Prepago de la API de OpenAI (centro de ayuda, oficial)](https://help.openai.com/en/articles/8264644-setting-up-prepaid-api-billing)
- [Precios de GPT-6 Luna (eesel)](https://www.eesel.ai/blog/gpt-6-luna-pricing)
- Límites del plan gratuito de Gemini: https://ai.dev/rate-limit (panel de la cuenta, revisado el 19/11/2026)

**WhatsApp**
- [Precios de WhatsApp Business Platform (Meta, oficial)](https://developers.facebook.com/docs/whatsapp/pricing)
- [Mensajes de servicio desde octubre de 2026 (wawcd)](https://wawcd.com/blog/whatsapp-pricing-change-october-2026)
- [Facturación de la cuenta de WhatsApp Business (ChatArchitect)](https://support.chatarchitect.com/books/whatsapp-business-platform/page/about-billing-for-your-whatsapp-business-account)
- [Fecha límite para el medio de pago (Invent)](https://www.useinvent.com/blog/meta-whatsapp-payment-method-deadline-what-it-means-what-to-do)
- [Embedded Signup (Meta, oficial)](https://developers.facebook.com/documentation/business-messaging/whatsapp/embedded-signup/overview)
- [Coexistencia (360dialog)](https://docs.360dialog.com/partner/onboarding/whatsapp-coexistence)
- [Coexistencia en 2026 (Chakra)](https://chakrahq.com/article/whatsapp-business-app-api-coexistence-2026)
- [Coexistencia: qué se pierde (theautomate.ai)](https://theautomate.ai/blog/whatsapp-coexistence/)

**Alojamiento**
- [Precios de Cloudflare Containers (Cloudflare, oficial)](https://developers.cloudflare.com/containers/pricing/)
- [Cloudflare Containers en 2026 (Sliplane)](https://sliplane.io/blog/cloudflare-released-containers-everything-you-need-to-know)
- [Guía completa de Cloudflare Tunnel (Flavio Copes)](https://flaviocopes.com/cloudflare-tunnel/)
- [Configurar Cloudflare Tunnel en 2026 (Tech Insider)](https://tech-insider.org/cloudflare-tunnel-setup-2026-homelab/)
