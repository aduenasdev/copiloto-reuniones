"""`just ejecutable`: el `.exe` de Windows con los modelos dentro, y su `.zip` (spec `ejecutable`).

1. Comprueba que los modelos del catálogo están en la carpeta local y que cuadran sus SHA-256.
2. Hace el icono `.ico` a partir de `ui/icons/app.svg`.
3. Construye con PyInstaller (`packaging/copiloto.spec`) en `dist\\Copiloto de reuniones\\`.
4. Copia los modelos a `modelos\\` junto al `.exe` y vuelve a comprobar los SHA-256 de las copias.
5. Añade las licencias y las atribuciones, y crea el `.zip`.

Si falta un modelo o un hash no cuadra, falla antes de crear el `.zip`. No usa la red.
"""

from __future__ import annotations

import argparse
import os
import shutil
import struct
import subprocess
import sys
import zipfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path

from meeting_copilot import __version__
from meeting_copilot.adapters.models.catalog import CATALOG, ModelSpec
from meeting_copilot.adapters.models.store import BUNDLED_DIR, model_dir, models_root, verify

ROOT = Path(__file__).resolve().parents[1]
NAME = "Copiloto de reuniones"
SPEC = ROOT / "packaging" / "copiloto.spec"
ICON_SIZE = 256
FONTS = ROOT / "src" / "meeting_copilot" / "ui" / "fonts"

LICENSES = """Copiloto de reuniones {version}

Funciona 100 % en local: ni el audio ni el texto salen del equipo. No graba audio, y la
transcripción solo se guarda cuando se pulsa Guardar.

Modelos incluidos en la carpeta «modelos»
-----------------------------------------

- «Parakeet TDT 0.6B v3», de NVIDIA, con licencia CC-BY-4.0
  (https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3). Se incluye la conversión a ONNX int8 de
  istupakov (https://huggingface.co/istupakov/parakeet-tdt-0.6b-v3-onnx), sin otros cambios.
  Licencia: https://creativecommons.org/licenses/by/4.0/
- «Silero VAD», de Silero Team, con licencia MIT (https://github.com/snakers4/silero-vad). Su
  licencia está en la carpeta del modelo (LICENSE.txt).

Fuentes
-------

- Sora y Atkinson Hyperlegible Next, con licencia SIL OFL 1.1: ver los ficheros OFL-*.txt.

Librerías
---------

PySide6 / Qt 6 (LGPL-3.0), onnxruntime (MIT), onnx-asr (MIT), PyAudioWPatch (MIT) y numpy (BSD).
Sus avisos de copyright y licencias están en la carpeta «licencias», uno por librería.
Qt se usa como librería, sin modificar, con licencia LGPL-3.0
(https://www.gnu.org/licenses/lgpl-3.0.txt); sus DLL están en la carpeta «_internal» y se
pueden sustituir por otras de la misma versión.
"""

# Librerías que van dentro del `.exe` y cuyos avisos de licencia hay que conservar.
LIBRARIES = ("PySide6_Essentials", "shiboken6", "onnxruntime", "onnx-asr", "PyAudioWPatch", "numpy")
LICENSE_WORDS = ("LICENSE", "LICENCE", "COPYING", "NOTICE")
METADATA = ("onnx_asr",)
"""Librerías que leen sus metadatos al importarse: sin su `.dist-info`, el `.exe` no las carga."""

README = """Copiloto de reuniones {version}

Abre «Copiloto de reuniones.exe». No hace falta instalar nada ni tener conexión.

- Yo: lo que entra por el micrófono. Otros: lo que suena por los altavoces o los auriculares.
- Usa auriculares en las llamadas: sin ellos, el micrófono recoge también a los demás.
- Al pulsar Parar te pregunta si guardas la transcripción, como Markdown, en
  Documentos\\Copiloto de reuniones (se cambia en Configuración).
- Cerrar la ventana no sale del programa: se queda en la bandeja del sistema. Para salir, clic
  derecho en su icono y Salir.

No borres ni muevas la carpeta «modelos»: tiene los modelos de voz.
"""


class PackagingError(Exception):
    """El paquete no se puede hacer: falta un modelo, un hash no cuadra o falla PyInstaller."""


Builder = Callable[[Path, Path, Path | None], None]
"""Construye con PyInstaller: (carpeta de salida, carpeta de trabajo, icono)."""


def check_models(specs: Sequence[ModelSpec], root: Path) -> None:
    problems = [problem for spec in specs for problem in verify(spec, root)]
    if problems:
        missing = " ".join(spec.id for spec in specs if verify(spec, root))
        msg = "\n".join(
            [*problems, f"Descárgalos o repáralos con: just modelos descargar {missing}"]
        )
        raise PackagingError(msg)


def ico_from_png(png: bytes, size: int = ICON_SIZE) -> bytes:
    """Un `.ico` con una sola imagen PNG dentro (Windows Vista o posterior lo admite)."""
    dimension = 0 if size >= 256 else size  # 0 quiere decir 256
    header = struct.pack("<HHH", 0, 1, 1)
    entry = struct.pack("<BBBBHHII", dimension, dimension, 0, 0, 1, 32, len(png), 6 + 16)
    return header + entry + png


def render_icon(target: Path) -> Path:  # pragma: no cover - necesita Qt con pantalla
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice  # noqa: PLC0415
    from PySide6.QtGui import QGuiApplication  # noqa: PLC0415

    from meeting_copilot.ui.icons import Icon, make_icon  # noqa: PLC0415

    _app = QGuiApplication.instance() or QGuiApplication(["empaquetar"])
    pixmap = make_icon(Icon.APP, "#2ecc8f").pixmap(ICON_SIZE, ICON_SIZE)
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    pixmap.save(buffer, "PNG")
    target.write_bytes(ico_from_png(bytes(data.data())))
    return target


def pyinstaller(dist: Path, work: Path, icon: Path | None) -> None:  # pragma: no cover - lento
    env = dict(os.environ)
    if icon is not None:
        env["COPILOTO_ICONO"] = str(icon)
    command = [sys.executable, "-m", "PyInstaller", str(SPEC), "--noconfirm"]
    command += ["--distpath", str(dist), "--workpath", str(work)]
    result = subprocess.run(command, env=env, check=False)
    if result.returncode != 0:
        msg = f"PyInstaller terminó con el código {result.returncode}."
        raise PackagingError(msg)


def check_metadata(app: Path, names: Sequence[str] = METADATA) -> None:
    """Cada librería de `METADATA` tiene que llevar su `.dist-info` en `_internal`."""
    missing = [name for name in names if not list((app / "_internal").glob(f"{name}-*.dist-info"))]
    if missing:
        msg = f"Al paquete le faltan los metadatos de: {', '.join(missing)}."
        raise PackagingError(msg)


def copy_models(specs: Sequence[ModelSpec], source: Path, app: Path) -> Path:
    """Copia cada modelo a `modelos\\<id>\\<revisión>\\` y comprueba otra vez las copias."""
    target = app / BUNDLED_DIR
    for spec in specs:
        folder = model_dir(spec, target)
        folder.mkdir(parents=True, exist_ok=True)
        for file in spec.files:
            shutil.copy2(model_dir(spec, source) / file.name, folder / file.name)
    problems = [problem for spec in specs for problem in verify(spec, target)]
    if problems:
        raise PackagingError("Las copias de los modelos no cuadran:\n" + "\n".join(problems))
    return target


def write_texts(app: Path, version: str) -> None:
    (app / "LICENCIAS.txt").write_text(LICENSES.format(version=version), encoding="utf-8")
    (app / "LEEME.txt").write_text(README.format(version=version), encoding="utf-8")
    for license_file in sorted(FONTS.glob("OFL-*.txt")):
        shutil.copy2(license_file, app / license_file.name)
    copy_library_licenses(app / "licencias")


def copy_library_licenses(target: Path, libraries: Sequence[str] = LIBRARIES) -> None:
    """Copia los ficheros de licencia que trae cada librería a `licencias\\<librería>\\`."""
    for name in libraries:
        dist = metadata.distribution(name)
        folder = target / name
        for file in dist.files or []:
            if any(word in file.name.upper() for word in LICENSE_WORDS):
                destination = folder / "_".join(file.parts[1:] or file.parts)
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(Path(str(dist.locate_file(file))), destination)
        if not folder.is_dir():
            msg = f"«{name}» no trae ningún fichero de licencia."
            raise PackagingError(msg)


def make_zip(app: Path, target: Path) -> Path:
    target.unlink(missing_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in sorted(app.rglob("*")):
            if path.is_file():
                archive.write(path, Path(app.name) / path.relative_to(app))
    return target


@dataclass(frozen=True)
class Tools:
    """Lo que construye de verdad; las pruebas lo sustituyen por algo rápido."""

    builder: Builder = pyinstaller
    icon: Callable[[Path], Path] = render_icon


def build(
    dist: Path,
    *,
    specs: Sequence[ModelSpec] | None = None,
    models: Path | None = None,
    tools: Tools | None = None,
    version: str = __version__,
) -> Path:
    """Hace la carpeta y el `.zip` en `dist` y devuelve el `.zip`."""
    tools = Tools() if tools is None else tools
    specs = list(CATALOG.values()) if specs is None else list(specs)
    source = models_root() if models is None else models
    target = dist / f"Copiloto-de-reuniones-{version}-windows.zip"
    target.unlink(missing_ok=True)  # si algo falla, que no quede el de una construcción anterior
    print("Comprobando los modelos…", flush=True)
    check_models(specs, source)
    work = dist.parent / "build"
    work.mkdir(parents=True, exist_ok=True)
    app = dist / NAME
    if app.exists():
        shutil.rmtree(app)
    print("Construyendo con PyInstaller…", flush=True)
    tools.builder(dist, work, tools.icon(work / "copiloto.ico"))
    if not (app / f"{NAME}.exe").is_file():
        msg = f"PyInstaller no dejó «{NAME}.exe» en {app}."
        raise PackagingError(msg)
    check_metadata(app)
    print("Copiando y comprobando los modelos…", flush=True)
    copy_models(specs, source, app)
    write_texts(app, version)
    print("Comprimiendo…", flush=True)
    return make_zip(app, target)


def main(argv: Sequence[str] | None = None) -> int:  # pragma: no cover - construye de verdad
    parser = argparse.ArgumentParser(
        prog="empaquetar", description="El .exe de Windows con los modelos dentro, y su .zip."
    )
    parser.add_argument("--salida", type=Path, default=ROOT / "dist", help="carpeta de salida")
    args = parser.parse_args(argv)
    try:
        target = build(Path(args.salida).resolve())
    except PackagingError as exc:
        print(f"No se pudo empaquetar:\n{exc}", file=sys.stderr)
        return 1
    size = target.stat().st_size / 1024**2
    print(f"Hecho: {target} ({size:.0f} MB)")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
