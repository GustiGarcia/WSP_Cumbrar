"""Tests de la lectura de skills (archivos .md con encabezado)."""
import pytest

from app.skills import cargar_skills, separar_encabezado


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
