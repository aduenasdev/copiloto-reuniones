"""Empaquetado del `.exe` (spec `ejecutable`), con PyInstaller sustituido por uno falso."""

from __future__ import annotations

import struct
import zipfile
from pathlib import Path

import pytest
from tests.test_models import TINY, write_model

from scripts import empaquetar as emp

APP = emp.NAME


def fake_builder(dist: Path, work: Path, icon: Path | None) -> None:
    app = dist / APP
    (app / "_internal").mkdir(parents=True)
    (app / f"{APP}.exe").write_bytes(b"MZ falso")
    (app / "_internal" / "lib.dll").write_bytes(b"dll")
    for name in emp.METADATA:
        (app / "_internal" / f"{name}-1.0.dist-info").mkdir()
    assert work.is_dir()
    assert icon is not None


def fake_icon(target: Path) -> Path:
    target.write_bytes(emp.ico_from_png(b"\x89PNG falso"))
    return target


def build(tmp_path: Path, models: Path, builder: emp.Builder = fake_builder) -> Path:
    return emp.build(
        tmp_path / "dist",
        specs=[TINY],
        models=models,
        tools=emp.Tools(builder, fake_icon),
        version="9.9.9",
    )


def test_empaquetar_carpeta_y_zip(tmp_path: Path) -> None:
    models = tmp_path / "modelos-locales"
    write_model(models)
    target = build(tmp_path, models)
    assert target.name == "Copiloto-de-reuniones-9.9.9-windows.zip"
    app = tmp_path / "dist" / APP
    copied = app / "modelos" / TINY.id / TINY.revision
    assert sorted(p.name for p in copied.iterdir()) == ["config.json", "modelo.onnx"]
    licenses = (app / "LICENCIAS.txt").read_text(encoding="utf-8")
    assert "NVIDIA" in licenses
    assert "CC-BY-4.0" in licenses
    assert "Silero" in licenses
    assert "9.9.9" in (app / "LEEME.txt").read_text(encoding="utf-8")
    with zipfile.ZipFile(target) as archive:
        names = set(archive.namelist())
    assert f"{APP}/{APP}.exe" in names
    assert f"{APP}/modelos/{TINY.id}/{TINY.revision}/modelo.onnx" in names
    assert f"{APP}/LICENCIAS.txt" in names
    assert any(name.startswith(f"{APP}/OFL-") for name in names)
    for library in emp.LIBRARIES:
        assert any(name.startswith(f"{APP}/licencias/{library}/") for name in names), library
    assert "licenses_LICENSE.txt" in {p.name for p in (app / "licencias" / "numpy").iterdir()}


class NoLicenseDist:
    files: list[Path] = []  # noqa: RUF012 - una sola instancia, en la prueba


def test_empaquetar_libreria_sin_licencia(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(emp.metadata, "distribution", lambda _name: NoLicenseDist())  # type: ignore[arg-type]
    with pytest.raises(emp.PackagingError, match="sinlicencia"):
        emp.copy_library_licenses(tmp_path, ["sinlicencia"])


def test_empaquetar_vuelve_a_empezar_limpio(tmp_path: Path) -> None:
    models = tmp_path / "modelos-locales"
    write_model(models)
    build(tmp_path, models)
    stale = tmp_path / "dist" / APP / "sobra.txt"
    stale.write_text("de la vez anterior", encoding="utf-8")
    build(tmp_path, models)
    assert not stale.exists()


def test_empaquetar_fallido_borra_el_zip_anterior(tmp_path: Path) -> None:
    old = tmp_path / "dist" / "Copiloto-de-reuniones-9.9.9-windows.zip"
    old.parent.mkdir()
    old.write_bytes(b"de la vez anterior")
    with pytest.raises(emp.PackagingError):
        build(tmp_path, tmp_path / "vacia")
    assert not old.exists()


def test_empaquetar_receta_sin_librerias_que_no_se_usan() -> None:
    recipe = emp.SPEC.read_text(encoding="utf-8")
    for module in ("numpy.f2py", "yaml", "charset_normalizer"):
        assert f'"{module}"' in recipe


def test_empaquetar_modelo_que_falta(tmp_path: Path) -> None:
    with pytest.raises(emp.PackagingError, match="just modelos descargar diminuto"):
        build(tmp_path, tmp_path / "vacia")
    assert not list((tmp_path / "dist").glob("*"))


def test_empaquetar_hash_que_no_cuadra(tmp_path: Path) -> None:
    models = tmp_path / "modelos-locales"
    folder = write_model(models)
    onnx = folder / "modelo.onnx"
    onnx.write_bytes(bytes(len(onnx.read_bytes())))  # mismo tamaño, otro contenido
    with pytest.raises(emp.PackagingError, match="SHA-256"):
        build(tmp_path, models)
    assert not list(tmp_path.rglob("*.zip"))


def test_empaquetar_copia_que_no_cuadra(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    models = tmp_path / "modelos-locales"
    write_model(models)

    def broken_copy(source: Path, target: Path) -> None:
        target.write_bytes(b"x")

    monkeypatch.setattr(emp.shutil, "copy2", broken_copy)
    with pytest.raises(emp.PackagingError, match="copias"):
        build(tmp_path, models)
    assert not list(tmp_path.rglob("*.zip"))


def test_empaquetar_pyinstaller_sin_exe(tmp_path: Path) -> None:
    models = tmp_path / "modelos-locales"
    write_model(models)

    def empty_builder(dist: Path, work: Path, icon: Path | None) -> None:
        (dist / APP).mkdir(parents=True)

    with pytest.raises(emp.PackagingError, match=r"\.exe"):
        build(tmp_path, models, empty_builder)


def test_empaquetar_sin_metadatos_de_onnx_asr(tmp_path: Path) -> None:
    models = tmp_path / "modelos-locales"
    write_model(models)

    def no_metadata(dist: Path, work: Path, icon: Path | None) -> None:
        (dist / APP / "_internal").mkdir(parents=True)
        (dist / APP / f"{APP}.exe").write_bytes(b"MZ falso")

    with pytest.raises(emp.PackagingError, match="onnx_asr"):
        build(tmp_path, models, no_metadata)
    assert not list(tmp_path.rglob("*.zip"))


def test_empaquetar_receta_con_metadatos_de_onnx_asr() -> None:
    assert 'copy_metadata("onnx-asr")' in emp.SPEC.read_text(encoding="utf-8")


def test_empaquetar_icono_ico() -> None:
    png = b"\x89PNG datos"
    ico = emp.ico_from_png(png)
    reserved, kind, count = struct.unpack("<HHH", ico[:6])
    assert (reserved, kind, count) == (0, 1, 1)
    width, height, *_rest, size, offset = struct.unpack("<BBBBHHII", ico[6:22])
    assert (width, height) == (0, 0)  # 256
    assert (size, offset) == (len(png), 22)
    assert ico[22:] == png
    assert emp.ico_from_png(png, 48)[6] == 48


def test_empaquetar_receta_sin_descarga() -> None:
    recipe = emp.SPEC.read_text(encoding="utf-8")
    for module in (
        "meeting_copilot.adapters.models.download",
        "meeting_copilot.adapters.models.cli",
        "huggingface_hub",
    ):
        assert f'"{module}"' in recipe
    assert "console=False" in recipe
