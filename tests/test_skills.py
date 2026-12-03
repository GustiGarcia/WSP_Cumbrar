"""Tests de la lectura de skills (archivos .md con encabezado)."""
import pytest

from app.skills import cargar_skills, leer_skill, separar_encabezado


def escribir(carpeta, nombre, contenido):
    (carpeta / nombre).write_text(contenido, encoding="utf-8")


def test_separa_encabezado_e_instrucciones():
    datos, cuerpo = separar_encabezado("---\nnombre: perfil\ndescripcion: Arma perfiles\n---\nInstrucciones")
    assert datos == {"nombre": "perfil", "descripcion": "Arma perfiles"}
    assert cuerpo == "Instrucciones"


def test_sin_encabezado_todo_es_instrucciones():
    assert separar_encabezado("Solo texto") == ({}, "Solo texto")


def test_carga_skills_con_valores_por_defecto(tmp_path):
    escribir(tmp_path, "perfil.md", "---\nnombre: Perfil\ndescripcion: Perfiles\n---\nReglas")
    escribir(tmp_path, "reunion.md", "---\ndescripcion: Reuniones\ncomando: resumen\nbusqueda_web: no\n---\nReglas 2")
    escribir(tmp_path, "notas.txt", "esto no es una skill")

    skills = cargar_skills(str(tmp_path))

    assert list(skills) == ["perfil", "reunion"]          # solo los .md
    assert skills["perfil"].comando == "/perfil"           # comando por defecto
    assert skills["perfil"].busqueda_web is True           # busca por defecto
    assert skills["reunion"].comando == "/resumen"         # se agrega la "/"
    assert skills["reunion"].busqueda_web is False


def test_skill_vacia_se_ignora_y_las_demas_siguen(tmp_path):
    escribir(tmp_path, "vacia.md", "---\nnombre: vacia\n---\n")
    escribir(tmp_path, "ok.md", "Reglas")
    assert list(cargar_skills(str(tmp_path))) == ["ok"]


def test_carpeta_sin_skills_da_error_claro(tmp_path):
    with pytest.raises(ValueError, match="No hay skills"):
        cargar_skills(str(tmp_path))
    with pytest.raises(FileNotFoundError, match="CARPETA_SKILLS"):
        cargar_skills(str(tmp_path / "no_existe"))


def test_las_skills_del_proyecto_cargan_bien():
    skills = cargar_skills("skills")
    assert {"perfil", "reunion", "general", "competencia", "contenido", "plan", "copy"} <= set(skills)
    assert skills["reunion"].busqueda_web is False
    assert skills["competencia"].busqueda_web is True


def test_las_skills_del_proyecto_tienen_descripcion_y_comandos_distintos():
    skills = cargar_skills("skills").values()
    assert all(s.descripcion for s in skills)              # la IA elige por la descripción
    comandos = [s.comando for s in skills]
    assert len(comandos) == len(set(comandos))             # sin comandos repetidos


def test_la_skill_puede_pedir_que_se_saquen_tareas(tmp_path):
    # "tareas: si" hace que esa skill arme la lista de tareas y los links al calendario.
    archivo = tmp_path / "reunion.md"
    archivo.write_text("---\nnombre: reunion\ndescripcion: x\ntareas: si\n---\nReglas", encoding="utf-8")
    assert leer_skill(archivo).tareas is True


def test_por_defecto_una_skill_no_saca_tareas(tmp_path):
    archivo = tmp_path / "copy.md"
    archivo.write_text("---\nnombre: copy\ndescripcion: x\n---\nReglas", encoding="utf-8")
    assert leer_skill(archivo).tareas is False


# ---------- Ficha de la consultora y lista de comandos ----------

def ficha_de_prueba(tmp_path, texto):
    archivo = tmp_path / "ficha.md"
    archivo.write_text(texto, encoding="utf-8")
    return str(archivo)


def test_la_ficha_se_suma_a_todas_las_skills(tmp_path):
    carpeta = tmp_path / "skills"
    carpeta.mkdir()
    escribir(carpeta, "a.md", "---\nnombre: a\n---\nReglas A")
    escribir(carpeta, "b.md", "---\nnombre: b\n---\nReglas B")
    ficha = ficha_de_prueba(tmp_path, "DuE hace marketing digital")

    skills = cargar_skills(str(carpeta), ficha)

    for skill in skills.values():
        assert "DuE hace marketing digital" in skill.instrucciones
        assert "Contexto: la consultora" in skill.instrucciones


def test_sin_ficha_las_instrucciones_quedan_igual(tmp_path):
    escribir(tmp_path, "a.md", "---\nnombre: a\n---\nReglas A")
    assert cargar_skills(str(tmp_path), str(tmp_path / "no_existe.md"))["a"].instrucciones == "Reglas A"
    assert cargar_skills(str(tmp_path))["a"].instrucciones == "Reglas A"


def test_los_comentarios_de_la_ficha_no_van_a_la_ia(tmp_path):
    from app.skills import leer_ficha
    ficha = ficha_de_prueba(tmp_path, "# Ficha\n<!-- ayuda para quien edita -->\nDuE\n<!--\notra\nayuda\n-->\nMendoza")
    contenido = leer_ficha(ficha)
    assert "<!--" not in contenido and "ayuda" not in contenido
    assert "DuE" in contenido and "Mendoza" in contenido


def test_una_ficha_muy_larga_se_corta(tmp_path):
    from app.skills import MAXIMO_FICHA, leer_ficha
    assert len(leer_ficha(ficha_de_prueba(tmp_path, "x" * (MAXIMO_FICHA + 500)))) == MAXIMO_FICHA


def test_la_marca_se_reemplaza_por_la_lista_de_comandos(tmp_path):
    escribir(tmp_path, "general.md", "---\nnombre: general\ndescripcion: Todo\n---\nSé hacer:\n{{SKILLS_DISPONIBLES}}")
    escribir(tmp_path, "perfil.md", "---\nnombre: perfil\ndescripcion: Perfiles de empresas\n---\nReglas")

    general = cargar_skills(str(tmp_path))["general"].instrucciones

    assert "{{SKILLS_DISPONIBLES}}" not in general
    assert "- /perfil: Perfiles de empresas" in general and "- /general: Todo" in general


def test_la_skill_general_del_proyecto_lista_los_comandos_reales():
    general = cargar_skills("skills")["general"].instrucciones
    assert "{{SKILLS_DISPONIBLES}}" not in general
    assert "/perfil" in general and "/reunion" in general and "/ayuda" in general
    assert "DuE Consultora" in general
