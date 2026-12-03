"""
Arma el PDF "Migración del asistente de WhatsApp a la consultora".

    .venv\\Scripts\\python.exe scripts/armar_pdf_migracion.py

Genera docs/Migracion-a-la-consultora.pdf. El contenido está acá adentro, en
las listas de abajo, así se puede actualizar y volver a generar el PDF.

Necesita reportlab (no es dependencia del bot):
    .venv\\Scripts\\python.exe -m pip install reportlab
"""
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    HRFlowable, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

SALIDA = Path("docs/Migracion-a-la-consultora.pdf")

AZUL = colors.HexColor("#1F3864")
GRIS = colors.HexColor("#6B6B6B")
GRIS_CLARO = colors.HexColor("#F0F0F0")
VERDE = colors.HexColor("#2E7D32")

estilos = getSampleStyleSheet()
NORMAL = ParagraphStyle("cuerpo", parent=estilos["Normal"], fontSize=10, leading=14,
                        alignment=TA_JUSTIFY, spaceAfter=6)
CHICO = ParagraphStyle("chico", parent=NORMAL, fontSize=8.5, leading=11, textColor=GRIS)
CELDA = ParagraphStyle("celda", parent=estilos["Normal"], fontSize=8.5, leading=11)
CELDA_TITULO = ParagraphStyle("celda_titulo", parent=CELDA, textColor=colors.white,
                              fontName="Helvetica-Bold")
TITULO = ParagraphStyle("titulo", parent=estilos["Title"], fontSize=22, leading=26, textColor=AZUL)
SUBTITULO = ParagraphStyle("subtitulo", parent=estilos["Normal"], fontSize=12, leading=16,
                           textColor=GRIS, alignment=1, spaceAfter=18)
H1 = ParagraphStyle("h1", parent=estilos["Heading1"], fontSize=14, leading=18, textColor=AZUL,
                    spaceBefore=16, spaceAfter=8)
H2 = ParagraphStyle("h2", parent=estilos["Heading2"], fontSize=11.5, leading=15, textColor=AZUL,
                    spaceBefore=10, spaceAfter=4)
ITEM = ParagraphStyle("item", parent=NORMAL, leftIndent=14, bulletIndent=4, spaceAfter=3)
RECUADRO = ParagraphStyle("recuadro", parent=NORMAL, backColor=GRIS_CLARO, borderPadding=8,
                          spaceBefore=6, spaceAfter=10)


def parrafo(texto, estilo=NORMAL):
    return Paragraph(texto, estilo)


def vinetas(items, estilo=ITEM):
    return [Paragraph(t, estilo, bulletText="•") for t in items]


def casillas(items):
    return [Paragraph(t, ITEM, bulletText="☐") for t in items]


def tabla(filas, anchos, encabezado=True):
    datos = [[Paragraph(c, CELDA_TITULO if (encabezado and f == 0) else CELDA) for c in fila]
             for f, fila in enumerate(filas)]
    t = Table(datos, colWidths=anchos, repeatRows=1 if encabezado else 0)
    estilo = [
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#BFBFBF")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]
    if encabezado:
        estilo += [("BACKGROUND", (0, 0), (-1, 0), AZUL)]
        estilo += [("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F7F8FA")])]
    t.setStyle(TableStyle(estilo))
    return t


def pie(canvas, documento):
    canvas.saveState()
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(GRIS)
    canvas.drawString(2 * cm, 1.2 * cm, "Asistente de WhatsApp — Migración a la consultora · DuE")
    canvas.drawRightString(19 * cm, 1.2 * cm, f"Página {canvas.getPageNumber()}")
    canvas.restoreState()


def contenido():
    c = []

    # ---------- Portada ----------
    c.append(Spacer(1, 2.5 * cm))
    c.append(parrafo("Migración del asistente de WhatsApp", TITULO))
    c.append(parrafo("De un prototipo en una PC personal a una herramienta de la consultora", SUBTITULO))
    c.append(HRFlowable(width="100%", color=AZUL, thickness=1.2, spaceAfter=14))
    c.append(tabla([
        ["", ""],
        ["Documento", "Plan de migración, con las opciones y una recomendación para cada decisión"],
        ["Para", "Gerardo Biondolillo (decisiones) y Enzo Rojas (técnico)"],
        ["De", "Gustavo Garcia — práctica profesionalizante, Tecnicatura en Desarrollo de Software (IES 9-023)"],
        ["Fecha", "3 de diciembre de 2026"],
        ["Estado del bot", "Funcionando y probado de punta a punta con un número real"],
    ], [4 * cm, 12 * cm], encabezado=False))

    c.append(Spacer(1, 0.8 * cm))
    c.append(parrafo(
        "<b>En una frase:</b> el asistente funciona, pero hoy depende de cuentas, de una tarjeta y de "
        "una computadora personales. Este documento es lo que hay que hacer para que sea de la "
        "consultora y siga funcionando sin mí.", RECUADRO))

    c.append(Spacer(1, 0.4 * cm))
    c.append(parrafo("Qué hace hoy el asistente", H2))
    c.extend(vinetas([
        "Responde consultas por WhatsApp, solo a las personas autorizadas.",
        "Arma perfiles de empresas y análisis de competencia <b>con las fuentes reales</b> de cada dato.",
        "Escribe textos de campaña, posts y planes de marketing, con instrucciones propias de la consultora.",
        "Transcribe audios de reuniones separando quién habló, y devuelve un <b>acta en Word</b> con el "
        "logo de la consultora. Las reuniones largas se parten en bloques y se procesan en paralelo.",
        "Saca las tareas de la reunión y manda un link para agendarlas.",
        "Lee PDFs citando la página de cada dato, incluso escaneados, y mira fotos (un pizarrón, una "
        "factura, una captura).",
        "<b>No manda nada a nadie sin confirmación</b>: prepara la acción y espera un “sí”.",
        "Lleva el registro de cuánto gasta cada persona, con tope diario configurable.",
    ]))
    c.append(parrafo(
        "336 pruebas automáticas, documentación completa y un registro de todas las decisiones. "
        "El detalle técnico está en el repositorio del proyecto.", CHICO))

    c.append(PageBreak())

    # ---------- 1. El problema ----------
    c.append(parrafo("1. El problema que resuelve esta migración", H1))
    c.append(parrafo(
        "El asistente está terminado y probado. Lo que falta no es programación: es titularidad, "
        "plata y permisos. Hoy la situación es esta:", NORMAL))
    c.append(tabla([
        ["Pieza", "Hoy está a nombre de", "Qué pasa si no se cambia"],
        ["Número de WhatsApp", "La cuenta de un negocio personal", "La consultora no controla su propio canal"],
        ["Medio de pago en Meta", "Una tarjeta prepaga personal", "Si esa tarjeta falla, Meta corta los envíos"],
        ["App de Meta y token", "Cuenta personal", "El token deja de servir el día que esa persona sale de la cuenta"],
        ["Clave de OpenAI", "Cuenta personal con crédito prepago", "El gasto de la consultora lo paga una persona"],
        ["Dónde corre", "Una PC personal, con un túnel gratuito", "Se apaga la máquina y el bot deja de responder"],
        ["Repositorio", "Cuenta personal", "El código de la consultora vive afuera"],
    ], [3.6 * cm, 5.4 * cm, 7 * cm]))
    c.append(parrafo(
        "<b>Dicho de otro modo:</b> hoy, si quien armó el bot se va de vacaciones y se apaga su "
        "computadora, el asistente se apaga con ella. Resolver eso <i>es</i> la entrega.", RECUADRO))

    # ---------- 2. Decisiones ----------
    c.append(parrafo("2. Las decisiones, con sus opciones", H1))
    c.append(parrafo(
        "Son seis. Las primeras cuatro necesitan una respuesta de la consultora antes de que se pueda "
        "avanzar; ninguna lleva más de una reunión de una hora.", NORMAL))

    c.append(parrafo("Decisión 1 — Dónde corre el bot", H2))
    c.append(tabla([
        ["Opción", "Costo", "A favor", "En contra"],
        ["PC de la oficina con ngrok<br/>(lo de hoy)", "0", "Ya funciona", "Se cae al apagar la máquina; el dominio gratuito tiene límites y se puede perder"],
        ["PC de la oficina con<br/>Cloudflare Tunnel", "0", "Dominio propio, sin los límites de ngrok", "Sigue dependiendo de que esa PC esté prendida"],
        ["<b>VPS chico</b><br/>(recomendado)", "5 a 7 USD<br/>por mes", "Corre solo, IP fija, HTTPS propio, se reinicia sin que nadie esté", "Hay que contratarlo a nombre de la consultora"],
        ["Nube grande<br/>(AWS, Google Cloud)", "Variable", "Escala", "Complejidad y costo que este bot no necesita"],
    ], [4 * cm, 2.4 * cm, 4.6 * cm, 5 * cm]))
    c.append(parrafo(
        "<b>Recomendación:</b> VPS. Por el precio de dos cafés al mes se termina la dependencia de "
        "una computadora encendida, y el acceso queda en manos de la consultora.", NORMAL))

    c.append(parrafo("Decisión 2 — De quién son las cuentas", H2))
    c.append(parrafo(
        "No hay opciones reales acá: o las cuentas son de la consultora, o esto no es una entrega. "
        "Lo que sí se puede elegir es el orden y quién hace cada trámite.", NORMAL))
    c.extend(vinetas([
        "<b>Verificación del negocio en Meta</b> (CUIT, constancia de AFIP, dominio). Es gratis y puede "
        "tardar <b>de días a semanas</b>: conviene empezar por acá porque no depende de nosotros.",
        "<b>App y cuenta de WhatsApp Business</b> dentro del Business Manager de la consultora.",
        "<b>Migrar el número</b> a esa cuenta. A veces sale más rápido crear la cuenta de la empresa y "
        "mover el número ahí que pelear con la vieja.",
        "<b>Cuenta de OpenAI de la empresa</b>, con su tarjeta y su límite de gasto. Después, revocar la clave personal.",
        "<b>Dos administradores por cuenta</b>, siempre. Con uno solo, unas vacaciones dejan a la consultora sin acceso.",
    ]))

    c.append(parrafo("Decisión 3 — Presupuesto", H2))
    c.append(tabla([
        ["Escenario", "Costo mensual estimado", "Qué incluye"],
        ["Uso bajo", "~10 USD", "Consultas de texto, pocos audios"],
        ["Uso medio", "40 a 50 USD", "Uso diario de las 9 personas, reuniones grabadas"],
        ["Uso alto", "~110 USD", "Uso intensivo y muchos audios largos"],
    ], [3.5 * cm, 4.5 * cm, 8 * cm]))
    c.append(parrafo(
        "Dato medido, no estimado: resumir una reunión grabada de 30 minutos cuesta alrededor de "
        "<b>USD 0,18</b>, y casi todo es la transcripción del audio, no la inteligencia artificial. "
        "Una consulta de texto cuesta menos de medio centavo. El bot informa el gasto del día con el "
        "comando <font face='Courier'>/uso</font>, así que el presupuesto se controla con datos reales "
        "desde el primer día.", NORMAL))

    c.append(parrafo("Decisión 4 — Qué datos pueden pasar por la inteligencia artificial", H2))
    c.append(parrafo(
        "Cuando alguien manda el audio de una reunión, un PDF o la foto de un documento, ese contenido "
        "sale a los servidores de OpenAI para poder procesarlo. Si ahí hay datos de clientes, la "
        "consultora tiene que aprobarlo sabiendo que lo está aprobando. Tres puntos concretos:", NORMAL))
    c.extend(vinetas([
        "Definir qué se puede mandar y qué no (por ejemplo: material de clientes, sí o no).",
        "Usar el <b>nivel pago</b> de la IA: en los niveles gratuitos los datos pueden usarse para "
        "mejorar el producto del proveedor.",
        "Avisar a los participantes antes de grabar una reunión. En Argentina aplica la ley 25.326 de "
        "protección de datos personales, y además es lo razonable.",
    ]))

    c.append(parrafo("Decisión 5 — Quién lo mantiene", H2))
    c.append(parrafo(
        "Una o dos horas por mes: renovar claves cuando corresponda, dar de alta y de baja personas, "
        "mirar el gasto y los logs. Tiene que ser una persona con nombre, no “la empresa”. Agregar una "
        "persona es escribir un número en un archivo, y agregar una habilidad nueva es escribir un "
        "archivo de texto: <b>ninguna de las dos cosas requiere programar</b>.", NORMAL))

    c.append(parrafo("Decisión 6 — n8n o código propio", H2))
    c.append(parrafo(
        "Existen las dos versiones. Mantener las dos es el doble de trabajo para el mismo resultado. "
        "La versión en código tiene las pruebas automáticas, el control de costos, el historial de "
        "cambios y todo lo que se agregó después (audios, actas, PDFs, fotos). La recomendación es "
        "quedarse con una sola y dejar la otra como registro.", NORMAL))

    # ---------- 3. Plan ----------
    c.append(parrafo("3. Plan de migración", H1))
    c.append(parrafo(
        "Cinco fases. Los tiempos de trabajo son chicos; lo que manda el calendario es la verificación "
        "del negocio en Meta, que depende de ellos.", NORMAL))
    c.append(tabla([
        ["Fase", "Qué pasa", "Trabajo", "Depende de"],
        ["0. Reunión de decisión", "Las seis decisiones de la sección 2", "1 hora", "Gerardo"],
        ["1. Titularidad", "Verificación del negocio, cuentas y número a nombre de la consultora, medio de pago, token permanente, clave de OpenAI de la empresa", "2 a 4 horas repartidas", "<b>Meta: días a semanas</b>"],
        ["2. Alojamiento", "Contratar el VPS, levantar el bot ahí, apuntar el webhook, comprobar que vuelve solo tras un reinicio", "Media jornada", "Fase 0"],
        ["3. Seguridad", "Activar la verificación de firma, cargar los 9 números, poner el tope diario y el límite de gasto en OpenAI", "Media jornada", "Fase 1"],
        ["4. Piloto", "2 o 3 personas durante una o dos semanas: qué preguntan de verdad, qué falla, cuánto costó", "1 a 2 semanas de uso", "Fase 3"],
        ["5. Apertura y entrega", "Las 9 personas, 20 minutos de “cómo se usa”, y capacitar a quien lo mantenga", "2 horas", "Fase 4"],
    ], [3.2 * cm, 6.4 * cm, 3 * cm, 3.4 * cm]))
    c.append(parrafo(
        "<b>Sugerencia de orden:</b> arrancar la fase 1 el mismo día de la reunión, aunque el resto no "
        "esté definido. La verificación del negocio es lo único que no se puede apurar.", NORMAL))

    # ---------- 4. Falta técnicamente ----------
    c.append(parrafo("4. Qué falta técnicamente (y qué no)", H1))
    c.append(tabla([
        ["Parte", "Estado"],
        ["Recepción de mensajes, filtro de autorizados, números argentinos, duplicados", "Listo y probado"],
        ["Respuestas con IA, habilidades múltiples, memoria de conversación", "Listo y probado"],
        ["Audios: transcripción con hablantes, resumen y acta en Word", "Listo y probado"],
        ["Tareas de la reunión con link al calendario", "Listo y probado"],
        ["PDFs (también escaneados) e imágenes", "Listo y probado"],
        ["Registro de uso, costo y tope diario por persona", "Listo y probado"],
        ["Confirmación antes de enviar algo a otra persona", "Listo"],
        ["Acta en Word con el logo de la consultora", "Listo y probado"],
        ["Reuniones largas en bloques paralelos", "Listo y probado"],
        ["Docker, 336 pruebas automáticas, documentación", "Listo"],
        ["<b>Verificación de firma del webhook</b>", "Programado y probado, <b>falta activarlo</b>: necesita una clave de Meta"],
        ["<b>Avisar cuando WhatsApp no entrega un mensaje</b>", "Sin programar: hoy el bot no se entera"],
        ["Plantilla de Meta para escribir a quien no habló con el bot en 24 h", "Trámite con Meta, sin hacer"],
        ["Audios de más de 25 MB", "Falta un paso: ya se parten, pero se rechazan antes de partirlos"],
        ["Lista de autorizados en una planilla de Google", "Sin programar (hoy es un archivo de texto)"],
        ["Crear el evento en el calendario solo, sin tocar el link", "Sin programar: necesita una cuenta de servicio de Google"],
    ], [9.5 * cm, 6.5 * cm]))
    c.append(parrafo(
        "Nada de lo que falta impide usar el bot hoy. Antes de abrirlo a las 9 personas yo haría dos "
        "cosas: <b>activar la verificación de firma</b> (sin eso, cualquiera que adivine la dirección "
        "del webhook puede hacerle gastar consultas) y <b>que avise cuando WhatsApp no entrega un "
        "mensaje</b>, porque hoy esos fallos pasan en silencio.", NORMAL))

    # ---------- 5. Riesgos ----------
    c.append(parrafo("5. Riesgos", H1))
    c.append(tabla([
        ["Riesgo", "Qué lo evita"],
        ["El bot se cae y nadie se entera", "VPS con reinicio automático y un responsable con nombre"],
        ["Se dispara el gasto", "Tope diario por persona, límite de gasto en OpenAI y el comando <font face='Courier'>/uso</font>"],
        ["Alguien manda datos de un cliente sin pensarlo", "Decisión 4 por escrito y los 20 minutos de capacitación"],
        ["Se pierde el acceso a una cuenta", "Dos administradores por cuenta, y el .env en el gestor de contraseñas de la empresa"],
        ["La IA se equivoca y alguien lo toma por cierto", "Las respuestas con fuentes traen los links; las actas y las fotos se revisan. Está dicho en la guía de uso"],
        ["Queda todo a nombre personal “por ahora”", "Es el riesgo más probable de todos: “por ahora” dura años"],
    ], [6 * cm, 10 * cm]))

    # ---------- 6. Repositorio ----------
    c.append(parrafo("6. El repositorio en GitHub", H1))
    c.append(parrafo(
        "El código se va a subir a GitHub. Antes conviene decidir una cosa y revisar otra.", NORMAL))
    c.append(parrafo("Privado o público", H2))
    c.append(parrafo(
        "Para una herramienta interna de una consultora, lo razonable es <b>privado</b>, con acceso "
        "para quien lo necesite. Se puede mostrar igual en una defensa o a un cliente invitando a esa "
        "persona. Si se quiere público como muestra de trabajo, antes hay que sacar los datos propios "
        "de la consultora y de sus clientes de los textos de ejemplo.", NORMAL))
    c.append(parrafo("Lo que nunca se sube (ya está configurado así)", H2))
    c.extend(vinetas([
        "El archivo <font face='Courier'>.env</font>, con todas las claves.",
        "La lista real de números autorizados.",
        "El registro de uso y la memoria de conversaciones.",
    ]))
    c.append(parrafo(
        "Se revisó el historial completo del repositorio: <b>nunca se subió una clave</b>. "
        "Sí aparece un número de teléfono personal como ejemplo en la documentación y en algunos "
        "comentarios del código: conviene reemplazarlo por uno inventado antes de publicarlo.", NORMAL))

    # ---------- 7. Checklist ----------
    # Va entera en la misma página (KeepTogether): si se corta, el cierre queda
    # solo en una hoja aparte.
    cierre = []
    cierre.append(parrafo("7. Para cerrar la entrega", H1))
    cierre.append(parrafo("La entrega está completa cuando estas cinco preguntas tienen respuesta escrita:", NORMAL))
    cierre.extend(casillas([
        "Qué hace el asistente y qué <b>no</b> hace.",
        "Cuánto cuesta por mes y quién lo paga.",
        "Cómo se levanta, cómo se apaga y dónde corre.",
        "Cómo se agrega una persona y cómo se agrega una habilidad, sin programar.",
        "A quién se llama si se cae.",
    ]))
    cierre.append(Spacer(1, 0.3 * cm))
    cierre.append(parrafo(
        "Las cinco ya están contestadas en la documentación del proyecto: la guía de uso para las 9 "
        "personas, la guía para levantarlo desde cero, los comandos del día a día y el registro de "
        "decisiones. Lo que falta es que alguien de la consultora las tenga y sepa que las tiene.",
        NORMAL))
    cierre.append(Spacer(1, 0.5 * cm))
    cierre.append(parrafo(
        "<b>El siguiente paso es una reunión de una hora con las seis decisiones de la sección 2.</b> "
        "Todo lo demás sale de ahí.", RECUADRO))
    c.append(KeepTogether(cierre))
    return c


def main():
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    documento = SimpleDocTemplate(
        str(SALIDA), pagesize=A4,
        leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2 * cm, bottomMargin=2 * cm,
        title="Migración del asistente de WhatsApp a la consultora",
        author="Gustavo Garcia", subject="Plan de migración y puesta en producción",
    )
    documento.build(contenido(), onFirstPage=pie, onLaterPages=pie)
    print(f"Listo: {SALIDA} ({SALIDA.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
