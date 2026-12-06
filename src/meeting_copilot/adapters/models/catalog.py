"""Catálogo de modelos: repositorio, revisión exacta y ficheros con tamaño y SHA-256.

Cambiar de modelo o de revisión es un PR que se revisa (ADR 0006). Datos comprobados el
6-dic-2026 en la API de Hugging Face; los hashes de los ficheros que no van por LFS se calcularon
descargándolos en esa revisión.
"""

from __future__ import annotations

from dataclasses import dataclass

HUB = "huggingface.co"


@dataclass(frozen=True, slots=True)
class ModelFile:
    name: str
    size: int
    sha256: str


@dataclass(frozen=True, slots=True)
class ModelSpec:
    id: str
    name: str
    license: str
    repo: str
    revision: str
    files: tuple[ModelFile, ...]
    # Origen de las URL. Es un dato del catálogo, que se revisa en el PR; las pruebas lo cambian por
    # un servidor en 127.0.0.1.
    base: str = f"https://{HUB}"

    @property
    def total_size(self) -> int:
        return sum(f.size for f in self.files)

    @property
    def source(self) -> str:
        return f"{HUB}/{self.repo}"

    def url(self, file: ModelFile) -> str:
        return f"{self.base}/{self.repo}/resolve/{self.revision}/{file.name}"


PARAKEET_V3 = ModelSpec(
    id="parakeet-v3",
    name="Parakeet TDT 0.6B v3 (int8)",
    license="CC-BY-4.0 (NVIDIA)",
    repo="istupakov/parakeet-tdt-0.6b-v3-onnx",
    revision="8f23f0c03c8761650bdb5b40aaf3e40d2c15f1ce",
    files=(
        ModelFile(
            "config.json", 97, "666903c76b9798caf2c210afd4f6cd60b08a8dbf9800ec8d7a3bc0d2148ac466"
        ),
        ModelFile(
            "encoder-model.int8.onnx",
            652_183_999,
            "6139d2fa7e1b086097b277c7149725edbab89cc7c7ae64b23c741be4055aff09",
        ),
        ModelFile(
            "decoder_joint-model.int8.onnx",
            18_202_004,
            "eea7483ee3d1a30375daedc8ed83e3960c91b098812127a0d99d1c8977667a70",
        ),
        ModelFile(
            "vocab.txt", 93_939, "d58544679ea4bc6ac563d1f545eb7d474bd6cfa467f0a6e2c1dc1c7d37e3c35d"
        ),
    ),
)

SILERO = ModelSpec(
    id="silero",
    name="Silero VAD",
    license="MIT",
    repo="istupakov/silero-vad-onnx",
    revision="b3e3ee3cce4c11ceb63b1a0b229d916069c1ddf6",
    files=(
        ModelFile(
            "config.json", 30, "1094039d370c82889582ba739a3d1caac5754c8b3a17a66a534200c9f72086e2"
        ),
        ModelFile(
            "silero_vad.onnx",
            2_327_524,
            "1a153a22f4509e292a94e67d6f9b85e8deb25b4988682b7e174c65279d8788e3",
        ),
        ModelFile(
            "LICENSE.txt", 1_075, "2e63e9a38b6e8fc0c7bc37ce174caca1862870856c6daf5697cfb785e925520b"
        ),
    ),
)

CATALOG: dict[str, ModelSpec] = {spec.id: spec for spec in (PARAKEET_V3, SILERO)}


def get(model_id: str) -> ModelSpec:
    """El modelo con ese nombre, o un error que da los nombres disponibles."""
    try:
        return CATALOG[model_id]
    except KeyError:
        valid = ", ".join(sorted(CATALOG))
        msg = f"No hay ningún modelo llamado «{model_id}». Disponibles: {valid} (o «todos»)."
        raise ValueError(msg) from None


def megabytes(size: int) -> str:
    return f"{size / 1_000_000:,.1f} MB".replace(",", " ").replace(".", ",")
