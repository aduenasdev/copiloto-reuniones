"""Idiomas del panel (spec `idiomas`, ADR 0008)."""

from __future__ import annotations

import ast
import string
import sys
from dataclasses import fields
from pathlib import Path

import pytest

from meeting_copilot.core.model import Component, DeviceKind, EngineKind, Notice, NoticeCode
from meeting_copilot.ui.i18n import DEFAULT, LANGUAGES, choose, discover
from meeting_copilot.ui.i18n.notices import RENDERERS, render
from meeting_copilot.ui.i18n.texts import Texts, plural

UI = Path(__file__).resolve().parents[1] / "src" / "meeting_copilot" / "ui"
VISIBLE_SETTERS = frozenset(
    {
        "setText",
        "setToolTip",
        "setWindowTitle",
        "setPlaceholderText",
        "setTitle",
        "setStatusTip",
        "setWhatsThis",
        "setHeaderLabels",
        "addItem",
        "addItems",
        "addButton",
        "showMessage",
        "notify",
        "QLabel",
        "QPushButton",
        "QToolButton",
        "QCheckBox",
        "QRadioButton",
        "QGroupBox",
        "QAction",
        "QMessageBox",
    }
)


def fields_of(text: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(text) if name is not None}


def test_idiomas_hay_ingles_y_espanol() -> None:
    assert {"en", "es"} <= set(LANGUAGES)
    assert DEFAULT == "en"
    assert LANGUAGES["es"].language_name == "Español"


@pytest.mark.parametrize("code", sorted(LANGUAGES))
def test_idiomas_parametros_iguales_al_ingles_y_sin_vacios(code: str) -> None:
    english, texts = LANGUAGES["en"], LANGUAGES[code]
    problems: list[str] = []
    for field in fields(Texts):
        value = getattr(texts, field.name)
        if not value.strip():
            problems.append(f"{code}.{field.name}: vacío")
        elif fields_of(value) != fields_of(getattr(english, field.name)):
            problems.append(f"{code}.{field.name}: parámetros {sorted(fields_of(value))}")
    assert not problems, problems


def test_idiomas_un_parametro_distinto_se_detecta() -> None:
    assert fields_of("transcribiendo ({segundos} s)") != fields_of("transcribing ({seconds} s)")


@pytest.mark.parametrize(
    ("preferred", "system", "expected"),
    [
        ("system", ["es-ES"], "es"),
        ("system", ["es_MX", "en-US"], "es"),
        ("system", ["de-DE"], "en"),
        ("system", ["de-DE", "es-ES"], "es"),
        ("system", [], "en"),
        ("es", ["en-US"], "es"),
        ("fr", ["es-ES"], "es"),  # un idioma guardado que ya no está: como el sistema
    ],
)
def test_idiomas_eleccion(preferred: str, system: list[str], expected: str) -> None:
    assert choose(preferred, system) == expected


def test_idiomas_un_idioma_nuevo_es_un_fichero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    package = tmp_path / "idiomas_prueba"
    package.mkdir()
    (package / "__init__.py").write_text("", encoding="utf-8")
    spanish = (UI / "i18n" / "es.py").read_text(encoding="utf-8")
    (package / "fr.py").write_text(
        spanish.replace('language_name="Español"', 'language_name="Français"'), encoding="utf-8"
    )
    (package / "es.py").write_text(spanish, encoding="utf-8")
    (package / "ayuda.py").write_text("NADA = 1\n", encoding="utf-8")  # sin TEXTS: no es idioma
    (package / "sub").mkdir()
    (package / "sub" / "__init__.py").write_text("", encoding="utf-8")
    monkeypatch.setattr(sys, "path", [str(tmp_path), *sys.path])
    found = discover([str(package)], "idiomas_prueba")
    assert list(found) == ["es", "fr"]
    assert found["fr"].language_name == "Français"
    assert choose("system", ["fr-FR"], found) == "fr"


def sample(code: NoticeCode) -> Notice:
    params = {
        NoticeCode.SOURCE_SILENT: {"speaker": "otros"},
        NoticeCode.COMPONENT_FAILED: {"component": Component.DETECTOR.value, "error": "ValueError"},
        NoticeCode.DEVICE_MISSING: {"kind": DeviceKind.SALIDA.value, "name": "Altavoces"},
        NoticeCode.DEVICE_FAILED: {"kind": DeviceKind.MICROFONO.value, "name": "Mic", "error": "E"},
        NoticeCode.AUDIO_UNAVAILABLE: {},
        NoticeCode.ENGINE_MISSING: {"engine": EngineKind.RECOGNIZER.value, "name": "silero"},
        NoticeCode.MODEL_MISSING: {"name": "parakeet-v3", "command": "just modelos descargar"},
    }
    return Notice(code, params[code])


def test_idiomas_cada_codigo_tiene_texto() -> None:
    assert set(RENDERERS) == set(NoticeCode), set(NoticeCode) - set(RENDERERS)


@pytest.mark.parametrize("code", sorted(LANGUAGES))
@pytest.mark.parametrize("notice_code", list(NoticeCode))
def test_idiomas_avisos_en_cada_idioma(code: str, notice_code: NoticeCode) -> None:
    text = render(LANGUAGES[code], sample(notice_code))
    assert text.strip()
    assert "{" not in text


def test_idiomas_fuente_silenciada_en_ingles() -> None:
    text = render(LANGUAGES["en"], Notice(NoticeCode.SOURCE_SILENT, {"speaker": "otros"}))
    assert text.startswith("Others only delivers absolute silence")
    spanish = render(LANGUAGES["es"], Notice(NoticeCode.SOURCE_SILENT, {"speaker": "yo"}))
    assert spanish.startswith("Yo solo entrega silencio absoluto")


@pytest.mark.parametrize(
    ("notice", "expected"),
    [
        (
            Notice(NoticeCode.DEVICE_MISSING, {"kind": "micrófono", "name": ""}),
            "No hay ningún micr",
        ),
        (
            Notice(NoticeCode.DEVICE_MISSING, {"kind": "salida", "name": ""}),
            "No hay ninguna salida",
        ),
        (Notice(NoticeCode.DEVICE_MISSING, {"kind": "salida", "name": "X"}), "La salida «X»"),
        (
            Notice(NoticeCode.DEVICE_FAILED, {"kind": "salida", "name": "X", "error": "E"}),
            "la salida",
        ),
        (Notice(NoticeCode.SOURCE_SILENT, {"speaker": "raro"}), "raro solo"),
        (Notice(NoticeCode.COMPONENT_FAILED, {"component": "x", "error": "E"}), "x ha fallado"),
        (Notice(NoticeCode.ENGINE_MISSING, {"engine": "x", "name": "y"}), "ningún x llamado «y»"),
        (
            Notice(NoticeCode.ENGINE_MISSING, {"engine": "recognizer", "name": "y"}),
            "motor de voz",
        ),
    ],
)
def test_idiomas_avisos_con_genero_y_valores_raros(notice: Notice, expected: str) -> None:
    assert expected in render(LANGUAGES["es"], notice)


def test_idiomas_plurales() -> None:
    t = LANGUAGES["es"]
    assert plural(1, t.phrases_one, t.phrases_other) == "1 frase"
    assert plural(0, t.phrases_one, t.phrases_other) == "0 frases"
    assert plural(42, t.phrases_one, t.phrases_other) == "42 frases"


def hand_written(source: str) -> list[int]:
    """Líneas con un texto visible escrito en el código en vez de salir de `Texts`."""
    found: list[int] = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
        if name not in VISIBLE_SETTERS:
            continue
        for arg in [*node.args, *(k.value for k in node.keywords)]:
            if _has_letters(arg):
                found.append(node.lineno)
                break
    return found


def _has_letters(node: ast.AST) -> bool:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return any(c.isalpha() for c in node.value)
    if isinstance(node, ast.JoinedStr):
        return any(_has_letters(v) for v in node.values if isinstance(v, ast.Constant))
    if isinstance(node, (ast.List, ast.Tuple)):
        return any(_has_letters(e) for e in node.elts)
    return False


def test_idiomas_detecta_textos_escritos_a_mano() -> None:
    assert hand_written('button.setText("Start")\n') == [1]
    assert hand_written('x = 1\nQLabel(f"Hola {n}", self)\n') == [2]
    assert hand_written('tree.setHeaderLabels(["Fecha", t.col_title])\n') == [1]
    assert hand_written("button.setText(t.start)\nlabel.setText('- ' + t.listening)\n") == []
    assert hand_written('label.setText("")\nlabel.setObjectName("muted")\n') == []


def test_idiomas_la_interfaz_no_escribe_textos_a_mano() -> None:
    offenders = {
        f"{path.relative_to(UI)}:{line}"
        for path in sorted(UI.rglob("*.py"))
        if "i18n" not in path.parts
        for line in hand_written(path.read_text(encoding="utf-8"))
    }
    assert not offenders, f"Textos visibles escritos a mano: {sorted(offenders)}"


@pytest.mark.parametrize("code", sorted(LANGUAGES))
def test_idiomas_la_fuente_tiene_todos_los_caracteres(qapp: object, code: str) -> None:
    """Atkinson Hyperlegible Next no tiene «●» ni «↓»: un texto con ellos saldría con cajas."""
    from importlib.resources import files  # noqa: PLC0415

    from PySide6.QtGui import QRawFont  # noqa: PLC0415

    font = QRawFont(
        (files("meeting_copilot.ui") / "fonts" / "AtkinsonHyperlegibleNext.ttf").read_bytes(), 12
    )
    missing = {
        f"{field.name}: {char!r}"
        for field in fields(Texts)
        if not field.name.startswith("notify_")  # las notificaciones usan la fuente de Windows
        for char in getattr(LANGUAGES[code], field.name)
        if not char.isspace() and not font.supportsCharacter(ord(char))
    }
    assert not missing, sorted(missing)


@pytest.mark.parametrize("code", sorted(LANGUAGES))
def test_idiomas_modelo_que_falta_en_el_exe(code: str, monkeypatch: pytest.MonkeyPatch) -> None:
    notice = sample(NoticeCode.MODEL_MISSING)
    assert "just" in render(LANGUAGES[code], notice)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    text = render(LANGUAGES[code], notice)
    assert ".zip" in text
    assert "parakeet-v3" in text
    assert "just" not in text
