"""Motor de voz Parakeet v3 (spec `transcripcion`).

Las pruebas de carga usan carpetas inventadas. Las que necesitan el modelo de verdad piden
`real_models` y se saltan, con el motivo, si no está descargado.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

import numpy as np
import onnx_asr
import onnxruntime
import pytest

from meeting_copilot.adapters.asr import parakeet
from meeting_copilot.adapters.asr.parakeet import (
    LABEL,
    ParakeetModel,
    ParakeetRecognizer,
    missing_model,
)
from meeting_copilot.adapters.audio.wav_file import read_wav
from meeting_copilot.adapters.models.store import ENV_ROOT
from meeting_copilot.bootstrap import parakeet_folder
from meeting_copilot.core.errors import EngineUnavailableError
from meeting_copilot.core.model import SAMPLE_RATE, NoticeCode, Samples, Speaker, SpeechSegment

AUDIO = Path(__file__).parent / "audio"


class Recorded:
    """Modelo inventado: devuelve un texto fijo y apunta lo que recibe."""

    def __init__(self, text: str) -> None:
        self.answer = text
        self.received: list[Samples] = []

    def text(self, samples: Samples) -> str:
        self.received.append(samples)
        return self.answer


def test_parakeet_error_de_modelo_que_falta() -> None:
    error = missing_model("no está descargado")
    assert error.notice.code is NoticeCode.MODEL_MISSING
    assert error.notice.params == {
        "name": "Parakeet v3",
        "command": "just modelos descargar parakeet-v3",
    }
    assert "no está descargado" in str(error)


def test_parakeet_carpeta_que_no_existe_no_llama_a_onnx_asr(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def forbidden(*_: object, **__: object) -> None:
        raise AssertionError("no debía llamar a onnx-asr")

    monkeypatch.setattr(onnx_asr, "load_model", forbidden)
    with pytest.raises(EngineUnavailableError) as error:
        ParakeetModel(tmp_path / "no-existe")
    assert error.value.notice.code is NoticeCode.MODEL_MISSING


def test_parakeet_fichero_que_no_es_un_modelo(tmp_path: Path) -> None:
    (tmp_path / "config.json").write_text('{"model_type": "nemo-conformer-tdt"}', encoding="utf-8")
    for name in ("encoder-model.int8.onnx", "decoder_joint-model.int8.onnx", "vocab.txt"):
        (tmp_path / name).write_bytes(b"no es un modelo")
    with pytest.raises(EngineUnavailableError) as error:
        ParakeetModel(tmp_path)
    assert error.value.notice.code is NoticeCode.MODEL_MISSING
    assert "no se pudo cargar" in str(error.value)


def test_parakeet_apaga_la_telemetria_antes_de_cargar(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str | None] = []
    monkeypatch.delenv(parakeet.TELEMETRY_ENV, raising=False)
    monkeypatch.setattr(
        onnxruntime,
        "disable_telemetry_events",
        lambda: calls.append(os.environ.get(parakeet.TELEMETRY_ENV)),
    )
    with pytest.raises(EngineUnavailableError):
        ParakeetModel(tmp_path)  # carpeta vacía: falla al cargar, después de apagarla
    assert calls == ["1"]


def test_parakeet_motor_con_modelo_inventado() -> None:
    model = Recorded("Hola a todos.")
    recognizer = ParakeetRecognizer(model)
    samples = np.ones(SAMPLE_RATE, dtype=np.float32)
    assert recognizer.transcribe(SpeechSegment(Speaker.OTROS, samples, 2.0)) == "Hola a todos."
    (received,) = model.received
    assert received is samples
    info = recognizer.info()
    assert (info.name, info.license) == (LABEL, "CC-BY-4.0 (NVIDIA)")
    assert len(info.languages) == 25
    assert {"es", "en"} <= set(info.languages)


# ------------------------------------------------------------------ con el modelo de verdad


@pytest.fixture(scope="module")
def model() -> ParakeetModel:
    with pytest.MonkeyPatch.context() as patch:
        from tests.conftest import REAL_MODELS  # noqa: PLC0415

        patch.setenv(ENV_ROOT, str(REAL_MODELS))
        try:
            folder = parakeet_folder()
        except EngineUnavailableError as exc:
            pytest.skip(str(exc))
    return ParakeetModel(folder)


def transcribe(model: ParakeetModel, samples: Samples) -> str:
    return ParakeetRecognizer(model).transcribe(SpeechSegment(Speaker.YO, samples, 0.0))


def test_parakeet_voz_limpia(model: ParakeetModel) -> None:
    text = transcribe(model, read_wav(AUDIO / "limpio-sabina.wav"))
    lower = text.lower()
    assert "buenos días" in lower
    assert "proyecto" in lower
    assert text[0].isupper()  # con mayúsculas y puntuación del modelo
    assert "." in text


def test_parakeet_ruido_sin_excepcion(model: ParakeetModel) -> None:
    noise = np.random.default_rng(7).normal(0.0, 0.1, SAMPLE_RATE).astype(np.float32)
    assert isinstance(transcribe(model, noise), str)


def test_parakeet_logs_sin_texto(model: ParakeetModel, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG):
        text = transcribe(model, read_wav(AUDIO / "limpio-raul.wav"))
    words = {w.strip(".,;:¿?¡!").lower() for w in text.split()} - {""}
    assert len(words) > 3
    logged = " ".join(r.getMessage().lower() for r in caplog.records)
    assert not [w for w in words if len(w) > 3 and w in logged]
