# Entrega del bot a la consultora

Checklist para pasar el proyecto de **prototipo que corre en mi máquina** a **herramienta de la
consultora**. El orden es por lo que bloquea al resto, no por dificultad.

Lo técnico está terminado y probado; lo que falta es casi todo de titularidad, plata y permisos.

| | |
|---|---|
| Estado | Prototipo funcionando, probado de punta a punta con un número real |
| Qué falta para entregarlo | Este documento |
| Fecha de inicio de la entrega | |
| Dueño del bot en la consultora | |
| Quién lo mantiene (1 o 2 h por mes) | |

> **El problema de fondo:** hoy el número está en la cuenta de WhatsApp de un negocio personal, con una
> tarjeta prepaga personal; la app de Meta, la clave de OpenAI y el repositorio también son personales, y
> corre en una PC con un túnel de dominio gratuito. Si la persona que lo armó se va, el bot se apaga.
> Resolver eso **es** la entrega.

---

## Paso 0. Reunión de decisión (1 hora)

Sin estas cuatro respuestas no se puede avanzar: todo lo demás necesita plata o una firma.

- [ ] **Presupuesto mensual aprobado.** Estimado: ~10 USD con uso bajo, 40 a 50 con uso medio, ~110 con uso
      alto (el detalle está en [BITACORA.md](BITACORA.md), sección 5).
- [ ] **Dueño del bot**: una persona con nombre, no "la empresa".
- [ ] **Quién lo mantiene**: renovar claves, dar de alta y de baja gente, mirar los logs.
- [ ] **Qué datos pueden pasar por la IA.** Cuando alguien manda el audio de una reunión, esa transcripción
      sale a OpenAI. Si ahí se hablan datos de clientes, lo tiene que aprobar la consultora. Decidir también
      si se exige el nivel pago de la IA (en el gratuito los datos pueden usarse para mejorar el producto).
- [ ] Avisar a los participantes antes de grabar una reunión, y dejarlo por escrito en la guía de uso
      (en Argentina aplica la ley 25.326 de protección de datos personales).

## Paso 1. Titularidad: todo a nombre de la consultora

Es lo que más tarda. **Empezar por la verificación del negocio**, que no depende de nosotros.

- [ ] **Verificación del negocio** en el Centro de seguridad de Meta: CUIT, constancia de AFIP, dominio.
      Es gratis y puede tardar **de días a semanas**.
- [ ] La **app de Meta** y la **cuenta de WhatsApp Business (WABA)** dentro del Business Manager de la
      consultora, no en un portfolio personal.
- [ ] **Migrar el número** a esa WABA. *Nota: a veces sale más rápido crear la WABA de la empresa y mover el
      número ahí que pelear con la cuenta vieja.*
- [ ] **Medio de pago de la empresa** cargado en WhatsApp Manager. Sin medio de pago, Meta corta los envíos
      que se cobran.
- [ ] **System user con token permanente**, creado desde la cuenta de la empresa (permisos
      `whatsapp_business_messaging` y `whatsapp_business_management`). El token actual deja de funcionar el
      día que saquen de la cuenta a quien lo generó.
- [ ] **Cuenta de OpenAI de la empresa**, con su tarjeta y su **límite de gasto**. Clave nueva en el `.env`.
- [ ] **Revocar la clave personal** de OpenAI una vez que la nueva esté andando.
- [ ] **Repositorio** en la cuenta de la consultora. La copia personal queda como registro del trabajo.
- [ ] Al menos **dos administradores** en cada cuenta (Meta, OpenAI, servidor, repo): si hay uno solo y se
      va de vacaciones, nadie puede tocar nada.

## Paso 2. Dónde corre de verdad

Una PC personal con un túnel de dominio gratuito no es una entrega: se cae cuando se apaga la máquina.

- [ ] Elegir el alojamiento:
  - **VPS de 5 a 7 USD por mes** a nombre de la consultora (recomendado): corre solo, IP fija, HTTPS propio.
  - **PC de la oficina con Cloudflare Tunnel** (gratis, dominio propio, sin los límites de ngrok).
- [ ] Levantarlo ahí (`docker compose up -d --build`, ver [COMANDOS.md](COMANDOS.md)).
- [ ] Apuntar el webhook de Meta a la URL definitiva.
- [ ] Comprobar que **vuelve solo** después de reiniciar el servidor (ya está `restart: unless-stopped`).
- [ ] **El acceso al servidor lo tiene la consultora**, no solo quien lo armó.

## Paso 3. Seguridad mínima antes de abrirlo a las 9 personas

Media jornada de trabajo, y es lo único de código que falta.

- [ ] **`VERIFICAR_FIRMA=true`** con el App Secret. Hoy está en `false`: cualquiera que adivine la URL del
      webhook puede mandar mensajes falsos y hacer gastar IA. Está programado y con tests; falta activarlo.
- [ ] **Poner el límite de consultas por persona y por día** (`LIMITE_CONSULTAS_DIA`, hoy sin tope).
      Ya está programado; falta decidir el número. Sin esto, una persona curiosa agota el saldo en una tarde.
- [ ] **Límite de gasto** en el panel de OpenAI.
- [ ] Los **9 números reales** en `data/autorizados.txt`. Si la lista la va a mantener la consultora,
      pasarla a Google Sheets (ya está previsto en el código).
- [ ] El `.env` vive **solo en el servidor**, con una copia en el gestor de contraseñas de la empresa.
      Nunca en un chat ni en el repositorio.

## Paso 4. Piloto antes de abrirlo a todos

- [ ] **2 o 3 personas, una o dos semanas.** Anotar qué preguntan de verdad (casi nunca es lo que uno
      imaginó), qué falla y cuánto costó.
- [ ] Ajustar las skills con eso.
- [ ] Abrirlo a los 9.
- [ ] **20 minutos de "cómo se usa"**: los comandos, `/ayuda`, `/nuevo`, qué no mandarle.

## Paso 5. La entrega formal

- [ ] Un documento (o esta misma carpeta `docs/`) que responda cinco preguntas:
  1. Qué hace y qué **no** hace.
  2. Cuánto cuesta por mes.
  3. Cómo se levanta y cómo se apaga.
  4. Cómo se agrega una persona y cómo se agrega una skill, **sin programar**: un número en un archivo y
     un `.md` en la carpeta `skills/`.
  5. A quién se llama si se cae.
- [ ] Capacitar a quien lo mantenga: renovar claves, alta y baja de personas, leer los logs.
- [ ] **Decidir: n8n o código, no los dos.** Mantener dos versiones de lo mismo es el doble de trabajo.
- [ ] Revisar que no quede **nada crítico a nombre personal ni en una tarjeta personal**.

---

> El plan completo, con las opciones de cada decisión y los tiempos, está en
> **[Migracion-a-la-consultora.pdf](Migracion-a-la-consultora.pdf)**, que es el documento para
> llevar a la reunión con Gerardo. Este archivo es el checklist de trabajo.

## Lo que falta técnicamente (y lo que no)

| | Estado |
|---|---|
| Webhook, filtro de autorizados, duplicados, números argentinos | Listo y probado |
| Respuestas con IA, varias skills, enrutador, memoria | Listo y probado |
| Audios: transcripción, nombres de los hablantes, resumen, acta en Word | Listo y probado |
| Tareas de la reunión con link al calendario | Listo y probado |
| PDFs (también escaneados) e imágenes | Listo y probado |
| Registro de uso, costo y tope diario por persona | Listo y probado |
| Confirmar antes de actuar (`/mandar`) | Listo; **el reenvío no llegó en la prueba real** (ventana de 24 h de Meta, ver abajo) |
| Acta en Word con el logo de DuE | Listo y probado |
| Audios largos partidos en bloques, en paralelo | Listo y probado: una reunión de 6,6 min pasó de unos 190 s a 136 s |
| Docker, tests (336), documentación | Listo |
| Firma del webhook (`VERIFICAR_FIRMA`) | Programado, **sin activar** |
| **Ver los fallos de entrega de Meta** | **Sin programar**: Meta acepta el mensaje y a veces no lo entrega; el bot ignora ese aviso |
| **Plantilla de Meta para escribir fuera de las 24 h** | **Sin hacer**: trámite con Meta. Sin eso, `/mandar` solo llega a quien le escribió al bot hace poco |
| Audios de más de 25 MB | **Falta un paso**: el audio ya se parte en bloques, pero la descarga sigue rechazando lo que pasa de 25 MB |
| Autorizados en Google Sheets | **Sin programar** (hoy es un archivo) |
| Crear el evento en el calendario **solo**, sin tocar el link | **Sin programar**: necesita la API de Google Calendar, una cuenta de servicio y decidir de quién es el calendario |
