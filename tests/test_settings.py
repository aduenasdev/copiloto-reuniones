"""Configuración en TOML (spec `configuracion`, ADR 0007)."""

from __future__ import annotations

import logging
from dataclasses import replace
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from meeting_copilot.adapters.settings import toml_file
from meeting_copilot.adapters.settings.fake import InMemorySettings
from meeting_copilot.adapters.settings.toml_file import TomlSettings
from meeting_copilot.core.errors import SettingsError
from meeting_copilot.core.model import NO_GENERATOR, Settings, ThemeChoice

BASE = Settings("Mic", "Altavoces", "fake", "fake", Path("Reuniones"))


def test_settings_ruta_por_defecto(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert TomlSettings().path == tmp_path / "meeting-copilot" / "config.toml"
    monkeypatch.delenv("APPDATA")
    assert toml_file.default_path().parts[-4:] == (
        "AppData",
        "Roaming",
        "meeting-copilot",
        "config.toml",
    )


def test_settings_ida_y_vuelta_y_contenido(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    store = TomlSettings(tmp_path / "sub" / "config.toml")
    value = Settings(
        'Mic "Realtek(R)" \\ 1',
        "Altavoces\tcon tab",
        "fake",
        "fake",
        tmp_path / "Copiloto de reuniones",
        ThemeChoice.LIGHT,
        "es",
        always_on_top=False,
    )
    store.save(value)
    assert store.load() == value
    text = store.path.read_text(encoding="utf-8")
    assert 'theme = "light"' in text
    assert "always_on_top = false" in text
    assert [p.name for p in store.path.parent.iterdir()] == ["config.toml"]
    assert "Configuración guardada" in caplog.text


_VALUE = st.text(st.characters(exclude_categories=("Cs",)), max_size=30)


@settings(max_examples=60, deadline=None)
@given(mic=_VALUE, out=_VALUE, folder=_VALUE.filter(lambda f: f.strip() != ""), top=st.booleans())
def test_settings_valores_raros(mic: str, out: str, folder: str, top: bool) -> None:
    value = Settings(mic, out, "fake", "fake", Path(folder), always_on_top=top)
    parsed = toml_file.parse(toml_file.render(value))
    assert (parsed.microphone, parsed.output, parsed.always_on_top) == (mic, out, top)
    assert parsed.folder == Path(folder)


def test_settings_sin_fichero(tmp_path: Path) -> None:
    assert TomlSettings(tmp_path / "config.toml").load() is None


@pytest.mark.parametrize(
    ("text", "error"),
    [
        ("microphone = ", "TOML válido"),
        ('microphone = "x"\n', "«output»"),
        (toml_file.render(BASE).replace('theme = "system"', 'theme = "rosa"'), "tema"),
        (toml_file.render(BASE).replace("always_on_top = true", 'always_on_top = "sí"'), "always"),
        (toml_file.render(BASE).replace('folder = "Reuniones"', 'folder = "  "'), "vacía"),
    ],
)
def test_settings_fichero_roto(tmp_path: Path, text: str, error: str) -> None:
    path = tmp_path / "config.toml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(SettingsError, match=error):
        TomlSettings(path).load()


def test_settings_fichero_ilegible(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_bytes(b"\xff\xfe\x00")
    with pytest.raises(SettingsError, match="No se pudo leer"):
        TomlSettings(path).load()


def test_settings_idioma_vacio_es_el_del_sistema() -> None:
    text = toml_file.render(BASE).replace('language = "system"', 'language = ""')
    assert toml_file.parse(text).language == "system"


def test_settings_si_falla_al_guardar_no_deja_temporales(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(self: Path, target: Path) -> Path:
        raise OSError

    monkeypatch.setattr(Path, "replace", broken)
    with pytest.raises(OSError):
        TomlSettings(tmp_path / "config.toml").save(BASE)
    assert list(tmp_path.iterdir()) == []


def test_settings_falso_roto() -> None:
    store = InMemorySettings(broken=True)
    with pytest.raises(SettingsError):
        store.load()
    store.save(BASE)
    assert store.load() == BASE
    assert store.saves == 1


def test_settings_carpeta_documentos() -> None:
    assert toml_file.documents_folder().is_absolute()


def test_settings_modelo_de_texto_ida_y_vuelta(tmp_path: Path) -> None:
    store = TomlSettings(tmp_path / "config.toml")
    store.save(replace(BASE, generator="qwen3.5-4b"))
    loaded = store.load()
    assert loaded is not None
    assert loaded.generator == "qwen3.5-4b"


def test_settings_de_antes_sin_modelo_de_texto_es_ninguno() -> None:
    text = toml_file.render(BASE).replace('generator = "none"\n', "")
    assert "generator" not in text
    assert toml_file.parse(text).generator == NO_GENERATOR


@pytest.mark.parametrize("value", ["3", '""', '"  "'])
def test_settings_modelo_de_texto_raro(value: str) -> None:
    text = toml_file.render(BASE).replace('generator = "none"', f"generator = {value}")
    with pytest.raises(SettingsError, match="modelo de texto"):
        toml_file.parse(text)
