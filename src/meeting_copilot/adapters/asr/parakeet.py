"""Motor de voz Parakeet TDT 0.6B v3 (int8) con onnx-asr, en la CPU.

Spec `transcripcion`.

- `ParakeetModel` carga el modelo, solo de una carpeta ya verificada (ADR 0006) que da `bootstrap`.
  Comprueba que existe antes de llamar a onnx-asr, para que este nunca entre en su camino de
  descarga, que además no puede funcionar sin `huggingface_hub` (ADR 0011). Antes de importar
  onnxruntime se apaga su telemetría (ADR 0010).
- `ParakeetRecognizer` cumple el puerto `SpeechRecognizer` con un modelo ya cargado.

Ni el modelo ni el motor escriben el texto en los logs.
"""

from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Protocol

import numpy as np

from meeting_copilot.core.errors import EngineUnavailableError
from meeting_copilot.core.model import (
    SAMPLE_RATE,
    EngineInfo,
    Notice,
    NoticeCode,
    Samples,
    SpeechSegment,
)

MODEL_NAME = "nemo-parakeet-tdt-0.6b-v3"
"""Tipo de modelo para onnx-asr. Con una carpeta que existe, onnx-asr no descarga nada."""
QUANTIZATION = "int8"
THREADS = 4
"""Hilos de onnxruntime para cada operación. Medido con el banco en el Core 5 120U el 7-dic-2026:
con 4, latencia p95 de 0,96 s; con 1, de 5,8 s; con 2, 3 o 6 y con el valor por defecto, peor
(design de `transcripcion`)."""
TELEMETRY_ENV = "ORT_DISABLE_TELEMETRY"
LABEL = "Parakeet v3"
LICENSE = "CC-BY-4.0 (NVIDIA)"
LANGUAGES = (
    "bg", "hr", "cs", "da", "nl", "en", "et", "fi", "fr", "de", "el", "hu", "it",
    "lv", "lt", "mt", "pl", "pt", "ro", "sk", "sl", "es", "sv", "ru", "uk",
)  # fmt: skip
"""Los 25 idiomas europeos del modelo (ficha de NVIDIA), en ISO 639-1."""
DOWNLOAD_COMMAND = "just modelos descargar parakeet-v3"
WARMUP_S = 1.0
"""Segundos de silencio que se transcriben al cargar: la primera llamada tarda varias veces más."""


def missing_model(reason: str) -> EngineUnavailableError:
    """El error de «falta el modelo», con la orden que lo arregla."""
    notice = Notice(NoticeCode.MODEL_MISSING, {"name": LABEL, "command": DOWNLOAD_COMMAND})
    message = f"{LABEL}: {reason}. Descárgalo con `{DOWNLOAD_COMMAND}`."
    return EngineUnavailableError(message, notice)


class Transcriber(Protocol):
    """Lo que el motor necesita del modelo: texto de unas muestras a 16 kHz."""

    def text(self, samples: Samples) -> str: ...


class ParakeetModel:
    """Parakeet v3 cargado con onnx-asr. Una llamada a la vez."""

    def __init__(self, folder: Path) -> None:
        if not folder.is_dir():
            raise missing_model("la carpeta del modelo no existe")
        os.environ[TELEMETRY_ENV] = "1"  # antes de importar onnxruntime (ADR 0010)
        try:
            import onnx_asr  # noqa: PLC0415 - solo al cargar un modelo
            import onnxruntime as ort  # noqa: PLC0415

            ort.disable_telemetry_events()
            options = ort.SessionOptions()
            options.intra_op_num_threads = THREADS
            options.inter_op_num_threads = 1
            options.log_severity_level = 3
            self._model = onnx_asr.load_model(
                MODEL_NAME,
                folder,
                quantization=QUANTIZATION,
                sess_options=options,
                providers=["CPUExecutionProvider"],
            )
            self._lock = threading.Lock()
            self.text(np.zeros(round(WARMUP_S * SAMPLE_RATE), dtype=np.float32))
        except Exception as exc:  # onnx-asr y onnxruntime lanzan sus propias clases
            raise missing_model(f"no se pudo cargar el modelo ({type(exc).__name__})") from exc

    def text(self, samples: Samples) -> str:
        with self._lock:
            return self._model.recognize(samples, sample_rate=SAMPLE_RATE)


class ParakeetRecognizer:
    """Puerto `SpeechRecognizer` con Parakeet. Puede compartir el modelo con otros."""

    def __init__(self, model: Transcriber) -> None:
        self.model = model

    def info(self) -> EngineInfo:
        return EngineInfo(name=LABEL, license=LICENSE, languages=LANGUAGES)

    def transcribe(self, segment: SpeechSegment) -> str:
        return self.model.text(segment.samples)
