"""
Arma la plantilla de Word con el logo de la consultora.

    .venv\\Scripts\\python.exe scripts/armar_plantilla_acta.py

Genera plantillas/acta.docx a partir de plantillas/DUE_G.jpg. Desde ese momento,
app/documentos.py arma las actas de reunión SOBRE esa plantilla, así salen con el
encabezado de DuE sin tocar una línea de código (ver RUTA_PLANTILLA).

La plantilla tiene el cuerpo VACÍO a propósito: si tuviera texto, cada acta
empezaría con ese texto. Solo lleva el encabezado y el pie.

Al logo se le hacen dos cosas:
  1. Se recorta el margen (el original es 779x499 y casi todo es fondo).
  2. El fondo gris (218) se pasa a blanco, para que en el encabezado de un
     documento no quede un recuadro gris flotando.

Necesita Pillow y python-docx:
    .venv\\Scripts\\python.exe -m pip install pillow
"""
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt, RGBColor
from PIL import Image, ImageChops

CARPETA = Path("plantillas")
LOGO_ORIGINAL = CARPETA / "DUE_G.jpg"
LOGO_LIMPIO = CARPETA / "logo_encabezado.png"
PLANTILLA = CARPETA / "acta.docx"

MARGEN = 12          # píxeles de aire alrededor del logo recortado
ANCHO_EN_CM = 3.6    # tamaño del logo en el encabezado
GRIS = RGBColor(0x80, 0x80, 0x80)


def limpiar_logo(origen: Path, destino: Path) -> tuple[int, int]:
    """Recorta el margen del logo y pasa el fondo a blanco. Devuelve el tamaño final."""
    imagen = Image.open(origen).convert("L")

    # El fondo es el color de la esquina. Se arma una imagen con la diferencia
    # contra ese color: lo que no es fondo queda distinto de cero, y getbbox()
    # da el rectángulo que lo contiene.
    fondo = imagen.getpixel((0, 0))
    diferencia = ImageChops.difference(imagen, Image.new("L", imagen.size, fondo))
    caja = diferencia.getbbox()
    if caja:
        izq, arriba, der, abajo = caja
        imagen = imagen.crop((max(izq - MARGEN, 0), max(arriba - MARGEN, 0),
                              min(der + MARGEN, imagen.width), min(abajo + MARGEN, imagen.height)))

    # Todo lo que es casi fondo (claro) pasa a blanco puro; el logo queda igual.
    limite = fondo - 15
    imagen = imagen.point(lambda valor: 255 if valor >= limite else valor)

    imagen.convert("RGB").save(destino, "PNG")
    return imagen.size


def armar_plantilla() -> None:
    documento = Document()

    encabezado = documento.sections[0].header
    parrafo = encabezado.paragraphs[0]
    parrafo.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    from docx.shared import Cm
    parrafo.add_run().add_picture(str(LOGO_LIMPIO), width=Cm(ANCHO_EN_CM))

    pie = documento.sections[0].footer.paragraphs[0]
    pie.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = pie.add_run("DuE Ingeniería Comercial · Documento generado automáticamente")
    run.font.size = Pt(8)
    run.font.color.rgb = GRIS

    # El cuerpo queda vacío: lo llena app/documentos.py en cada acta.
    documento.save(PLANTILLA)


def main() -> None:
    if not LOGO_ORIGINAL.is_file():
        raise SystemExit(f"Falta el logo: {LOGO_ORIGINAL}")
    ancho, alto = limpiar_logo(LOGO_ORIGINAL, LOGO_LIMPIO)
    armar_plantilla()
    print(f"Logo recortado: {ancho}x{alto} px -> {LOGO_LIMPIO}")
    print(f"Plantilla lista: {PLANTILLA} ({PLANTILLA.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
