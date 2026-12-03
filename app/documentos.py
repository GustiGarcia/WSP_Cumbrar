"""
Documentos Word (.docx) generados por el bot, con la librería python-docx.

Acta de reunión:
    - Título, fecha, duración y aviso de "generado automáticamente: revisar".
    - Resumen: el mismo que se manda por WhatsApp, pasado a formato Word
      (*negrita* -> negrita, _cursiva_ -> cursiva, "- " -> viñetas).
    - Tareas: una tabla con qué hay que hacer, quién y para cuándo.
    - Transcripción completa: una línea por intervención, con el minuto en gris
      y el hablante en negrita (con su nombre real, si se pudo deducir).

Plantilla: si existe plantillas/acta.docx (por ejemplo, con el logo y los colores
de la consultora en el encabezado), el acta se arma sobre ese archivo.
"""
import io
import re
from datetime import datetime
from pathlib import Path

from docx import Document
from docx.shared import Pt, RGBColor

from app.ia.transcripcion import Transcripcion
from app.tareas import Tarea, fecha_legible

RUTA_PLANTILLA = Path("plantillas/acta.docx")
MIME_DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
GRIS = RGBColor(0x80, 0x80, 0x80)

# Partes de una línea con formato de WhatsApp: *negrita* o _cursiva_
PATRON_FORMATO = re.compile(r"(\*[^*\n]+\*|_[^_\n]+_)")
# Una línea que empieza con una etiqueta en negrita ("*Próximos pasos:* ...")
ETIQUETA_AL_PRINCIPIO = re.compile(r"^\*[^*\n]+\*")
# Línea de transcripción: "[01:15] Hablante B: texto" o, con los nombres puestos, "[01:15] Laura: texto".
# El nombre no puede tener comas ni puntos, para no confundir una frase común con un hablante.
PATRON_INTERVENCION = re.compile(r"^(\[[\d:]+\]\s*)?([^:,.;!?\n]{1,40}:)\s*(.*)$")


def agregar_texto_con_formato(parrafo, texto: str) -> None:
    """Agrega el texto al párrafo respetando *negrita* y _cursiva_ de WhatsApp."""
    for parte in PATRON_FORMATO.split(texto):
        if not parte:
            continue
        if len(parte) > 2 and parte.startswith("*") and parte.endswith("*"):
            parrafo.add_run(parte[1:-1]).bold = True
        elif len(parte) > 2 and parte.startswith("_") and parte.endswith("_"):
            parrafo.add_run(parte[1:-1]).italic = True
        else:
            parrafo.add_run(parte)


def agregar_resumen(documento, resumen: str, omitir: set[str] | None = None) -> None:
    """
    Pasa el resumen (formato WhatsApp) a párrafos de Word.
    omitir: secciones que no se copian (por ejemplo {"tareas"} cuando el acta ya
    tiene la tabla de tareas: si no, aparecerían dos veces).
    """
    omitir = {seccion.lower() for seccion in (omitir or set())}
    salteando = False
    for linea in resumen.splitlines():
        linea = linea.strip()
        if not linea:
            continue
        # Una línea que es solo "*Título*" -> subtítulo (salvo "Resumen de reunión": ya hay un título "Resumen")
        if linea.startswith("*") and linea.endswith("*") and linea.count("*") == 2:
            titulo = linea.strip("*").rstrip(":")
            # Una sección omitida se saltea entera, hasta el título siguiente.
            salteando = titulo.lower() in omitir
            if not salteando and titulo.lower() != "resumen de reunión":
                documento.add_heading(titulo, level=2)
        elif salteando and ETIQUETA_AL_PRINCIPIO.match(linea):
            # "*Próximos pasos:* Martín manda..." también empieza una sección nueva,
            # aunque venga en la misma línea que su texto: se deja de saltear.
            salteando = False
            agregar_texto_con_formato(documento.add_paragraph(), linea)
        elif salteando:
            continue
        elif linea.startswith(("- ", "• ")):
            agregar_texto_con_formato(documento.add_paragraph(style="List Bullet"), linea[2:])
        else:
            agregar_texto_con_formato(documento.add_paragraph(), linea)


def agregar_transcripcion(documento, texto: str) -> None:
    """Una línea por intervención: minuto en gris, hablante en negrita."""
    for linea in texto.splitlines():
        linea = linea.strip()
        if not linea:
            continue
        parrafo = documento.add_paragraph()
        partes = PATRON_INTERVENCION.match(linea)
        if not partes:
            parrafo.add_run(linea)
            continue
        tiempo, hablante, dicho = partes.groups()
        if tiempo:
            run = parrafo.add_run(tiempo.strip() + " ")
            run.font.color.rgb = GRIS
            run.font.size = Pt(9)
        parrafo.add_run(hablante + " ").bold = True
        parrafo.add_run(dicho)


def agregar_tareas(documento, tareas: list[Tarea]) -> None:
    """Una tabla con las tareas: qué, quién y para cuándo."""
    tabla = documento.add_table(rows=1, cols=3)
    tabla.style = "Table Grid"
    for celda, titulo in zip(tabla.rows[0].cells, ("Tarea", "Responsable", "Para cuándo")):
        celda.paragraphs[0].add_run(titulo).bold = True

    for tarea in tareas:
        celdas = tabla.add_row().cells
        celdas[0].text = tarea.titulo
        celdas[1].text = tarea.responsable or "No mencionado"
        celdas[2].text = fecha_legible(tarea.fecha, tarea.hora)


def nota_hablantes(transcripcion: Transcripcion) -> str:
    """
    La aclaración sobre los hablantes que va arriba de la transcripción, si hace falta.
    Un audio largo se transcribe por partes y cada parte numera sus hablantes por su
    cuenta (A2, B3...), así que conviene decirlo cuando no se les pudo poner nombre.
    """
    if not transcripcion.con_hablantes or transcripcion.hablantes_con_nombre:
        return ""
    if transcripcion.por_bloques:
        return ("Los hablantes aparecen como A, B, C…: no se pudo deducir el nombre de lo que se dijo. "
                "El audio se transcribió por partes, y las etiquetas con número (A2, B3…) son de otra parte: "
                "pueden ser las mismas personas.")
    return "Los hablantes aparecen como A, B, C…: no se pudo deducir el nombre de lo que se dijo."


def crear_acta_docx(resumen: str, transcripcion: Transcripcion, ahora: datetime | None = None,
                    duracion: str = "", tareas: list[Tarea] | None = None) -> bytes:
    """Arma el acta y devuelve el archivo .docx como bytes (listo para mandar por WhatsApp)."""
    ahora = ahora or datetime.now()
    documento = Document(str(RUTA_PLANTILLA)) if RUTA_PLANTILLA.is_file() else Document()

    documento.add_heading("Acta de reunión", level=0)

    datos = documento.add_paragraph()
    datos.add_run("Fecha: ").bold = True
    datos.add_run(ahora.strftime("%d/%m/%Y %H:%M"))
    if duracion:
        datos.add_run("    Duración: ").bold = True
        datos.add_run(duracion)

    aviso = documento.add_paragraph()
    run = aviso.add_run("Generado automáticamente a partir de un audio. Revisar antes de compartir.")
    run.italic = True
    run.font.color.rgb = GRIS
    run.font.size = Pt(9)

    documento.add_heading("Resumen", level=1)
    # Con tabla de tareas, la sección "Tareas" del resumen sobra: la tabla es la
    # versión ordenada (responsable y fecha ya resuelta) y tener las dos repite lo mismo.
    agregar_resumen(documento, resumen, omitir={"tareas"} if tareas else None)

    if tareas:
        documento.add_heading("Tareas", level=1)
        agregar_tareas(documento, tareas)

    documento.add_heading("Transcripción completa", level=1)
    aclaracion = nota_hablantes(transcripcion)
    if aclaracion:
        nota = documento.add_paragraph()
        run = nota.add_run(aclaracion)
        run.italic = True
        run.font.color.rgb = GRIS
        run.font.size = Pt(9)
    agregar_transcripcion(documento, transcripcion.texto_con_tiempos or transcripcion.texto)

    salida = io.BytesIO()
    documento.save(salida)
    return salida.getvalue()
