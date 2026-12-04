"""
Arma el PDF "Guía completa para armar el asistente desde cero".

    .venv\\Scripts\\python.exe scripts/armar_guia_desde_cero.py

Genera docs/Guia-completa-desde-cero.pdf. Está pensada para gente que no programa:
qué hace falta, cómo se configura Meta y OpenAI, dónde hacerlo correr y cuánto cuesta.
El contenido está acá adentro, así se puede actualizar y volver a generar el PDF.

Necesita reportlab (no es dependencia del bot):
    .venv\\Scripts\\python.exe -m pip install reportlab
"""
from pathlib import Path

from reportlab.graphics.shapes import Drawing, Line, Polygon, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    HRFlowable, KeepTogether, PageBreak, Paragraph, Preformatted, SimpleDocTemplate, Spacer, Table,
    TableStyle,
)
from reportlab.platypus.tableofcontents import TableOfContents

SALIDA = Path("docs/Guia-completa-desde-cero.pdf")
FECHA = "4 de diciembre de 2026"

# ---------- Letras ----------
# Arial (de Windows) tiene tildes, flechas y casillas. Si no está, se usa Helvetica.
FUENTES = Path("C:/Windows/Fonts")
if (FUENTES / "arial.ttf").exists():
    pdfmetrics.registerFont(TTFont("Texto", str(FUENTES / "arial.ttf")))
    pdfmetrics.registerFont(TTFont("Texto-Negrita", str(FUENTES / "arialbd.ttf")))
    pdfmetrics.registerFont(TTFont("Texto-Italica", str(FUENTES / "ariali.ttf")))
    pdfmetrics.registerFont(TTFont("Texto-NegritaItalica", str(FUENTES / "arialbi.ttf")))
    pdfmetrics.registerFontFamily("Texto", normal="Texto", bold="Texto-Negrita",
                                  italic="Texto-Italica", boldItalic="Texto-NegritaItalica")
    pdfmetrics.registerFont(TTFont("Mono", str(FUENTES / "consola.ttf")))
    TEXTO, NEGRITA, MONO = "Texto", "Texto-Negrita", "Mono"
    # Arial no tiene la casilla vacía (sale un cuadrado negro): se usa Segoe UI Symbol.
    SIMBOLOS = "Simbolos" if (FUENTES / "seguisym.ttf").exists() else TEXTO
    if SIMBOLOS == "Simbolos":
        pdfmetrics.registerFont(TTFont("Simbolos", str(FUENTES / "seguisym.ttf")))
else:
    TEXTO, NEGRITA, MONO = "Helvetica", "Helvetica-Bold", "Courier"
    SIMBOLOS = TEXTO

ESTRELLA = f'<font face="{SIMBOLOS}" color="#C9A227">★</font>'

AZUL = colors.HexColor("#1F3864")
AZUL_CLARO = colors.HexColor("#DCE6F2")
GRIS = colors.HexColor("#6B6B6B")
GRIS_CLARO = colors.HexColor("#F2F2F2")
VERDE_CLARO = colors.HexColor("#E8F5E9")
AMARILLO_CLARO = colors.HexColor("#FFF8E1")
ROJO_CLARO = colors.HexColor("#FDECEA")

NORMAL = ParagraphStyle("cuerpo", fontName=TEXTO, fontSize=10, leading=14.5, alignment=TA_JUSTIFY,
                        spaceAfter=6)
CHICO = ParagraphStyle("chico", parent=NORMAL, fontSize=8.5, leading=11.5, textColor=GRIS)
CELDA = ParagraphStyle("celda", fontName=TEXTO, fontSize=8.5, leading=11.2)
CELDA_TITULO = ParagraphStyle("celda_titulo", parent=CELDA, textColor=colors.white, fontName=NEGRITA)
TITULO = ParagraphStyle("titulo", fontName=NEGRITA, fontSize=24, leading=29, textColor=AZUL,
                        alignment=TA_CENTER, spaceAfter=10)
SUBTITULO = ParagraphStyle("subtitulo", fontName=TEXTO, fontSize=12.5, leading=17, textColor=GRIS,
                           alignment=TA_CENTER, spaceAfter=18)
H1 = ParagraphStyle("h1", fontName=NEGRITA, fontSize=16, leading=20, textColor=AZUL, spaceBefore=4,
                    spaceAfter=10)
H2 = ParagraphStyle("h2", fontName=NEGRITA, fontSize=12, leading=16, textColor=AZUL, spaceBefore=12,
                    spaceAfter=5, keepWithNext=1)
H3 = ParagraphStyle("h3", fontName=NEGRITA, fontSize=10.5, leading=14, spaceBefore=8, spaceAfter=3,
                    keepWithNext=1)
ITEM = ParagraphStyle("item", parent=NORMAL, leftIndent=16, bulletIndent=5, spaceAfter=3, alignment=TA_LEFT)
CASILLA = ParagraphStyle("casilla", parent=ITEM, bulletFontName=SIMBOLOS, bulletFontSize=11)
PASO = ParagraphStyle("paso", parent=NORMAL, leftIndent=20, bulletIndent=2, spaceAfter=4, alignment=TA_LEFT)
RECUADRO_TEXTO = ParagraphStyle("recuadro", parent=NORMAL, spaceAfter=0)
CODIGO = ParagraphStyle("codigo", fontName=MONO, fontSize=8.5, leading=11)
INDICE_1 = ParagraphStyle("indice1", fontName=TEXTO, fontSize=10.5, leading=16, leftIndent=0)
INDICE_2 = ParagraphStyle("indice2", fontName=TEXTO, fontSize=9.5, leading=13, leftIndent=18,
                          textColor=GRIS)


# ---------- Piezas ----------

class Seccion(Paragraph):
    """Un título que además entra en el índice y en los marcadores del PDF."""
    contador = 0

    def __init__(self, texto, estilo=H1, nivel=0):
        super().__init__(texto, estilo)
        Seccion.contador += 1
        self.clave = f"seccion{Seccion.contador}"
        self.nivel = nivel
        self.texto_plano = texto

    def draw(self):
        super().draw()
        self.canv.bookmarkPage(self.clave)
        self.canv.addOutlineEntry(self.texto_plano, self.clave, level=self.nivel, closed=self.nivel > 0)


class Documento(SimpleDocTemplate):
    def afterFlowable(self, flowable):
        if isinstance(flowable, Seccion):
            self.notify("TOCEntry", (flowable.nivel, flowable.texto_plano, self.page, flowable.clave))


def p(texto, estilo=NORMAL):
    return Paragraph(texto, estilo)


def h1(texto):
    return Seccion(texto, H1, 0)


def h2(texto):
    return Seccion(texto, H2, 1)


def vinetas(items):
    return [Paragraph(t, ITEM, bulletText="•") for t in items]


def pasos(items, desde=1):
    return [Paragraph(t, PASO, bulletText=f"{n}.") for n, t in enumerate(items, start=desde)]


def casillas(items):
    return [Paragraph(t, CASILLA, bulletText="☐") for t in items]


def recuadro(texto, fondo=GRIS_CLARO):
    t = Table([[Paragraph(texto, RECUADRO_TEXTO)]], colWidths=[17 * cm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), fondo),
        ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    t.spaceBefore, t.spaceAfter = 4, 8
    return t


def en_corto(texto):
    return recuadro(f"<b>En corto:</b> {texto}", AZUL_CLARO)


def ojo(texto):
    return recuadro(f"<b>Atención:</b> {texto}", AMARILLO_CLARO)


def codigo(texto):
    t = Table([[Preformatted(texto.strip("\n"), CODIGO)]], colWidths=[17 * cm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F5F5F5")),
        ("BOX", (0, 0), (-1, -1), 0.4, colors.HexColor("#D0D0D0")),
        ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    t.spaceAfter = 6
    return t


def tabla(filas, anchos, encabezado=True, resaltar=None):
    """anchos en cm. resaltar: números de fila (contando el encabezado) a pintar de verde."""
    datos = [[Paragraph(c, CELDA_TITULO if (encabezado and f == 0) else CELDA) for c in fila]
             for f, fila in enumerate(filas)]
    t = Table(datos, colWidths=[a * cm for a in anchos], repeatRows=1 if encabezado else 0)
    estilo = [
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#BFBFBF")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
    ]
    if encabezado:
        estilo += [("BACKGROUND", (0, 0), (-1, 0), AZUL),
                   ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F7F8FA")])]
    for fila in resaltar or []:
        estilo.append(("BACKGROUND", (0, fila), (-1, fila), VERDE_CLARO))
    t.setStyle(TableStyle(estilo))
    return t


def espacio(alto=0.3):
    return Spacer(1, alto * cm)


def diagrama_flujo():
    """Persona -> Meta -> dirección pública -> bot -> OpenAI, con flechas de ida y vuelta."""
    ancho, alto = 17 * cm, 3.3 * cm
    d = Drawing(ancho, alto)
    cajas = [
        ("Persona del", "equipo", "(su WhatsApp)"),
        ("Meta", "WhatsApp", "Cloud API"),
        ("Dirección", "pública https", "(túnel o dominio)"),
        ("El bot", "(PC de oficina", "o VPS, en Docker)"),
        ("OpenAI", "(IA, búsqueda", "web y audios)"),
    ]
    caja_ancho, separacion = 2.75 * cm, (ancho - 5 * 2.75 * cm) / 4
    caja_alto, y = 2.2 * cm, 0.6 * cm
    for i, lineas in enumerate(cajas):
        x = i * (caja_ancho + separacion)
        fondo = AZUL if i == 3 else AZUL_CLARO
        letra = colors.white if i == 3 else AZUL
        d.add(Rect(x, y, caja_ancho, caja_alto, rx=6, ry=6, fillColor=fondo, strokeColor=AZUL,
                   strokeWidth=0.8))
        for n, linea in enumerate(lineas):
            d.add(String(x + caja_ancho / 2, y + caja_alto - 0.62 * cm - n * 0.48 * cm, linea,
                         fontName=NEGRITA if n == 0 else TEXTO, fontSize=10 if n == 0 else 8,
                         fillColor=letra, textAnchor="middle"))
        if i < 4:
            x1, x2 = x + caja_ancho + 3, x + caja_ancho + separacion - 3
            for ym, hacia_derecha in ((y + caja_alto * 0.62, True), (y + caja_alto * 0.38, False)):
                d.add(Line(x1, ym, x2, ym, strokeColor=GRIS, strokeWidth=1.1))
                punta = x2 if hacia_derecha else x1
                sentido = -1 if hacia_derecha else 1
                d.add(Polygon([punta, ym, punta + sentido * 5, ym + 2.8, punta + sentido * 5, ym - 2.8],
                              fillColor=GRIS, strokeColor=GRIS))
    d.add(String(ancho / 2, 0.1 * cm, "Arriba: el mensaje que llega.   Abajo: la respuesta que vuelve.",
                 fontName=TEXTO, fontSize=8, fillColor=GRIS, textAnchor="middle"))
    return d


def pie(canvas, documento):
    canvas.saveState()
    canvas.setFont(TEXTO, 7.5)
    canvas.setFillColor(GRIS)
    canvas.drawString(2 * cm, 1.2 * cm, "Asistente de WhatsApp de DuE Consultora — Guía completa desde cero")
    canvas.drawRightString(19 * cm, 1.2 * cm, f"Página {canvas.getPageNumber()}")
    canvas.restoreState()


# ---------- Contenido ----------

def portada():
    c = [espacio(2.2)]
    c.append(p("Asistente de WhatsApp<br/>de DuE Consultora", TITULO))
    c.append(p("Guía completa para armarlo desde cero: qué hace falta, cómo se configura Meta y "
               "OpenAI, dónde hacerlo correr siempre y cuánto cuesta", SUBTITULO))
    c.append(HRFlowable(width="100%", color=AZUL, thickness=1.2, spaceAfter=14))
    c.append(tabla([
        ["Documento", "Guía de puesta en marcha, con las opciones de cada paso y una recomendación"],
        ["Para quién", "Las personas de la consultora que tienen que decidir y pagar, aunque no sepan "
                       "programar, y quien se encargue de la parte técnica"],
        ["Autor", "Gustavo Garcia — práctica profesionalizante, Tecnicatura en Desarrollo de Software"],
        ["Fecha", FECHA],
        ["Estado del bot", "Terminado y probado con un número real: 399 pruebas automáticas"],
    ], [3.5, 13.5], encabezado=False))
    c.append(espacio(0.8))
    c.append(p("Cómo leer esta guía", H2))
    c.append(tabla([
        ["Si sos…", "Leé", "Para"],
        ["Quien decide y paga", "1, 2, 7, 8 y 11", "Entender qué es, qué hace falta, cuánto sale y qué se puede sumar"],
        ["Quien administra las cuentas", "3 y 4", "Crear las cuentas de Meta y OpenAI a nombre de la consultora"],
        ["Quien lo instala y lo mantiene", "Todo, sobre todo 5, 6 y 9", "Dejarlo corriendo y saber qué hacer si falla"],
    ], [5, 4, 8]))
    c.append(espacio(0.4))
    c.extend(vinetas([
        "Cada sección empieza con un recuadro <b>“En corto”</b> que resume lo importante.",
        "Las palabras técnicas están explicadas en la sección <b>0. Palabras que vas a ver</b>.",
        "Los recuadros amarillos son <b>avisos</b>: cosas que ya fallaron o que cuestan plata.",
    ]))
    c.append(espacio(0.3))
    c.append(recuadro(
        "<b>Sobre los precios:</b> se relevaron el " + FECHA + ", en su mayoría de fuentes "
        "secundarias (sitios que comparan precios). Los servicios cambian sus tarifas seguido: "
        "<b>confirmalos en la página oficial de cada uno antes de pagar</b>. Las fuentes están al final."))
    c.append(PageBreak())
    return c


def indice():
    toc = TableOfContents()
    toc.levelStyles = [INDICE_1, INDICE_2]
    toc.dotsMinLevel = 0
    return [p("Índice", H1), toc, PageBreak()]


def glosario():
    c = [h1("0. Palabras que vas a ver")]
    c.append(p("No hace falta aprenderlas de memoria: volvé a esta tabla cuando aparezca una que no conozcas."))
    c.append(tabla([
        ["Palabra", "Qué quiere decir"],
        ["<b>Bot</b> o <b>asistente</b>", "El programa que contesta por WhatsApp. No es una persona ni un celular: "
                                          "es software que corre en una computadora."],
        ["<b>Meta</b>", "La empresa dueña de WhatsApp, Facebook e Instagram. Es la que conecta el número con el bot."],
        ["<b>WhatsApp Cloud API</b>", "La versión de WhatsApp para programas. El bot la usa para recibir y mandar "
                                      "mensajes. Es distinta de la app del celular."],
        ["<b>Portfolio comercial</b> (antes Business Manager)", "La “carpeta” de la empresa dentro de Meta: ahí están "
                                                                "sus cuentas, sus personas con acceso y sus permisos."],
        ["<b>Cuenta de WhatsApp Business</b> (WABA)", "La cuenta, dentro del portfolio, que tiene los números de "
                                                       "WhatsApp y el medio de pago."],
        ["<b>App de Meta</b>", "Un registro en el sitio para desarrolladores de Meta que autoriza a un programa "
                               "(el bot) a usar WhatsApp."],
        ["<b>Token</b>", "Una contraseña larga que usa el bot para hablar con Meta. Quien la tiene puede mandar "
                         "mensajes en nombre del número. <b>Nunca se comparte.</b>"],
        ["<b>Clave de API</b> (API key)", "Lo mismo, pero para OpenAI: con ella se gasta el saldo de la cuenta. "
                                          "<b>Nunca se comparte.</b>"],
        ["<b>Webhook</b>", "La dirección de internet donde Meta “toca el timbre” cada vez que alguien le escribe "
                           "al bot. Tiene que empezar con https."],
        ["<b>Servidor</b>", "La computadora donde corre el bot. Tiene que estar prendida y conectada siempre."],
        ["<b>VPS</b>", "Un servidor alquilado en un centro de datos. Se paga por mes y se maneja por internet."],
        ["<b>Docker</b>", "Un programa que empaqueta el bot con todo lo que necesita, para que funcione igual en "
                          "cualquier computadora. Se instala una vez."],
        ["<b>Túnel</b> (ngrok, Cloudflare Tunnel)", "Un servicio que le da una dirección pública a una PC que no "
                                                    "la tiene, sin tocar el router de la oficina."],
        ["<b>Dominio</b>", "Un nombre de internet propio, como bot.ejemplo.com. Se paga por año."],
        ["<b>.env</b>", "El archivo con las claves y la configuración del bot. Vive solo en el servidor."],
        ["<b>Modelo</b> (de IA)", "El “cerebro” de inteligencia artificial que se usa. Por ejemplo, GPT-6 Luna."],
        ["<b>Tokens</b> (de IA)", "La unidad con la que se mide y se cobra la IA: pedacitos de palabras. "
                                  "1.000 tokens son unas 700 palabras en castellano. No confundir con el token de Meta."],
        ["<b>Repositorio</b> (GitHub)", "Donde está guardado el código del bot, con todo su historial de cambios."],
        ["<b>Logs</b>", "El registro, renglón por renglón, de lo que va haciendo el bot. Sirve para ver qué falló."],
        ["<b>Skill</b>", "Una “habilidad” del bot: un archivo de instrucciones para un tipo de tarea "
                         "(perfil de empresa, competencia, resumen de reunión…). Se editan sin programar."],
    ], [4.6, 12.4]))
    c.append(PageBreak())
    return c


def seccion_1():
    c = [h1("1. Qué es el asistente y cómo funciona")]
    c.append(en_corto(
        "es un programa que contesta por WhatsApp a las personas del equipo. Para funcionar necesita "
        "cuatro piezas: un número conectado a Meta, una cuenta de OpenAI con saldo, una computadora "
        "prendida siempre y el código del bot."))
    c.append(p("Qué hace hoy", H2))
    c.append(tabla([
        ["Le mandás…", "Y el bot…"],
        ["Una pregunta o un pedido", "Responde con IA. Elige solo la “skill” adecuada (perfil de empresa, "
                                     "competencia, plan de campaña, textos, contenido) o la usás con un comando."],
        ["Un audio de una reunión", "Lo transcribe separando quién habla, corrige los nombres propios, y "
                                    "devuelve el resumen, las tareas con su link para agendarlas y el <b>acta en Word</b>."],
        ["Un PDF o una foto", "Lo lee (incluso escaneado) y responde citando la página o lo que se ve."],
        ["<b>/planilla</b> objetivos del trimestre…", "Arma un <b>Excel</b> con formato y lo manda como archivo."],
        ["<b>/nombres</b> A=Laura, B=Martín", "Rehace el acta del último audio con los nombres reales."],
        ["<b>/mandar</b> Laura", "Le reenvía la última respuesta a otra persona del equipo, <b>después de "
                                 "pedir confirmación</b>."],
        ["<b>/uso</b>", "Muestra cuántas consultas y cuánto se gastó hoy."],
        ["<b>/ayuda</b>", "Lista todos los comandos."],
    ], [5.2, 11.8]))
    c.append(p("Cómo viaja un mensaje", H2))
    c.append(diagrama_flujo())
    c.append(espacio(0.2))
    c.extend(pasos([
        "Laura le manda un audio al número del bot desde su WhatsApp.",
        "<b>Meta</b> lo recibe y “toca el timbre” en la dirección pública del bot (el webhook).",
        "Esa dirección lleva el aviso hasta la computadora donde corre <b>el bot</b>.",
        "El bot revisa que el número de Laura esté en la lista de autorizados. Si no está, no hace nada.",
        "Descarga el audio desde Meta y se lo manda a <b>OpenAI</b> para transcribirlo y resumirlo.",
        "Arma el acta y la respuesta, y se las manda a Laura a través de Meta.",
    ]))
    c.append(p("Lo que el bot <b>no</b> hace", H2))
    c.extend(vinetas([
        "No responde a números que no estén en la lista de autorizados.",
        "No le escribe a nadie por su cuenta: para reenviar algo pide confirmación.",
        "No guarda los audios: solo el texto, unas horas, en memoria.",
        "No necesita un celular prendido: el número vive en Meta, no en un teléfono.",
    ]))
    c.append(p("Las cuatro piezas", H2))
    c.append(tabla([
        ["Pieza", "Qué es", "Dónde se explica"],
        ["1. El número", "Una línea telefónica conectada a WhatsApp Cloud API, en una cuenta de Meta de la consultora",
         "Sección 3"],
        ["2. La IA", "Una cuenta de OpenAI con saldo y una clave para que el bot la use", "Sección 4"],
        ["3. El servidor", "Una computadora prendida siempre, con una dirección pública https", "Sección 5"],
        ["4. El código", "El bot en sí, guardado en GitHub. Se instala con Docker", "Sección 6"],
    ], [3, 10.5, 3.5]))
    c.append(PageBreak())
    return c


def seccion_2():
    c = [h1("2. Requisitos: todo lo que hace falta antes de empezar")]
    c.append(en_corto(
        "conseguí primero estas cosas. Casi todas son administrativas, no técnicas, y conviene que "
        "estén <b>a nombre de la consultora</b>, no de una persona: si esa persona se va, el bot se queda."))
    c.append(p("Cuentas, datos y personas", H2))
    c.append(tabla([
        ["Qué", "Para qué", "Quién lo consigue", "Costo"],
        ["Un correo de la consultora (por ejemplo, sistemas@…)", "Abrir las cuentas de Meta, OpenAI y el servidor "
         "a nombre de la empresa", "Administración", "0"],
        ["Cuenta personal de Facebook de quien administre, con <b>verificación en dos pasos por app</b>",
         "Meta exige que una persona real sea administradora", "Responsable de cuentas", "0"],
        ["Datos de la empresa: razón social, CUIT, domicilio, teléfono, sitio web",
         "Crear el portfolio en Meta y verificar el negocio", "Administración", "0"],
        ["Una <b>línea telefónica nueva</b> (chip) que no tenga WhatsApp instalado",
         "Será el número del bot", "Administración", "Chip + unos 3 USD/mes de saldo"],
        ["Una <b>tarjeta de crédito</b> de la empresa", "Pagarle a Meta por los mensajes y cargar saldo en OpenAI",
         "Administración", "Según uso (sección 7)"],
        ["Una computadora para el bot (PC de la oficina o VPS)", "Que el bot esté prendido siempre",
         "Decisión (sección 5)", "0 a 7 USD/mes"],
        ["Acceso al repositorio en GitHub", "Bajar el código del bot", "Responsable técnico", "0"],
        ["Una <b>persona técnica responsable</b>", "Instalarlo y mantenerlo: 1 o 2 horas por mes",
         "Decisión", "Tiempo"],
        ["La lista de personas autorizadas, con su número", "Solo ellas pueden usar el bot", "Coordinación", "0"],
        ["La <b>ficha de la consultora</b> y el <b>glosario</b>", "Que el bot conozca los servicios, los "
         "clientes y cómo se escriben sus nombres", "El equipo", "0"],
    ], [5.2, 5.3, 3.3, 3.2]))
    c.append(p("La computadora donde corre el bot", H2))
    c.append(p("El bot es liviano: no necesita una computadora potente, sino una que <b>no se apague</b>."))
    c.append(tabla([
        ["", "Mínimo", "Recomendado"],
        ["Sistema", "Windows 10/11 de 64 bits, o Linux (Ubuntu 22.04 o 24.04)", "Linux en un VPS, o Windows 11 en una PC dedicada"],
        ["Memoria (RAM)", "2 GB libres para el bot (en Windows, Docker Desktop usa bastante más)", "4 GB en Windows; 2 GB en un VPS con Linux"],
        ["Procesador", "1 núcleo", "2 núcleos (los audios largos se procesan en paralelo)"],
        ["Disco", "10 GB libres", "20 GB"],
        ["Internet", "Estable. El audio se sube a OpenAI: un audio de 30 minutos son unos 15 MB",
         "10 Mbps o más, con IP o conexión que no se corte"],
        ["Otros", "Prendida las 24 horas, sin suspensión", "Con UPS (batería) si se usa la PC de la oficina"],
    ], [3, 7, 7]))
    c.append(p("En Windows, Docker Desktop necesita la <b>virtualización activada</b> en la BIOS (casi todas las "
               "PC modernas la traen activada) y el componente WSL 2, que el instalador agrega solo. Docker "
               "Desktop es gratuito para empresas chicas (menos de 250 empleados y menos de 10 millones de "
               "dólares de facturación anual).", CHICO))
    c.append(p("Decisiones que hay que tomar", H2))
    c.append(tabla([
        ["Decisión", "Opciones", "Recomendación", "Sección"],
        ["¿Qué número usa el bot?", "Línea nueva / el número que ya usan / un proveedor", "Línea nueva solo para el bot", "3"],
        ["¿Qué IA usa?", "OpenAI / Gemini / otras", "OpenAI (es la que está probada, y la única que transcribe los audios)", "4"],
        ["¿Dónde corre?", "PC de la oficina / VPS / otras", "VPS; PC de la oficina si no se quiere pagar", "5"],
        ["¿Cuánto se puede gastar?", "Tope por persona por día y límite mensual en OpenAI", "Empezar con un tope y revisarlo al mes", "7"],
        ["¿Quién lo mantiene?", "Una persona de la consultora o alguien externo", "Una persona con nombre y un reemplazo", "8"],
        ["¿Quiénes lo usan?", "Lista de números", "Las 9 personas del equipo", "6"],
    ], [3.6, 5.0, 6.5, 1.9]))
    c.append(PageBreak())
    return c


def seccion_3():
    c = [h1("3. Meta: el número de WhatsApp")]
    c.append(en_corto(
        "se crea un portfolio de Meta a nombre de la consultora, una app para desarrolladores, se conecta "
        "una línea nueva, se carga una tarjeta y se genera un token permanente. Lleva una tarde, más los "
        "días que tarde Meta en aprobar el nombre y verificar la empresa."))
    c.append(p("3.1 Cómo está organizado Meta", H2))
    c.append(p("Meta tiene varias capas, una dentro de otra. Conviene entenderlas antes de empezar, porque los "
               "menús nombran cada una:"))
    c.append(tabla([
        ["Capa", "Qué tiene adentro", "Dónde se ve"],
        ["Portfolio comercial de la consultora", "Las personas con acceso, la cuenta de WhatsApp, la app, los "
         "“usuarios del sistema” y la verificación del negocio", "business.facebook.com"],
        ["→ Cuenta de WhatsApp Business (WABA)", "Los números, el medio de pago, las plantillas de mensajes",
         "WhatsApp Manager"],
        ["→ → El número del bot", "Nombre visible (“DuE Consultora”), calidad del número, PIN", "WhatsApp Manager"],
        ["App para desarrolladores", "La conexión con el bot: la dirección del webhook y los permisos",
         "developers.facebook.com"],
        ["Usuario del sistema", "Un “usuario robot” del portfolio que genera el token permanente que usa el bot",
         "Configuración del negocio → Usuarios"],
    ], [5.5, 7.7, 3.8]))
    c.append(p("3.2 Opciones para el número", H2))
    c.append(p("<b>Meta no da números</b>: la línea la consigue la consultora y después se conecta."))
    c.append(tabla([
        ["Opción", "Qué es", "A favor", "En contra", "Costo"],
        ["<b>A. Línea nueva solo para el bot</b> (recomendada)", "Un chip prepago o un fijo, sin WhatsApp, "
         "conectado directo desde el panel de Meta", "Simple, sin intermediarios. Es lo que ya se probó",
         "Ese número no se puede usar desde la app del celular", "El chip y su saldo"],
        ["B. Coexistencia", "El número que la consultora ya usa en WhatsApp Business sigue en el celular y además "
         "se conecta al bot", "El equipo escribe al número que ya conoce", "Más complejo, suele requerir un "
         "proveedor; se desvinculan los dispositivos (WhatsApp Web) y hay funciones que se pierden",
         "Lo que cobre el proveedor"],
        ["C. Proveedor (BSP): Twilio, 360dialog, Infobip…", "Una empresa intermediaria que da el acceso a "
         "WhatsApp con soporte", "Soporte, paneles, trámites más guiados", "Cobra un recargo por mes o por "
         "mensaje, y <b>hay que adaptar el código</b> a su sistema", "Recargo del proveedor"],
        ["D. Número de prueba de Meta", "Un número que Meta regala al crear la app", "Gratis e inmediato",
         "Solo puede escribirle a 5 personas y su token vence a las 24 h: <b>sirve solo para probar</b>", "0"],
    ], [3.4, 3.6, 3.3, 4.4, 2.3], resaltar=[1]))
    c.append(p("3.3 Paso a paso", H2))
    c.append(ojo("Meta cambia los nombres y el lugar de sus menús seguido. Si algo no está donde dice, buscá "
                 "la palabra clave en la página (por ejemplo, “Usuarios del sistema”)."))
    c.append(p("A. Antes de empezar", H3))
    c.extend(casillas([
        "La cuenta de Facebook de quien administra, con verificación en dos pasos por <b>app de autenticación</b> "
        "(no por SMS) y su celular cargado con el formato correcto (ver 3.6).",
        "El correo, los datos de la empresa, el chip nuevo y la tarjeta (sección 2).",
    ]))
    c.append(p("B. Crear el portfolio comercial", H3))
    c.extend(pasos([
        "Entrar a <b>business.facebook.com</b> con la cuenta de Facebook y elegir <b>Crear un portfolio</b>.",
        "Nombre: el de la consultora. Correo: el de la empresa.",
        "<b>Confirmar el correo</b> con el mail que manda Meta. Sin esto, después no deja generar el token permanente.",
        "Agregar a una segunda persona como administradora, para que el acceso no dependa de una sola.",
    ]))
    c.append(p("C. Crear la app para desarrolladores", H3))
    c.extend(pasos([
        "Entrar a <b>developers.facebook.com</b> → <b>Mis apps</b> → <b>Crear app</b>.",
        "Elegir el caso de uso de WhatsApp (“Conectarte con clientes por WhatsApp” o tipo <b>Negocios</b>) y "
        "vincularla al portfolio de la consultora.",
        "En la app aparece el producto <b>WhatsApp</b>. Meta crea sola una cuenta de WhatsApp Business y un "
        "número de prueba.",
        "<i>Opcional:</i> probar el bot con el número de prueba antes de conectar el real (hasta 5 destinatarios).",
    ], desde=5))
    c.append(p("D. Conectar el número real", H3))
    c.extend(pasos([
        "En la app: <b>WhatsApp</b> → <b>Configuración de la API</b> → <b>Agregar número de teléfono</b>.",
        "Cargar el <b>nombre visible</b> (por ejemplo, “DuE Consultora”). Tiene que coincidir con el negocio: "
        "Meta lo revisa y puede tardar unos días.",
        "Verificar el número con el código que llega por <b>SMS o llamada</b> al chip.",
        "Si pide un <b>PIN de 6 dígitos</b> (verificación en dos pasos del número), elegirlo y <b>guardarlo</b> "
        "en un lugar seguro: Meta lo vuelve a pedir si hay que reconectar el número.",
        "Anotar el <b>Identificador del número de teléfono</b> (Phone number ID). No es el número: es un código "
        "largo que va en el .env.",
    ], desde=9))
    c.append(p("E. Cargar el medio de pago", H3))
    c.extend(pasos([
        "En <b>WhatsApp Manager</b> → <b>Configuración de la cuenta</b> → <b>Métodos de pago</b>: agregar la "
        "tarjeta de crédito de la empresa.",
        "Meta no cobra por adelantado: cobra lo usado cuando la deuda llega a un tope o a fin de mes (sección 3.5).",
    ], desde=14))
    c.append(p("F. Generar el token permanente", H3))
    c.extend(pasos([
        "En <b>business.facebook.com</b> → <b>Configuración</b> → <b>Usuarios</b> → <b>Usuarios del sistema</b> "
        "→ <b>Agregar</b>. Nombre: por ejemplo “bot-whatsapp”. Rol: administrador.",
        "<b>Asignar activos</b>: la app y la cuenta de WhatsApp, con control total.",
        "<b>Generar token</b>: elegir la app, caducidad <b>Nunca</b>, y los permisos "
        "<b>whatsapp_business_messaging</b> y <b>whatsapp_business_management</b>.",
        "Copiar el token <b>directamente al .env</b> del servidor (sección 6). Meta lo muestra una sola vez.",
    ], desde=16))
    c.append(ojo("El token que aparece en la pantalla de “Configuración de la API” <b>vence a las 24 horas</b>. "
                 "Sirve para probar, no para dejar el bot andando. El que no vence es el del usuario del sistema."))
    c.append(p("G. Conectar el webhook (cuando el bot ya esté corriendo)", H3))
    c.extend(pasos([
        "En la app: <b>WhatsApp</b> → <b>Configuración</b> → <b>Webhook</b> → <b>Editar</b>.",
        "URL de devolución de llamada: la dirección pública del bot terminada en <b>/webhook/whatsapp</b>.",
        "Token de verificación: una palabra que inventás y que va igual en el .env (WHATSAPP_VERIFY_TOKEN).",
        "<b>Verificar y guardar</b>. Si falla, el bot no está prendido o la dirección está mal.",
        "En <b>Campos del webhook</b>, suscribirse a <b>messages</b>.",
        "Si los mensajes reales no llegan al bot, pasar la app a modo <b>Activo</b> (Live). Meta pide una URL "
        "con una política de privacidad: puede ser una página simple en el sitio de la consultora.",
    ], desde=20))
    c.append(p("H. Recomendado: verificar el negocio y activar la firma", H3))
    c.extend(pasos([
        "En el portfolio → <b>Centro de seguridad</b> → <b>Verificación del negocio</b>: se cargan CUIT, "
        "constancia de inscripción y el dominio o sitio web. Es gratis y tarda de días a semanas. Da más "
        "confianza, menos límites y protege el nombre visible.",
        "En la app → <b>Configuración</b> → <b>Básica</b>: copiar la <b>clave secreta de la app</b> (App Secret) "
        "al .env y activar la firma (sección 6.9). Así el bot rechaza mensajes que no vengan de Meta.",
    ], desde=26))
    c.append(p("3.4 Reglas de WhatsApp que hay que conocer", H2))
    c.append(tabla([
        ["Regla", "Qué significa para el bot"],
        ["<b>Ventana de 24 horas</b>", "El bot puede escribirle libremente a alguien que le escribió en las "
         "últimas 24 horas. Fuera de esa ventana, solo con <b>plantillas</b> aprobadas por Meta. Por eso hoy el "
         "bot solo contesta y el /mandar solo funciona con quien le habló hace poco."],
        ["<b>Plantillas</b>", "Mensajes con formato fijo que Meta aprueba de antemano (por ejemplo, un "
         "recordatorio). Hacen falta si el bot tiene que escribir primero (recordatorios, resumen semanal)."],
        ["<b>Calidad del número</b>", "Meta mide si la gente bloquea o denuncia el número. Con un uso interno "
         "no es un problema, pero no hay que usarlo para mandar publicidad."],
        ["<b>Política sobre IA (desde enero de 2026)</b>", "Meta prohíbe usar la API para ofrecer <b>chatbots de "
         "IA de uso general</b> (del estilo de ChatGPT para el público). Sigue permitida la IA que cumple "
         "funciones concretas de un negocio. Este bot es una herramienta interna de trabajo (actas, perfiles, "
         "planillas) para un grupo cerrado de personas, pero conviene mantenerlo así y leer los términos "
         "vigentes de Meta."],
        ["<b>Número de prueba</b>", "Solo 5 destinatarios. Para 9 personas hace falta el número real."],
    ], [4.2, 12.8]))
    c.append(p("3.5 Cuánto cobra Meta", H2))
    c.append(tabla([
        ["Concepto", "Precio (Argentina)", "Comentario"],
        ["Respuestas del bot (mensajes de servicio)", "<b>Las primeras 1.000 por mes son gratis</b> por número. "
         "Después, entre 0,026 y 0,035 USD cada una", "Desde el 1/10/2026 Meta cobra cada respuesta pasadas "
         "las 1.000. El rango es porque las fuentes no coinciden"],
        ["Plantillas de utilidad (recordatorios)", "~0,026 a 0,035 USD cada una", "Solo si el bot escribe primero"],
        ["Plantillas de marketing", "~0,06 a 0,09 USD cada una", "No se usan: el bot no hace publicidad"],
        ["Cuenta, número y app", "0", "No hay abono mensual"],
    ], [5, 5.5, 6.5]))
    c.append(p("Importante: cada mensaje que manda el bot cuenta. Un audio genera varios (aviso, resumen, "
               "tareas y el acta). La tabla oficial está en la documentación de Meta (“Pricing”).", CHICO))
    c.append(p("3.6 Problemas que ya pasaron (y cómo se resolvieron)", H2))
    c.append(tabla([
        ["Lo que pasó", "Por qué", "Cómo se resolvió"],
        ["El SMS de verificación de Meta no llegaba", "El celular estaba guardado en Facebook <b>sin el 9</b>",
         "Cargarlo como +54 9 261… y usar app de autenticación"],
        ["“Generar token” no dejaba avanzar", "Faltaba confirmar el correo del portfolio", "Confirmarlo desde el mail de Meta"],
        ["El bot dejó de responder al día siguiente", "Se usó el token del panel, que vence a las 24 h",
         "Token permanente de un usuario del sistema"],
        ["Error 131030 al mandar a un número argentino", "Meta espera el formato con 15 para algunos números",
         "Cargar los autorizados como +54 261 15 …; el bot prueba las variantes solo"],
        ["Meta aceptó un mensaje pero no llegó", "El fallo llega después como aviso de estado y hoy el bot no lo mira",
         "Pendiente: es la primera mejora de la sección 11"],
    ], [5, 5.5, 6.5]))
    c.append(PageBreak())
    return c


def seccion_4():
    c = [h1("4. OpenAI: la inteligencia artificial")]
    c.append(en_corto(
        "se abre una cuenta de OpenAI a nombre de la consultora, se carga saldo con tarjeta (se paga por "
        "adelantado), se pone un límite de gasto y se crea una clave para el bot. Una pregunta común cuesta "
        "menos de un décimo de centavo de dólar; lo que más pesa son las búsquedas web y los audios."))
    c.append(p("4.1 Qué usa el bot de OpenAI", H2))
    c.append(tabla([
        ["Para qué", "Modelo", "Precio aproximado"],
        ["Responder, resumir, armar planillas y actas", "<b>GPT-6 Luna</b> (gpt-6-luna)", "0,10 USD por millón de "
         "tokens que se le mandan y 0,50 USD por millón que responde"],
        ["Buscar en internet (perfiles, competencia)", "Herramienta de búsqueda web", "10 USD cada 1.000 búsquedas "
         "(1 centavo cada una), más el texto que lee"],
        ["Transcribir audios separando quién habla", "<b>gpt-4o-transcribe-diarize</b>", "~0,006 USD por minuto "
         "(0,36 USD la hora)"],
        ["Transcribir si falla el anterior", "gpt-transcribe", "Similar, sin separar quién habla"],
    ], [5.4, 4.6, 7]))
    c.append(p("4.2 Paso a paso para conseguir la clave", H2))
    c.extend(pasos([
        "Entrar a <b>platform.openai.com</b> y crear la cuenta con el <b>correo de la consultora</b>. Activar la "
        "verificación en dos pasos.",
        "Crear (o renombrar) la <b>organización</b> con el nombre de la consultora y un <b>proyecto</b>, por "
        "ejemplo “Asistente WhatsApp”.",
        "<b>Billing</b> (Facturación): cargar la tarjeta y comprar <b>crédito prepago</b>. Con 10 a 20 USD "
        "alcanza para empezar. Recomendado: <b>dejar apagada la recarga automática</b> al principio.",
        "<b>Limits</b> (Límites): poner un <b>presupuesto mensual</b> para el proyecto y una <b>alerta por mail</b> "
        "al llegar a un porcentaje.",
        "<b>API keys</b>: crear una clave secreta <b>dentro del proyecto</b>. OpenAI la muestra <b>una sola vez</b>: "
        "pegarla directamente en el .env del servidor (OPENAI_API_KEY).",
        "Si al usar un modelo aparece un error de acceso, puede que OpenAI pida <b>verificar la organización</b> "
        "(Settings → Organization): se hace con un documento y lleva minutos.",
        "Revisar el consumo cada tanto en <b>Usage</b> (Uso).",
    ]))
    c.append(ojo("La clave de OpenAI es como una tarjeta: quien la tiene gasta el saldo. Nunca se manda por "
                 "WhatsApp, mail ni chat. Si se filtra, se <b>revoca</b> en API keys y se crea otra."))
    c.append(p("4.3 Cuánto sale cada cosa", H2))
    c.append(tabla([
        ["Acción", "Qué consume", "Costo aproximado"],
        ["Una pregunta común (“escribime un copy para…”)", "~3.000 tokens de entrada y ~600 de salida", "<b>0,0006 USD</b> "
         "(menos de un décimo de centavo)"],
        ["Un perfil de empresa o un análisis de competencia", "1 a 3 búsquedas web y ~20.000 tokens", "<b>0,01 a 0,03 USD</b>"],
        ["Una planilla de Excel (/planilla)", "~2.000 tokens de entrada y ~1.500 de salida", "<b>0,001 USD</b>"],
        ["Una reunión de 30 minutos", "30 minutos de transcripción + resumen y tareas", "<b>~0,19 USD</b>"],
        ["Una reunión de 1 hora", "60 minutos de transcripción + resumen y tareas", "<b>~0,37 USD</b>"],
    ], [6, 6, 5]))
    c.append(p("4.4 Cómo controlar el gasto", H2))
    c.extend(vinetas([
        "<b>Saldo prepago sin recarga automática:</b> si se termina, el bot avisa “se agotó la cuota de la IA” "
        "y no se gasta un peso más.",
        "<b>Presupuesto y alertas</b> del proyecto en OpenAI (paso 4 de arriba).",
        "<b>Tope por persona por día</b> en el bot: <font face='%s'>LIMITE_CONSULTAS_DIA</font> en el .env "
        "(0 = sin tope). Los comandos que no usan IA (/ayuda, /uso, /nombres) no cuentan." % MONO,
        "<b>/uso</b> por WhatsApp muestra consultas, tokens y minutos de audio del día. Si se cargan los precios "
        "en el .env (<font face='%s'>PRECIO_ENTRADA_USD=0.10</font>, <font face='%s'>PRECIO_SALIDA_USD=0.50</font>, "
        "<font face='%s'>PRECIO_AUDIO_MINUTO_USD=0.006</font>), muestra también el costo aproximado. Ese cálculo "
        "<b>no suma las búsquedas web</b>: para el total real, mirar Usage en OpenAI." % (MONO, MONO, MONO),
    ]))
    c.append(p("4.5 Privacidad", H2))
    c.append(p("Según la política publicada por OpenAI, lo que se manda por la API <b>no se usa para entrenar sus "
               "modelos</b> salvo que la cuenta lo autorice, y se guarda por un tiempo limitado para controlar "
               "abusos. Aun así, los audios de reuniones y los documentos de clientes salen de la consultora hacia "
               "OpenAI: <b>la consultora tiene que estar de acuerdo</b> y, si corresponde, avisarles a sus clientes."))
    c.append(p("4.6 Otras opciones de IA", H2))
    c.append(tabla([
        ["Opción", "Cómo se usa con este bot", "A favor", "En contra"],
        ["<b>OpenAI</b> (la actual)", "Ya configurada", "Probada de punta a punta; búsqueda web con fuentes; "
         "transcribe con hablantes", "Hay que cargar saldo en dólares"],
        ["<b>Gemini</b> (Google)", "<b>Ya está programada</b>: se cambia PROVEEDOR_IA=gemini y se carga "
         "GEMINI_API_KEY", "Tiene un plan gratuito con límites; buena calidad", "En el plan gratis no hay "
         "búsqueda web con los modelos nuevos y Google puede usar los datos; <b>los audios igual necesitan OpenAI</b>"],
        ["Claude (Anthropic), Mistral u otros", "Hay que programar un “proveedor” nuevo (el bot está preparado: "
         "1 o 2 días de trabajo)", "Elegir el modelo que mejor escriba o mejor precio", "Trabajo de programación "
         "y nuevas pruebas"],
        ["Un intermediario (OpenRouter y similares)", "Hay que programarlo, como el anterior", "Una sola clave para "
         "muchos modelos", "Un intermediario más con los datos"],
        ["Modelos locales (Ollama)", "Hay que programarlo", "Sin costo por uso; los datos no salen de la oficina",
         "Necesita una PC con placa de video potente; menor calidad; sin búsqueda web ni transcripción con hablantes"],
    ], [3.4, 4.6, 4.4, 4.6], resaltar=[1]))
    c.append(ojo("OpenAI anunció que el modelo que transcribe separando hablantes (gpt-4o-transcribe-diarize) "
                 "<b>se apaga el 26 de febrero de 2027</b>. El bot ya tiene un respaldo (gpt-transcribe), pero sin "
                 "separar quién habla. <b>Antes de esa fecha hay que elegir y probar el reemplazo.</b>"))
    c.append(PageBreak())
    return c


def seccion_5():
    c = [h1("5. Dónde corre el bot (y cómo tenerlo siempre prendido)")]
    c.append(en_corto(
        "el bot tiene que estar encendido las 24 horas y Meta tiene que poder llegar a él por una dirección "
        "https. Hay dos caminos principales: la PC de la oficina con un túnel (gratis, pero se cae si se apaga "
        "la PC o se corta internet) o un VPS (unos 5 USD por mes, no depende de la oficina). "
        "<b>Recomendación: VPS.</b>"))
    c.append(p("5.1 Las dos cosas que necesita", H2))
    c.extend(vinetas([
        "<b>Una computadora que no se apague:</b> si está apagada, nadie recibe respuesta. Meta reintenta "
        "entregar los mensajes durante un tiempo, así que un corte corto suele recuperarse solo.",
        "<b>Una dirección pública con https:</b> Meta no puede “tocar el timbre” en una PC de la oficina "
        "directamente. Hace falta un túnel (ngrok, Cloudflare Tunnel) o un dominio apuntando a un VPS.",
    ]))
    c.append(p("5.2 Opciones comparadas", H2))
    c.append(tabla([
        ["Opción", "Costo por mes", "Dificultad", "Se cae si…", "Para quién"],
        ["<b>A. PC de la oficina + ngrok gratis</b> (como se probó)", "0", "Baja", "Se apaga o suspende la PC, "
         "se corta la luz o internet, se reinicia Windows", "Para probar o si no se quiere pagar nada"],
        ["<b>B. PC de la oficina + Cloudflare Tunnel</b>", "0 (más un dominio: ~10 a 15 USD por año)", "Baja-media",
         "Lo mismo que A", "Igual que A, con una dirección propia y más estable"],
        ["<b>C. VPS</b> (Hetzner, DigitalOcean, Contabo, Vultr…)", "<b>~4 a 7 USD</b>", "Media (una vez)",
         "Casi nunca: el centro de datos tiene luz e internet de respaldo", "<b>Recomendado</b> para uso diario"],
        ["D. Mini PC dedicada en la oficina", "0 (compra única ~150 a 300 USD)", "Media", "Se corta la luz o "
         "internet de la oficina", "Si no se quiere pagar un abono ni usar la PC de alguien"],
        ["E. Plataformas administradas (Railway, Render, Fly.io)", "~5 a 20 USD", "Media", "Raro; en los planes "
         "gratis el servicio “se duerme” y Meta puede cortar por demora", "Si alguien ya las conoce"],
    ], [3.8, 2.7, 2.1, 4.4, 4], resaltar=[3]))
    c.append(p("5.3 Opción PC de la oficina: cómo evitar que se caiga", H2))
    c.append(p("Funciona, y es como se probó todo el bot. Pero depende de que nadie apague esa PC. Si se elige "
               "esta opción, revisar esta lista:"))
    c.extend(casillas([
        "Una PC <b>que no sea la de trabajo de alguien</b>, o que esa persona sepa que no la puede apagar.",
        "Windows → Configuración → Energía: <b>suspensión e hibernación en “Nunca”</b>.",
        "Docker Desktop → Settings → General: <b>“Start Docker Desktop when you sign in”</b> activado.",
        "Que Windows <b>inicie sesión solo</b> después de un reinicio (o dejar la sesión abierta y bloqueada).",
        "Windows Update → <b>horario activo</b>, para que no reinicie en horario de trabajo.",
        "El túnel adentro de Docker: con <font face='%s'>NGROK_AUTHTOKEN</font> y <font face='%s'>NGROK_DOMINIO</font> "
        "en el .env, el comando <font face='%s'>docker compose --profile tunel up -d</font> levanta el bot y el túnel "
        "juntos, y los dos vuelven solos si se reinicia la PC." % (MONO, MONO, MONO),
        "Opcional: una <b>UPS</b> (batería) para cortes de luz cortos.",
        "Un aviso automático si se cae (sección 5.5).",
    ]))
    c.append(p("Sobre ngrok: el plan gratuito da <b>una dirección fija</b> (del estilo algo.ngrok-free.dev) que no "
               "cambia al reiniciar, con límites de tráfico que alcanzan para un bot interno. Para una dirección "
               "propia hay planes pagos (ver ngrok.com/pricing). Cloudflare Tunnel es gratis pero necesita un "
               "dominio propio administrado en Cloudflare.", CHICO))
    c.append(p("5.4 Opción VPS: paso a paso", H2))
    c.extend(pasos([
        "<b>Contratar el VPS</b> a nombre de la consultora: Ubuntu 24.04, 2 GB de memoria, 1 o 2 núcleos, 20 GB "
        "de disco. Elegir una ubicación cercana (EE. UU. o Brasil) o la más barata: la diferencia no se nota "
        "en un bot de WhatsApp.",
        "Al crearlo, cargar una <b>llave SSH</b> en vez de contraseña (el proveedor explica cómo).",
        "<b>Conectarse</b> desde la PC con <font face='%s'>ssh root@IP-del-servidor</font> e instalar Docker con "
        "el instalador oficial:" % MONO,
    ]))
    c.append(codigo("""
curl -fsSL https://get.docker.com | sh
apt install -y git
git clone <url-del-repositorio> /opt/whatsapp-bot
cd /opt/whatsapp-bot
cp .env.example .env && nano .env          # completar las claves (sección 6.3)
"""))
    c.extend(pasos([
        "Copiar <b>data/autorizados.txt</b>, la ficha y el glosario desde la PC (por ejemplo, con "
        "<font face='%s'>scp</font>), o crearlos con nano." % MONO,
        "<b>Dirección https</b>, una de estas tres:<br/>"
        "<b>a)</b> Con dominio: crear un registro DNS (por ejemplo, bot.ejemplo.com) que apunte a la IP del VPS y "
        "poner <b>Caddy</b> adelante del bot, que saca el certificado https solo. Hay que agregar un servicio al "
        "docker-compose con el archivo de configuración de abajo (todavía no está en el repositorio).<br/>"
        "<b>b)</b> Sin dominio: usar el mismo túnel de ngrok que en la oficina (<font face='%s'>--profile tunel</font>).<br/>"
        "<b>c)</b> Cloudflare Tunnel, si el dominio ya está en Cloudflare." % MONO,
    ], desde=4))
    c.append(codigo("""
# Caddyfile (opción a)
bot.ejemplo.com {
    reverse_proxy bot:8000
}
"""))
    c.extend(pasos([
        "<b>Levantar</b>: <font face='%s'>docker compose up -d --build</font> (o con "
        "<font face='%s'>--profile tunel</font>). El bot vuelve a arrancar solo si el servidor se reinicia." % (MONO, MONO),
        "<b>Firewall</b>: dejar abiertos solo los puertos 22 (SSH), 80 y 443 (https).",
        "<b>Actualizaciones automáticas</b> de seguridad: <font face='%s'>apt install unattended-upgrades</font>." % MONO,
        "<b>Respaldo</b>: activar las copias automáticas del proveedor (suelen costar un 20% más) o copiar "
        "las carpetas de la sección 5.6.",
        "Apuntar el webhook de Meta a la dirección nueva (sección 3.3, paso G) y probar.",
    ], desde=6))
    c.append(p("5.5 Enterarse si se cae", H2))
    c.append(p("El bot tiene una página de control: <b>/salud</b>. Servicios gratuitos como <b>UptimeRobot</b> o "
               "<b>Better Stack</b> la visitan cada 5 minutos y mandan un mail (o un mensaje) al responsable si no "
               "responde. Se configura en 5 minutos, sin programar: se crea un monitor HTTP con la dirección "
               "pública terminada en /salud. Además, Docker revisa la salud del bot cada 30 segundos y lo marca "
               "como <i>unhealthy</i> si deja de responder."))
    c.append(p("5.6 Qué hay que respaldar", H2))
    c.append(tabla([
        ["Qué", "Dónde está", "Cómo se respalda"],
        ["Las claves (.env)", "Solo en el servidor", "En un <b>gestor de contraseñas</b> de la consultora "
         "(Bitwarden, 1Password…), nunca en un mail o una nube compartida"],
        ["Autorizados, ficha y glosario", "Carpeta data/", "Copia periódica; cambian poco"],
        ["Registro de consumo", "Carpeta registro/", "Copia mensual si interesa el historial"],
        ["Código, skills y plantilla del acta", "GitHub", "Ya están respaldados en el repositorio"],
        ["El PIN del número de WhatsApp", "Lo eligió quien conectó el número", "En el gestor de contraseñas"],
    ], [4.2, 4.3, 8.5]))
    c.append(PageBreak())
    return c


def seccion_6():
    c = [h1("6. Instalación del bot paso a paso")]
    c.append(en_corto(
        "se instala Docker, se baja el código, se completa el archivo .env con las claves de Meta y OpenAI, "
        "se cargan las personas autorizadas, se levanta con un comando y se conecta el webhook. Los comandos "
        "son para <b>PowerShell en Windows</b>; en un VPS con Linux son casi iguales (se indica la diferencia)."))
    c.append(p("6.1 Instalar los programas", H2))
    c.extend(pasos([
        "<b>Docker Desktop</b> (docker.com): instalarlo, reiniciar y abrirlo. Esperar a que el ícono de la "
        "ballena deje de moverse.",
        "<b>Git</b> (git-scm.com): instalarlo con las opciones que vienen marcadas.",
        "Comprobar que Docker anda:",
    ]))
    c.append(codigo("docker version"))
    c.append(p("6.2 Bajar el proyecto", H2))
    c.append(codigo("""
git clone <url-del-repositorio> "C:\\whatsapp-bot"
cd "C:\\whatsapp-bot"
"""))
    c.append(p("6.3 Completar el archivo .env", H2))
    c.append(codigo("""
Copy-Item .env.example .env        # en Linux: cp .env.example .env
notepad .env                       # en Linux: nano .env
"""))
    c.append(p("Lo imprescindible:"))
    c.append(tabla([
        ["Variable", "Qué va", "De dónde sale"],
        ["WHATSAPP_TOKEN", "El token permanente", "Sección 3.3, paso F"],
        ["WHATSAPP_PHONE_NUMBER_ID", "El identificador del número (no el número)", "Sección 3.3, paso D"],
        ["WHATSAPP_VERIFY_TOKEN", "Una palabra inventada", "La misma que se carga en Meta en el paso G"],
        ["MODO_RESPUESTA", "ia", "(con “eco” solo repite el mensaje: sirve para probar la conexión)"],
        ["PROVEEDOR_IA", "openai", "O gemini (sección 4.6)"],
        ["OPENAI_API_KEY", "La clave de OpenAI", "Sección 4.2. Hace falta aunque se use Gemini, para los audios"],
    ], [5.8, 4.6, 6.6]))
    c.append(espacio(0.3))
    c.append(p("Lo recomendable (ya trae valores razonables):"))
    c.append(tabla([
        ["Variable", "Para qué", "Valor sugerido"],
        ["LIMITE_CONSULTAS_DIA", "Tope de consultas con IA por persona por día", "30 para empezar (0 = sin tope)"],
        ["PRECIO_ENTRADA_USD / PRECIO_SALIDA_USD / PRECIO_AUDIO_MINUTO_USD", "Que /uso muestre el costo aproximado",
         "0.10 / 0.50 / 0.006"],
        ["VERIFICAR_FIRMA y META_APP_SECRET", "Rechazar mensajes que no vengan de Meta", "true y la clave secreta de la app"],
        ["NGROK_AUTHTOKEN y NGROK_DOMINIO", "Levantar el túnel con Docker", "De dashboard.ngrok.com (sin https://)"],
        ["AUDIO_TRANSCRIPCION", "Cómo se entrega la transcripción", "docx (el acta en Word)"],
        ["EXTRAER_TAREAS", "Sacar las tareas de cada reunión", "true"],
    ], [6.2, 6, 4.8]))
    c.append(ojo("El .env tiene las llaves de todo. No se sube a GitHub (el proyecto ya lo impide), no se manda "
                 "por mail ni por chat, y se respalda en un gestor de contraseñas."))
    c.append(p("6.4 Cargar las personas autorizadas", H2))
    c.append(codigo("""
Copy-Item data\\autorizados.example.txt data\\autorizados.txt
notepad data\\autorizados.txt
"""))
    c.append(p("Un número por renglón, con el nombre después de un #. Para Argentina conviene el formato con 15. "
               "Los cambios se toman <b>sin reiniciar</b> el bot:"))
    c.append(codigo("+54 261 15 123-4567   # Nombre Apellido"))
    c.append(p("6.5 La ficha de la consultora y el glosario", H2))
    c.extend(vinetas([
        "<b>data/ficha_consultora.md</b>: qué hace la consultora, servicios, clientes principales y tono. El bot "
        "la suma a todas sus respuestas. Se arma copiando <b>ficha_consultora.example.md</b> y completándolo.",
        "<b>data/glosario.txt</b>: nombres propios que la transcripción suele escribir mal (clientes, marcas, "
        "personas), uno por renglón. Se arma desde <b>glosario.example.txt</b>.",
        "Las <b>skills</b> están en la carpeta skills/: son textos que se pueden editar para cambiar cómo responde "
        "el bot a cada tipo de pedido, sin programar.",
    ]))
    c.append(p("6.6 Levantar el bot", H2))
    c.append(codigo("""
docker compose --profile tunel up -d --build     # bot + túnel ngrok
docker compose up -d --build                     # solo el bot (VPS con dominio)
docker compose ps                                # tiene que decir "healthy"
"""))
    c.append(p("La primera vez tarda unos minutos (baja todo lo necesario). Para comprobar que responde:"))
    c.append(codigo("""
Invoke-RestMethod http://localhost:8000/salud                 # en Linux: curl localhost:8000/salud
Invoke-RestMethod https://<direccion-publica>/salud
"""))
    c.append(p("Si la primera anda y la segunda no, el problema es el túnel o el dominio, no el bot."))
    c.append(p("6.7 Conectar el webhook", H2))
    c.append(p("Con el bot ya prendido, hacer el paso G de la sección 3.3."))
    c.append(p("6.8 Probar", H2))
    c.append(p("Dejar los logs a la vista (<font face='%s'>docker compose logs -f bot</font>) y, desde un número "
               "autorizado:" % MONO))
    c.extend(casillas([
        "<b>/ayuda</b> → llega la lista de comandos. En los logs aparece RECIBIDO y después ENVIADO.",
        "Una pregunta cualquiera → responde con IA.",
        "<b>/perfil</b> de una empresa conocida → responde con fuentes (usa la búsqueda web).",
        "Un audio de 30 segundos con dos personas → aviso, resumen, tareas y el acta en Word.",
        "<b>/planilla</b> tareas de la semana con responsable y fecha → llega un Excel.",
        "Desde un número <b>no</b> autorizado → no responde nada (en los logs: NO AUTORIZADO).",
    ]))
    c.append(p("El plan de pruebas completo está en docs/COMANDOS.md del repositorio.", CHICO))
    c.append(p("6.9 Activar la firma (seguridad)", H2))
    c.append(p("Con <font face='%s'>VERIFICAR_FIRMA=true</font> y <font face='%s'>META_APP_SECRET</font> en el "
               ".env, el bot comprueba que cada aviso venga realmente de Meta. Después de cambiar el .env:" % (MONO, MONO)))
    c.append(codigo("docker compose up -d"))
    c.append(PageBreak())
    return c


def seccion_7():
    c = [h1("7. Costos")]
    c.append(en_corto(
        "con uso bajo, el bot cuesta alrededor de <b>10 a 20 USD por mes</b>. Con uso diario de las 9 personas, "
        "<b>55 a 75 USD</b>. Lo que más pesa no es la IA sino <b>WhatsApp</b>: pasadas las 1.000 respuestas "
        "gratis del mes, Meta cobra cada una."))
    c.append(p("7.1 Precios de cada servicio", H2))
    c.append(tabla([
        ["Servicio", "Precio", "Cómo se paga"],
        ["Meta: respuestas del bot", "1.000 gratis por mes; después ~0,026 a 0,035 USD c/u", "Tarjeta, a mes vencido"],
        ["OpenAI: GPT-6 Luna", "0,10 USD / 0,50 USD por millón de tokens (entrada / salida)", "Saldo prepago"],
        ["OpenAI: búsqueda web", "10 USD cada 1.000 búsquedas", "Saldo prepago"],
        ["OpenAI: transcripción", "~0,006 USD por minuto de audio", "Saldo prepago"],
        ["VPS", "~4 a 7 USD por mes", "Tarjeta, mensual"],
        ["PC de la oficina", "0 (la luz de una PC prendida todo el mes)", "—"],
        ["ngrok (túnel)", "0 en el plan gratuito", "—"],
        ["Dominio propio (opcional)", "~10 a 15 USD por año", "Tarjeta, anual"],
        ["Línea del bot", "El chip y unos 3 USD por mes de saldo para mantenerla activa", "Recarga"],
        ["Monitoreo (UptimeRobot)", "0 en el plan gratuito", "—"],
    ], [4.5, 8, 4.5]))
    c.append(p("7.2 Escenarios por mes", H2))
    c.append(p("Supuestos: 22 días hábiles; un tercio de las consultas usan búsqueda web (perfiles, competencia); "
               "cada consulta genera una respuesta y cada audio unas cuatro (aviso, resumen, tareas y acta)."))
    c.append(tabla([
        ["", "Uso bajo", "Uso medio", "Uso alto"],
        ["Consultas", "9 personas × 3 por día ≈ 600", "9 personas × 10 por día ≈ 2.000", "9 personas × 20 por día ≈ 4.000 (la mitad con búsqueda)"],
        ["Reuniones grabadas", "8 de 30 min", "20 de 30 min", "40 de 1 hora"],
        ["OpenAI", "~8 USD", "~25 USD", "~77 USD"],
        ["Meta (WhatsApp)", "0 (menos de 1.000 mensajes)", "~28 a 38 USD (~1.100 mensajes pagos)", "~80 a 110 USD (~3.200 mensajes pagos)"],
        ["Servidor", "0 (PC) a 6 USD (VPS)", "0 a 6 USD", "0 a 6 USD"],
        ["Línea", "~3 USD", "~3 USD", "~3 USD"],
        ["<b>Total por mes</b>", "<b>~11 a 17 USD</b>", "<b>~56 a 72 USD</b>", "<b>~160 a 195 USD</b>"],
    ], [3.4, 4.2, 4.7, 4.7]))
    c.append(p("Estos números reemplazan las estimaciones anteriores del proyecto, que no sumaban el costo de las "
               "búsquedas web ni el cobro por respuesta de WhatsApp vigente desde octubre de 2026. Los pagos en "
               "dólares con tarjeta argentina pueden tener percepciones o impuestos según el banco: consultarlo con "
               "quien lleve la contabilidad.", CHICO))
    c.append(p("7.3 Cómo gastar menos", H2))
    c.extend(vinetas([
        "<b>Poner un tope diario</b> por persona (sección 4.4) y un presupuesto mensual en OpenAI.",
        "<b>Juntar mensajes:</b> como Meta cobra cada respuesta pasadas las 1.000, que el bot mande menos mensajes "
        "por pedido baja la factura (es una de las mejoras de la sección 11).",
        "<b>Usar la búsqueda web solo cuando hace falta:</b> ya es así: solo la usan las skills que necesitan datos "
        "actuales (perfiles, competencia).",
        "<b>PC de la oficina en vez de VPS:</b> ahorra unos 5 USD por mes, a cambio de depender de esa PC.",
        "<b>Gemini en vez de OpenAI</b> para el texto: puede salir más barato o gratis con límites, pero sin "
        "búsqueda web en el plan gratuito (sección 4.6).",
    ]))
    c.append(PageBreak())
    return c


def seccion_8():
    c = [h1("8. Seguridad y responsables")]
    c.append(en_corto(
        "todo a nombre de la consultora, con al menos dos personas administradoras, verificación en dos pasos "
        "en todas las cuentas, y las claves solo en el servidor y en un gestor de contraseñas."))
    c.append(p("8.1 Reglas básicas", H2))
    c.extend(vinetas([
        "<b>Cuentas de la empresa, no personales:</b> Meta, OpenAI, el VPS y GitHub, con el correo de la consultora "
        "y la tarjeta de la consultora.",
        "<b>Dos administradores</b> en cada cuenta, para que el bot no dependa de una sola persona.",
        "<b>Verificación en dos pasos</b> (con app de autenticación) en Facebook, OpenAI, GitHub y el VPS.",
        "<b>Claves:</b> solo en el .env del servidor y en el gestor de contraseñas. Si una clave se pega por error "
        "en un chat o un mail, <b>se considera filtrada</b>: se revoca y se genera otra (en Meta: generar un token "
        "nuevo para el usuario del sistema; en OpenAI: revocar la clave en API keys).",
        "<b>Lista de autorizados al día:</b> cuando alguien se va del equipo, se lo saca de data/autorizados.txt.",
        "<b>Firma activada</b> (sección 6.9), para que nadie pueda hacerse pasar por Meta.",
    ]))
    c.append(p("8.2 Qué datos guarda el bot", H2))
    c.append(tabla([
        ["Qué", "Dónde y cuánto tiempo"],
        ["La conversación (para seguir el hilo)", "En el servidor, por unos minutos desde el último mensaje (configurable)"],
        ["El texto del último audio de cada persona (para /nombres)", "En memoria, 6 horas; se borra si se reinicia"],
        ["La última planilla de cada persona (para corregirla)", "En memoria, 6 horas"],
        ["El registro de consumo (quién, cuántas consultas, tokens)", "En el servidor, en la carpeta registro/"],
        ["Los audios, PDFs y fotos", "<b>No se guardan</b>: se procesan y se descartan"],
    ], [8, 9]))
    c.append(p("8.3 Roles", H2))
    c.append(tabla([
        ["Rol", "Qué hace", "Tiempo"],
        ["Responsable de cuentas", "Administra Meta y OpenAI, la tarjeta y los pagos; guarda las claves", "Una vez por mes"],
        ["Responsable técnico", "Instala, actualiza, mira los logs cuando algo falla, da altas y bajas", "1 o 2 horas por mes"],
        ["Reemplazo técnico", "Sabe dónde está todo y puede levantar el bot con esta guía", "Ocasional"],
        ["Usuarios (las 9 personas)", "Usan el bot; avisan si algo no anda", "—"],
    ], [4.5, 9.5, 3]))
    c.append(PageBreak())
    return c


def seccion_9():
    c = [h1("9. Mantenimiento y problemas frecuentes")]
    c.append(en_corto(
        "una vez armado, el bot casi no necesita atención: mirar el saldo y la factura una vez por mes, mantener "
        "la lista de autorizados y actualizarlo cuando haya cambios."))
    c.append(p("9.1 Tareas periódicas", H2))
    c.append(tabla([
        ["Cuándo", "Qué"],
        ["Cada semana", "Mandarle /ayuda al bot (o confiar en el monitoreo de la sección 5.5)."],
        ["Cada mes", "Revisar el saldo y el consumo en OpenAI (Usage), la factura de Meta en WhatsApp Manager y /uso. "
                     "Cargarle saldo a la línea del bot para que no se dé de baja."],
        ["Cuando entra o sale alguien", "Actualizar data/autorizados.txt (no hace falta reiniciar)."],
        ["Cuando OpenAI o Meta avisan cambios", "Revisar los mails de las dos cuentas: anuncian apagados de modelos, "
         "cambios de precios y de políticas. <b>Próximo: 26/02/2027</b>, se apaga el modelo de transcripción con hablantes."],
    ], [4.5, 12.5]))
    c.append(p("9.2 Actualizar el bot", H2))
    c.append(p("Cuando hay cambios en el código, en la carpeta del bot:"))
    c.append(codigo("""
cd "C:\\whatsapp-bot"
git pull
docker compose up -d --build
"""))
    c.append(p("9.3 Si algo falla", H2))
    c.append(p("Lo primero es mirar los logs. Para ver solo los errores:"))
    c.append(codigo("""
docker compose logs bot | Select-String -Pattern "ERROR|Traceback"     # Windows
docker compose logs bot | grep -E "ERROR|Traceback"                    # Linux
"""))
    c.append(tabla([
        ["Lo que ves", "Qué suele ser", "Qué hacer"],
        ["El bot no responde a nadie", "La PC o el VPS apagado, Docker cerrado, o el túnel caído",
         "<font face='%s'>docker compose ps</font>; probar la dirección pública /salud" % MONO],
        ["No le responde a una persona", "No está en la lista de autorizados", "En los logs aparece NO AUTORIZADO: agregarla"],
        ["“Se agotó la cuota de la IA”", "Sin saldo en OpenAI o demasiadas consultas por minuto", "Cargar saldo en platform.openai.com"],
        ["“Llegaste al límite de consultas de hoy”", "El tope diario por persona", "Esperar al día siguiente o subir LIMITE_CONSULTAS_DIA"],
        ["Meta rechaza el webhook al verificar", "El bot apagado, la dirección mal o el token de verificación distinto",
         "Probar primero /salud con la dirección pública"],
        ["Dejó de responder de un día para otro", "Token de Meta vencido (se usó el de 24 h) o tarjeta rechazada",
         "Token permanente (sección 3.3 F); revisar el medio de pago"],
        ["El contenedor no queda “healthy”", "Falta una clave en el .env", "<font face='%s'>docker compose logs bot</font>: "
         "el error dice qué falta" % MONO],
        ["Error 401 en los logs", "La firma está activada y la clave secreta está mal", "Revisar META_APP_SECRET"],
        ["Los audios no se transcriben", "Falta OPENAI_API_KEY o el modelo cambió", "Revisar la clave y los avisos de OpenAI"],
    ], [4.6, 5.6, 6.8]))
    c.append(PageBreak())
    return c


def seccion_10():
    c = [h1("10. Lista de control final")]
    c.append(p("Para tildar a medida que se avanza. Cuando esté todo, el bot es de la consultora."))
    grupos = [
        ("Cuentas y datos", [
            "Correo de la consultora para las cuentas.",
            "Facebook del administrador con verificación en dos pasos por app.",
            "Portfolio comercial creado, con el correo confirmado y dos administradores.",
            "Gestor de contraseñas de la consultora.",
        ]),
        ("Meta", [
            "App para desarrolladores vinculada al portfolio.",
            "Número real conectado, con el nombre visible aprobado y el PIN guardado.",
            "Tarjeta de la empresa cargada en WhatsApp Manager.",
            "Usuario del sistema con token permanente.",
            "Webhook verificado y suscripto a “messages”.",
            "Negocio verificado (recomendado).",
        ]),
        ("OpenAI", [
            "Cuenta y proyecto a nombre de la consultora, con verificación en dos pasos.",
            "Saldo cargado, presupuesto mensual y alerta por mail.",
            "Clave creada y pegada en el .env (y en el gestor de contraseñas).",
        ]),
        ("Servidor", [
            "VPS contratado o PC de la oficina preparada (sección 5.3).",
            "Dirección pública https funcionando (/salud responde).",
            "Monitoreo con aviso por mail.",
            "Respaldo del .env y de la carpeta data/.",
        ]),
        ("Bot", [
            ".env completo, con LIMITE_CONSULTAS_DIA y la firma activada.",
            "Las 9 personas en data/autorizados.txt.",
            "Ficha de la consultora y glosario completos.",
            "Pruebas de la sección 6.8 hechas.",
        ]),
        ("Equipo", [
            "Responsable técnico y reemplazo con nombre.",
            "La consultora aprobó que audios y documentos pasen por OpenAI.",
            "Las 9 personas recibieron la guía de uso (docs/GUIA-DEL-BOT.md).",
        ]),
    ]
    for titulo, items in grupos:
        c.append(KeepTogether([p(titulo, H3)] + casillas(items)))
    c.append(PageBreak())
    return c


def seccion_11():
    c = [h1("11. Qué más se le puede agregar")]
    c.append(en_corto(
        "el bot ya cubre consultas, reuniones, documentos y planillas. Lo que sigue son ideas ordenadas por "
        "esfuerzo. Las que tienen " + ESTRELLA + " son las que recomiendo hacer primero."))
    c.append(p("Necesaria antes de febrero de 2027", H2))
    c.append(tabla([
        ["Mejora", "Para qué", "Esfuerzo"],
        [ESTRELLA + " <b>Reemplazar el modelo de transcripción</b>", "El que separa hablantes se apaga el 26/02/2027. "
         "Hay que probar el reemplazo de OpenAI u otro servicio (por ejemplo, de otros proveedores de "
         "transcripción) para no perder el “quién dijo qué” de las actas", "2 a 4 días"],
    ], [5, 9.5, 2.5]))
    c.append(p("Rápidas (1 a 3 días cada una)", H2))
    c.append(tabla([
        ["Mejora", "Para qué", "Esfuerzo"],
        [ESTRELLA + " <b>Avisar cuando un mensaje no llega</b>", "Hoy, si Meta acepta un mensaje pero después no lo entrega, "
         "el bot no se entera. Que lo detecte y avise", "1 a 2 días"],
        ["<b>Aviso automático si el bot se cae</b>", "Además del monitoreo externo, que avise por WhatsApp o mail "
         "al responsable", "1 día"],
        ["<b>Reunión a Excel</b>", "Que el audio devuelva, además del acta, las tareas y acuerdos en una planilla",
         "1 día"],
        ["<b>Leer Word y Excel</b>", "Hoy lee PDF e imágenes; que también entienda los .docx y .xlsx que le manden",
         "1 a 2 días"],
        ["<b>Juntar mensajes</b>", "Mandar menos mensajes por pedido para pagar menos a Meta", "1 día"],
        ["<b>Aceptar audios de más de 25 MB</b>", "El audio ya se parte en bloques; falta subir el tope de descarga",
         "1 día"],
    ], [5, 9.5, 2.5]))
    c.append(p("Medianas (1 a 2 semanas)", H2))
    c.append(tabla([
        ["Mejora", "Para qué", "Esfuerzo"],
        [ESTRELLA + " <b>Fichas de clientes</b>", "Cargar el brief, el tono, los competidores y los datos de cada cliente; "
         "con “/cliente Acomat …” el bot responde con ese contexto", "1 semana"],
        ["<b>Guardar en Google Drive</b>", "Que las actas y planillas se guarden solas en la carpeta del cliente",
         "1 semana (necesita una cuenta de servicio de Google)"],
        ["<b>Google Calendar automático</b>", "Que las tareas de la reunión se agenden solas, con confirmación",
         "1 semana"],
        ["<b>Recordatorios</b>", "“Recordame el viernes a las 10 mandar el informe”. Necesita una plantilla de Meta",
         "1 semana"],
        ["<b>Resumen semanal</b>", "Cada lunes, las tareas pendientes de cada persona. Necesita una plantilla de Meta",
         "1 semana"],
        ["<b>Propuestas y presupuestos en Word</b>", "Un comando que arme la propuesta comercial con el logo y el "
         "formato de la consultora", "1 semana"],
        ["<b>Panel web de administración</b>", "Dar altas y bajas, ver el consumo y editar la ficha y las skills "
         "desde el navegador, sin tocar archivos", "2 semanas"],
        ["<b>Lista de autorizados en Google Sheets</b>", "Que la consultora maneje la lista desde una planilla",
         "3 a 5 días"],
    ], [5, 9.5, 2.5]))
    c.append(p("Grandes (más de 2 semanas, o necesitan permisos de los clientes)", H2))
    c.append(tabla([
        ["Mejora", "Para qué", "Esfuerzo"],
        ["<b>Métricas de campañas</b>", "Conectar Meta Ads, Google Analytics o Search Console para preguntar "
         "“¿cómo viene la campaña de X esta semana?”", "2 a 4 semanas"],
        ["<b>Buscar en reuniones anteriores</b>", "“¿Qué se decidió con Acomat en noviembre?”: guardar las actas y "
         "buscar en ellas. Hay que decidir dónde y por cuánto tiempo se guardan", "2 a 3 semanas"],
        ["<b>Programar publicaciones</b>", "Del plan de contenidos a Instagram y Facebook, con confirmación",
         "3 a 4 semanas"],
        ["<b>Bocetos de imágenes para posts</b>", "Generar ideas visuales de piezas a partir de un copy",
         "1 a 2 semanas"],
        ["<b>Respuestas en audio</b>", "Que el bot conteste con una nota de voz, para quien está manejando",
         "1 semana"],
    ], [5, 9.5, 2.5]))
    c.append(espacio(0.3))
    c.append(recuadro(
        "<b>Mi recomendación para el próximo paso:</b> primero las dos que evitan problemas (avisar los mensajes "
        "que no llegan y elegir el reemplazo de la transcripción) y después las <b>fichas de clientes</b>, que es "
        "la que más valor le agrega al trabajo diario de una consultora: el bot pasa de saber de marketing en "
        "general a conocer a cada cliente.", VERDE_CLARO))
    c.append(PageBreak())
    return c


def fuentes():
    c = [h1("Anexo: enlaces y fuentes")]
    c.append(p("Páginas oficiales (para confirmar precios y pasos)", H2))
    c.extend(vinetas([
        "Meta — WhatsApp Cloud API: developers.facebook.com/docs/whatsapp/cloud-api",
        "Meta — Precios de WhatsApp: developers.facebook.com/docs/whatsapp/pricing",
        "Meta — Portfolio comercial: business.facebook.com",
        "OpenAI — Precios: openai.com/api/pricing y developers.openai.com/api/docs/pricing",
        "OpenAI — Plataforma, claves y límites: platform.openai.com",
        "Google — Precios de Gemini: ai.google.dev/gemini-api/docs/pricing",
        "ngrok — Límites del plan gratuito: ngrok.com/docs/pricing-limits/free-plan-limits",
        "Docker Desktop: docs.docker.com/desktop",
        "Caddy (https automático): caddyserver.com/docs",
        "UptimeRobot (monitoreo): uptimerobot.com",
    ]))
    c.append(p("Fuentes secundarias consultadas el " + FECHA, H2))
    c.extend(vinetas([
        "Precio de GPT-6 Luna: compareaibots.com/gpt-6-luna-pricing, pricepertoken.com, benchlm.ai/openai/api-pricing",
        "Transcripción con hablantes (precio y fecha de apagado): models.litellm.ai/models/gpt-4o-transcribe-diarize, "
        "costgoat.com/pricing/openai-transcription",
        "Búsqueda web de OpenAI: developers.openai.com/api/docs/pricing; community.openai.com (reportes de facturación)",
        "WhatsApp en Argentina: infobip.com/whatsapp-business/pricing, nonito.io/whatsapp-business-api-pricing, "
        "formbeep.com/whatsapp-api-pricing",
        "Política de Meta sobre chatbots de IA: techcrunch.com (18/10/2025), respond.io/blog/whatsapp-general-purpose-chatbots-ban",
        "Precios de VPS: devvpscompare.com/prices, techplained.com/cheapest-vps-providers, "
        "dev.to (comparativa Hetzner, DigitalOcean, Linode y OVH 2026)",
    ]))
    c.append(p("Documentación del proyecto (en el repositorio)", H2))
    c.extend(vinetas([
        "<b>docs/LEVANTAR-DESDE-CERO.md</b>: la versión técnica y resumida de la sección 6.",
        "<b>docs/COMANDOS.md</b>: comandos del día a día y plan de pruebas completo.",
        "<b>docs/GUIA-DEL-BOT.md</b>: guía de uso para las 9 personas.",
        "<b>docs/DECISIONES.md</b> y <b>docs/BITACORA.md</b>: por qué se hizo cada cosa y el registro de trabajo.",
        "<b>docs/Migracion-a-la-consultora.pdf</b>: el plan para pasar las cuentas a nombre de la consultora.",
    ]))
    return c


def main():
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    documento = Documento(
        str(SALIDA), pagesize=A4,
        leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2 * cm, bottomMargin=2 * cm,
        title="Asistente de WhatsApp de DuE Consultora — Guía completa desde cero",
        author="Gustavo Garcia", subject="Requisitos, Meta, OpenAI, alojamiento y costos",
    )
    historia = (portada() + indice() + glosario() + seccion_1() + seccion_2() + seccion_3() + seccion_4()
                + seccion_5() + seccion_6() + seccion_7() + seccion_8() + seccion_9() + seccion_10()
                + seccion_11() + fuentes())
    # multiBuild: la primera pasada anota en qué página cae cada título; la segunda arma el índice.
    documento.multiBuild(historia, onFirstPage=pie, onLaterPages=pie)
    print(f"Listo: {SALIDA} ({SALIDA.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
