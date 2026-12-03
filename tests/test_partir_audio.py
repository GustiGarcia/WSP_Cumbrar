"""
Tests de los audios largos: partirlos en bloques, transcribirlos en paralelo
y avisar cuánto van a tardar. No se llama a ffmpeg ni a OpenAI de verdad.
"""
import asyncio
from types import SimpleNamespace as Obj

import pytest

import app.audio as audio
import app.partir_audio as partir_audio
from app.config import Configuracion
from app.ia.transcripcion import Segmento, Transcripcion, renombrar_hablantes, transcribir_en_bloques
from app.partir_audio import Bloque


def config(**cambios):
    valores = dict(_env_file=None, whatsapp_token="t", whatsapp_phone_number_id="1",
                   whatsapp_verify_token="v", modo_respuesta="ia", proveedor_ia="openai", openai_api_key="k")
    valores.update(cambios)
    return Configuracion(**valores)


# ---------- Etiquetas de hablante por bloque ----------

def test_el_primer_bloque_deja_las_etiquetas_como_estan():
    segmentos = [Segmento(0, "Hola", "A")]
    assert renombrar_hablantes(segmentos, 0) == segmentos


def test_los_demas_bloques_llevan_su_numero():
    # El "Hablante A" del bloque 2 no tiene por qué ser el mismo que el del bloque 1.
    segmentos = renombrar_hablantes([Segmento(0, "Hola", "A"), Segmento(1, "Chau", "B")], 1)
    assert [s.hablante for s in segmentos] == ["A2", "B2"]


def test_sin_hablantes_no_se_inventan_etiquetas():
    assert renombrar_hablantes([Segmento(0, "Hola", "")], 2)[0].hablante == ""


# ---------- Transcribir los bloques en paralelo ----------

def transcripcion_falsa(monkeypatch, por_bloque, orden=None):
    """Reemplaza la transcripción: cada bloque devuelve lo que diga por_bloque[indice]."""
    llamadas = []

    async def falsa(api_key, modelo, datos, extension, terminos=None):
        indice = int(datos.decode())
        llamadas.append(indice)
        if orden is not None:
            orden.append(("empieza", indice))
            await asyncio.sleep(0.01)
            orden.append(("termina", indice))
        return por_bloque[indice]

    monkeypatch.setattr("app.ia.transcripcion.transcribir_segmentos", falsa)
    return llamadas


def test_une_los_bloques_corriendo_los_tiempos(monkeypatch):
    transcripcion_falsa(monkeypatch, {
        0: ([Segmento(0.0, "Hola, soy Laura.", "A")], 240.0),
        1: ([Segmento(5.0, "Seguimos.", "A")], 120.0),
    })
    bloques = [Bloque(0, b"0"), Bloque(240, b"1")]

    t = asyncio.run(transcribir_en_bloques("k", "modelo-x", bloques, "mp3"))

    # El segundo bloque arranca en 240: su segmento de 5 s cae en 245 (04:05)
    assert t.texto == "Hablante A: Hola, soy Laura.\nHablante A2: Seguimos."
    assert "[04:05] Hablante A2: Seguimos." in t.texto_con_tiempos
    assert t.duracion_segundos == 360.0 and t.por_bloques is True and t.con_hablantes is True


def test_los_bloques_se_transcriben_de_a_tandas(monkeypatch):
    orden = []
    transcripcion_falsa(monkeypatch, {i: ([Segmento(0, f"texto {i}", "A")], 10.0) for i in range(4)}, orden)
    bloques = [Bloque(i * 240, str(i).encode()) for i in range(4)]

    asyncio.run(transcribir_en_bloques("k", "m", bloques, "mp3", en_paralelo=2))

    # Con 2 en paralelo, el tercer bloque no puede empezar antes de que termine alguno
    primeros_dos = [i for evento, i in orden[:2] if evento == "empieza"]
    assert len(primeros_dos) == 2
    assert orden.index(("empieza", 2)) > orden.index(("termina", 0))


def test_un_solo_bloque_no_se_marca_como_partido(monkeypatch):
    transcripcion_falsa(monkeypatch, {0: ([Segmento(0, "Hola", "A")], 60.0)})
    t = asyncio.run(transcribir_en_bloques("k", "m", [Bloque(0, b"0")], "mp3"))
    assert t.por_bloques is False


# ---------- Cuándo se parte el audio ----------

def preparar(monkeypatch, con_ffmpeg=True, parte_bien=True):
    """Simula ffmpeg y la transcripción; devuelve qué se llamó."""
    hechos = {"bloques": None, "entero": False}

    monkeypatch.setattr(audio, "hay_ffmpeg", lambda: con_ffmpeg)

    async def partir_falso(datos, extension, segundos):
        if not parte_bien:
            raise partir_audio.ErrorFfmpeg("ffmpeg falló")
        return [Bloque(0, b"a"), Bloque(segundos, b"b")]

    async def transcribir_falso(api_key, modelo, datos, extension, terminos=None):
        hechos["entero"] = True
        return Transcripcion("entero", False, 600.0)

    async def en_bloques_falso(api_key, modelo, bloques, extension, en_paralelo=3, terminos=None):
        hechos["bloques"] = len(bloques)
        return Transcripcion("partido", True, 600.0, por_bloques=True)

    monkeypatch.setattr(audio, "partir", partir_falso)
    monkeypatch.setattr(audio, "transcribir", transcribir_falso)
    monkeypatch.setattr(audio, "transcribir_en_bloques", en_bloques_falso)
    return hechos


def test_un_audio_largo_se_parte(monkeypatch):
    hechos = preparar(monkeypatch)
    t = asyncio.run(audio.transcribir_audio(config(), b"audio", "ogg", duracion=660))
    assert t.texto == "partido" and hechos["bloques"] == 2 and not hechos["entero"]


def test_un_audio_corto_va_entero(monkeypatch):
    hechos = preparar(monkeypatch)
    t = asyncio.run(audio.transcribir_audio(config(), b"audio", "ogg", duracion=120))
    assert t.texto == "entero" and hechos["bloques"] is None


def test_sin_ffmpeg_va_entero(monkeypatch):
    hechos = preparar(monkeypatch, con_ffmpeg=False)
    t = asyncio.run(audio.transcribir_audio(config(), b"audio", "ogg", duracion=660))
    assert t.texto == "entero" and hechos["bloques"] is None


def test_si_falla_al_partir_se_manda_entero(monkeypatch):
    hechos = preparar(monkeypatch, parte_bien=False)
    t = asyncio.run(audio.transcribir_audio(config(), b"audio", "ogg", duracion=660))
    assert t.texto == "entero" and hechos["bloques"] is None


def test_se_puede_desactivar_el_partido(monkeypatch):
    hechos = preparar(monkeypatch)
    t = asyncio.run(audio.transcribir_audio(config(audio_partir_desde_segundos=0), b"a", "ogg", duracion=3600))
    assert t.texto == "entero" and hechos["bloques"] is None


# ---------- Aviso con la duración y el tiempo estimado ----------

def test_el_aviso_dice_cuanto_dura_y_cuanto_tarda():
    aviso = audio.aviso_recibido(660, config())
    assert "11 min" in aviso and "resumen y el acta" in aviso


def test_sin_duracion_el_aviso_es_el_generico():
    assert audio.aviso_recibido(0, config()) == audio.MENSAJE_RECIBIDO


def test_partir_acorta_mucho_la_estimacion():
    c = config()
    con_bloques = audio.estimacion_segundos(660, c)
    sin_bloques = audio.estimacion_segundos(660, config(audio_partir_desde_segundos=0))
    assert con_bloques < sin_bloques / 2
    # 11 min en 3 bloques de 4 min, todos a la vez: ~4 min de audio por tanda
    assert 120 < con_bloques < 200


def test_un_audio_muy_largo_necesita_varias_tandas():
    # 40 min en bloques de 4 min = 10 bloques; de a 4, son 3 tandas
    c = config(audio_bloques_en_paralelo=4)
    assert audio.estimacion_segundos(2400, c) > audio.estimacion_segundos(960, c)


# ---------- ffmpeg ----------

def test_sin_ffmpeg_la_duracion_es_cero(monkeypatch):
    monkeypatch.setattr(partir_audio, "hay_ffmpeg", lambda: False)
    assert asyncio.run(partir_audio.duracion_de(b"audio", "ogg")) == 0.0


def test_si_ffprobe_falla_la_duracion_es_cero(monkeypatch):
    monkeypatch.setattr(partir_audio, "hay_ffmpeg", lambda: True)

    async def correr_roto(programa, *argumentos):
        raise partir_audio.ErrorFfmpeg("no se pudo leer el archivo")

    monkeypatch.setattr(partir_audio, "_correr", correr_roto)
    assert asyncio.run(partir_audio.duracion_de(b"audio", "ogg")) == 0.0


def test_partir_sin_ffmpeg_avisa(monkeypatch):
    monkeypatch.setattr(partir_audio, "hay_ffmpeg", lambda: False)
    with pytest.raises(partir_audio.ErrorFfmpeg, match="no está instalado"):
        asyncio.run(partir_audio.partir(b"audio", "ogg", 240))


# ---------- La nota del acta sobre los hablantes ----------

def test_el_acta_avisa_que_las_etiquetas_son_por_parte():
    from app.documentos import nota_hablantes
    partido = Transcripcion("x", True, 600.0, por_bloques=True)
    entero = Transcripcion("x", True, 60.0)

    assert "por partes" in nota_hablantes(partido) and "A2" in nota_hablantes(partido)
    assert "por partes" not in nota_hablantes(entero)
    # Con los nombres puestos no hace falta ninguna aclaración
    assert nota_hablantes(Transcripcion("x", True, 600.0, por_bloques=True, hablantes_con_nombre=True)) == ""


# ---------- Etiquetas raras en los cortes ----------

def test_una_etiqueta_rara_se_descarta():
    from app.ia.transcripcion import etiqueta_valida
    assert etiqueta_valida("A") == "A" and etiqueta_valida("B2") == "B2"
    assert etiqueta_valida("Laura") == "Laura"
    # En el corte entre bloques el modelo devolvió "@" para un pedazo de frase suelto
    assert etiqueta_valida("@") == "" and etiqueta_valida("") == "" and etiqueta_valida(None) == ""


def test_el_texto_sin_hablante_no_dice_Hablante():
    from app.ia.transcripcion import unir_por_hablante
    assert unir_por_hablante([Segmento(239.0, "pauta.", "")]) == "pauta."
