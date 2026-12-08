# Receta de PyInstaller del `.exe` de Windows (spec `ejecutable`). La usa `scripts/empaquetar.py`.
#
# Modo carpeta, sin consola. Los modelos no van aquí: `empaquetar.py` los copia después, verificados,
# a `modelos\` junto al `.exe`. El módulo de descarga y su orden no entran (sin red en el paquete).
# ruff: noqa
# pyright: basic

import os
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

NAME = "Copiloto de reuniones"
ROOT = Path(SPECPATH).parent  # noqa: F821 - lo define PyInstaller
ICON = os.environ.get("COPILOTO_ICONO")

# Lo que no entra: la descarga de modelos (red) y su orden, y librerías grandes que no se usan.
EXCLUDED = [
    "meeting_copilot.adapters.models.download",
    "meeting_copilot.adapters.models.cli",
    "meeting_copilot.adapters.models.__main__",
    "huggingface_hub",
    # Importaciones opcionales de numpy (`numpy.f2py`, `numpy.__config__`) que la aplicación no usa.
    "numpy.f2py",
    "yaml",
    "charset_normalizer",
    "tkinter",
    "unittest",
    "pydoc",
]

# `ui/i18n` descubre los idiomas recorriendo el paquete: hay que meter todos sus módulos.
HIDDEN = collect_submodules(
    "meeting_copilot", filter=lambda name: not any(name.startswith(x) for x in EXCLUDED)
)

a = Analysis(  # noqa: F821
    [str(ROOT / "packaging" / "lanzador.py")],
    pathex=[str(ROOT / "src")],
    # onnx-asr lee su versión de sus metadatos al importarse: sin ellos, Parakeet no carga.
    datas=[
        *collect_data_files("meeting_copilot"),
        *collect_data_files("onnx_asr"),
        *copy_metadata("onnx-asr"),
    ],
    hiddenimports=HIDDEN,
    excludes=EXCLUDED,
    noarchive=False,
)
pyz = PYZ(a.pure)  # noqa: F821
exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=NAME,
    console=False,
    icon=ICON,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name=NAME, upx=False)  # noqa: F821
