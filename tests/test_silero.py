"""Detector Silero (spec `deteccion-de-voz`).

La lógica de corte se prueba con un modelo inventado: cada muestra lleva la probabilidad que el
modelo debe devolver, así que el audio de prueba se escribe como «0,9 durante 1 s, 0 durante 1 s».
El modelo real se prueba con el banco de audio y se salta, con el motivo, si no está descargado.
"""

from __future__ import annotations

import itertools
import os
from pathlib import Path
from typing import Any

import numpy as np
import onnxruntime as ort
import pytest

from meeting_copilot.adapters.audio.wav_file import read_wav
from meeting_copilot.adapters.vad import silero
from meeting_copilot.adapters.vad.silero import (
    CONTEXT,
    MAX_S,
    PAD_S,
    SileroDetector,
    SileroModel,
    State,
)
from meeting_copilot.bootstrap import silero_folder
from meeting_copilot.core.errors import EngineUnavailableError
from meeting_copilot.core.model import SAMPLE_RATE, AudioFrame, NoticeCode, Samples, Speaker

AUDIO = Path(__file__).parent / "audio"
WINDOW_S = 0.032 + 1e-9
FRAME = 1600  # 100 ms, como la captura: no es múltiplo de la ventana de 512


class Scripted:
    """Modelo inventado: la probabilidad de una ventana es su primera muestra nueva."""

    def __init__(self) -> None:
        self.states = 0

    def new_state(self) -> State:
        self.states += 1
        return np.zeros((2, 1, 128), dtype=np.float32)

    def score(self, window: Samples, state: State) -> tuple[float, State]:
        return float(window[CONTEXT]), state


def script(*parts: tuple[float, float]) -> Samples:
    """Audio de prueba: `(probabilidad, segundos)` uno detrás de otro."""
    return np.concatenate(
        [np.full(round(seconds * SAMPLE_RATE), prob, dtype=np.float32) for prob, seconds in parts]
    )


def run(
    detector: SileroDetector, samples: Samples, start: float = 0.0, *, flush: bool = True
) -> list[tuple[float, float, float]]:
    """Pasa el audio en trozos de 100 ms: `(inicio, fin, final del audio al entregarlo)`."""
    out: list[tuple[float, float, float]] = []
    for offset in range(0, len(samples), FRAME):
        frame = AudioFrame(
            Speaker.YO, samples[offset : offset + FRAME], start + offset / SAMPLE_RATE
        )
        out += [(s.start, s.end, frame.end) for s in detector.feed(frame)]
    if flush:
        out += [(s.start, s.end, float("inf")) for s in detector.flush()]
    return out


def cuts(*parts: tuple[float, float]) -> list[tuple[float, float, float]]:
    return run(SileroDetector(Scripted()), script(*parts))


# ------------------------------------------------------------------ cortes, con probabilidades


def test_segmenter_cierra_tras_la_pausa_con_margenes() -> None:
    (cut,) = cuts((0.0, 1.0), (0.9, 1.0), (0.0, 1.5))
    start, end, delivered = cut
    # El modelo inventado decide por la primera muestra de cada ventana: hasta 32 ms de juego.
    assert 1.0 - PAD_S <= start <= 1.0 - PAD_S + WINDOW_S
    assert 2.0 + PAD_S <= end <= 2.0 + PAD_S + WINDOW_S
    assert delivered < 3.0  # se entrega en vivo, al cumplirse la pausa, no en `flush`
    assert 0.7 <= delivered - 2.0 <= 0.85


def test_segmenter_margen_sin_salirse_del_audio() -> None:
    (cut,) = cuts((0.9, 1.0), (0.0, 1.0))
    assert cut[0] == 0.0


def test_segmenter_margen_con_menos_audio_delante() -> None:
    (cut,) = cuts((0.0, 0.064), (0.9, 1.0), (0.0, 1.0))
    assert cut[0] == 0.0


def test_segmenter_pausa_corta_dentro_de_una_frase() -> None:
    assert len(cuts((0.9, 1.0), (0.2, 0.4), (0.9, 1.0), (0.0, 1.0))) == 1


def test_segmenter_entre_umbrales_no_empieza_la_pausa() -> None:
    # 0,4 está entre el umbral de salida (0,35) y el de entrada (0,5): no corta aunque dure 1 s.
    assert len(cuts((0.9, 1.0), (0.4, 1.0), (0.9, 1.0), (0.0, 1.0))) == 1


def test_segmenter_ruido_corto() -> None:
    assert cuts((0.0, 0.5), (0.9, 0.2), (0.0, 1.0)) == []


def test_segmenter_dos_turnos() -> None:
    assert len(cuts((0.9, 1.0), (0.0, 1.5), (0.9, 1.0), (0.0, 1.0))) == 2


def test_segmenter_trozo_largo_se_corta_por_lo_mas_callado() -> None:
    found = cuts((0.9, 13.5), (0.4, 0.1), (0.9, 6.0), (0.0, 1.0))
    assert len(found) == 2
    first, second = found
    assert 13.5 <= first[1] <= 13.6  # dentro del respiro
    assert second[0] == pytest.approx(first[1], abs=0.001)
    assert all(end - start <= MAX_S + 2 * PAD_S for start, end, _ in found)


def test_segmenter_trozo_largo_sin_respiro() -> None:
    found = cuts((0.9, 40.0), (0.0, 1.0))
    assert len(found) >= 3
    assert all(end - start <= MAX_S + 2 * PAD_S for start, end, _ in found)
    assert found[-1][1] == pytest.approx(40.0 + PAD_S, abs=0.05)


def test_segmenter_lo_que_queda_tras_partir_sin_voz() -> None:
    # A los 15 s, lo más callado es el principio de los 3 s a 0,45: lo que queda no tiene voz.
    found = cuts((0.9, 12.0), (0.45, 4.0), (0.0, 1.0))
    assert len(found) == 1
    assert found[0][1] == pytest.approx(12.0, abs=0.05)


def test_segmenter_hueco_largo() -> None:
    detector = SileroDetector(Scripted())
    found = run(detector, script((0.9, 2.0)), flush=False)
    found += run(detector, script((0.9, 1.0), (0.0, 1.0)), start=5.0)
    assert len(found) == 2
    assert found[0][1] == pytest.approx(2.0, abs=0.05)
    assert found[1][0] == pytest.approx(5.0, abs=0.001)


def test_segmenter_hueco_corto() -> None:
    detector = SileroDetector(Scripted())
    found = run(detector, script((0.9, 2.0)), flush=False)
    found += run(detector, script((0.9, 1.0), (0.0, 1.0)), start=2.3)
    assert len(found) == 1
    assert found[0][0] == 0.0


def test_segmenter_hueco_sin_voz_no_arrastra_el_margen() -> None:
    detector = SileroDetector(Scripted())
    run(detector, script((0.0, 1.0)), flush=False)
    (cut,) = run(detector, script((0.9, 1.0), (0.0, 1.0)), start=5.0)
    assert cut[0] == pytest.approx(5.0, abs=0.001)


def test_detector_huecos_pequenos_no_hacen_derivar_la_hora() -> None:
    # Trozos de 100 ms cada 150 ms (huecos de 50 ms, por debajo de `GAP_S`): 3 s de silencio y voz.
    detector = SileroDetector(Scripted())
    found: list[float] = []
    samples = script((0.0, 2.0), (0.9, 1.0), (0.0, 1.0))
    for index, offset in enumerate(range(0, len(samples), FRAME)):
        frame = AudioFrame(Speaker.YO, samples[offset : offset + FRAME], index * 0.15)
        found += [s.start for s in detector.feed(frame)]
    found += [s.start for s in detector.flush()]
    # La voz empieza en el trozo 20, a los 3,0 s de reloj (contando muestras saldría a los 2,0 s).
    assert found == [pytest.approx(3.0 - PAD_S, abs=0.06)]


def test_detector_cola_antes_de_un_hueco() -> None:
    # 1 s de voz son 31 ventanas y 128 muestras: esas muestras también se puntúan antes del hueco.
    detector = SileroDetector(Scripted())
    found = run(detector, script((0.9, 1.0)), flush=False)
    found += run(detector, script((0.0, 1.0)), start=5.0)
    (cut,) = found
    assert cut[1] == pytest.approx(1.0, abs=1e-3)


def test_segmenter_voz_corta_tras_un_corte_de_15_s() -> None:
    found = cuts((0.9, 14.9), (0.4, 0.064), (0.9, 0.1), (0.0, 1.0))
    assert len(found) == 2
    assert found[1][1] - found[1][0] < 0.25 + 2 * PAD_S


def test_detector_flush_a_mitad_de_frase_y_vuelve_a_empezar() -> None:
    model = Scripted()
    detector = SileroDetector(model)
    (cut,) = run(detector, script((0.0, 0.5), (0.9, 1.05)))
    assert cut[2] == float("inf")  # salió en `flush`
    assert cut[1] == pytest.approx(1.55, abs=0.001)  # con el resto que no llegaba a una ventana
    states = model.states
    assert detector.flush() == []
    assert model.states == states + 1
    assert len(run(detector, script((0.9, 1.0), (0.0, 1.0)), start=10.0)) == 1


def test_detector_sin_audio() -> None:
    assert SileroDetector(Scripted()).flush() == []


def test_detector_lleva_el_hablante() -> None:
    detector = SileroDetector(Scripted())
    frame = AudioFrame(Speaker.OTROS, script((0.9, 1.0)), 0.0)
    detector.feed(frame)
    (segment,) = detector.flush()
    assert segment.speaker is Speaker.OTROS


# ------------------------------------------------------------------ carga del modelo


class FakeSession:
    def __init__(self, inputs: list[str], outputs: list[str]) -> None:
        self.inputs, self.outputs = inputs, outputs

    def get_inputs(self) -> list[Any]:
        return [type("Arg", (), {"name": n})() for n in self.inputs]

    def get_outputs(self) -> list[Any]:
        return [type("Arg", (), {"name": n})() for n in self.outputs]


def test_modelo_que_no_es_un_modelo(tmp_path: Path) -> None:
    (tmp_path / silero.MODEL_FILE).write_bytes(b"no soy un modelo")
    with pytest.raises(EngineUnavailableError) as error:
        SileroModel(tmp_path)
    assert error.value.notice.code is NoticeCode.MODEL_MISSING
    assert error.value.notice.params["command"] == "just modelos descargar silero"
    assert "InvalidProtobuf" in str(error.value)


def test_modelo_con_otras_entradas(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def session(*_args: object, **_kwargs: object) -> FakeSession:
        return FakeSession(["audio"], ["output", "stateN"])

    monkeypatch.setattr(ort, "InferenceSession", session)
    with pytest.raises(EngineUnavailableError, match="entradas y salidas"):
        SileroModel(tmp_path)


def test_telemetria_apagada_al_cargar(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    monkeypatch.delenv(silero.TELEMETRY_ENV, raising=False)
    monkeypatch.setattr(ort, "disable_telemetry_events", lambda: calls.append("off"))

    def session(*_args: object, **_kwargs: object) -> FakeSession:
        return FakeSession(["input", "state", "sr"], ["output", "stateN"])

    monkeypatch.setattr(ort, "InferenceSession", session)
    SileroModel(tmp_path)
    assert os.environ[silero.TELEMETRY_ENV] == "1"
    assert calls == ["off"]


# ------------------------------------------------------------------ modelo real


@pytest.fixture
def model(real_models: Path) -> SileroModel:
    try:
        return SileroModel(silero_folder())
    except EngineUnavailableError as exc:
        pytest.skip(str(exc))


def clip(name: str) -> Samples:
    return read_wav(AUDIO / f"{name}.wav")


def test_silero_silencio(model: SileroModel) -> None:
    assert run(SileroDetector(model), clip("silencio")) == []


def test_silero_trozos_de_100_ms(model: SileroModel) -> None:
    samples = clip("limpio-sabina")
    found = run(SileroDetector(model), samples)
    assert found
    assert all(0.0 <= start < end <= len(samples) / SAMPLE_RATE for start, end, _ in found)


def test_silero_pausa_entre_dos_turnos(model: SileroModel) -> None:
    samples = clip("pausas")
    found = run(SileroDetector(model), samples)
    assert len(found) >= 2
    assert found[0][2] < len(samples) / SAMPLE_RATE  # el primero sale en vivo


def test_silero_discurso_largo(model: SileroModel) -> None:
    samples = clip("largo")
    found = run(SileroDetector(model), samples)
    assert found
    assert all(end - start <= MAX_S + 2 * PAD_S for start, end, _ in found)
    # Entre todos cubren la voz: empiezan al principio, acaban al final y solo dejan fuera pausas.
    assert found[0][0] < 1.0
    assert found[-1][1] > len(samples) / SAMPLE_RATE - 1.5
    assert all(nxt[0] - prev[1] < 1.0 for prev, nxt in itertools.pairwise(found))


def test_silero_parar_a_mitad_de_frase(model: SileroModel) -> None:
    samples = clip("limpio-raul")
    detector = SileroDetector(model)
    half = run(detector, samples[: len(samples) // 2])
    assert half
    assert half[-1][2] == float("inf")
    assert run(detector, samples) == run(SileroDetector(model), samples)


def test_silero_dos_fuentes_comparten_el_modelo(model: SileroModel) -> None:
    voice, quiet = clip("limpio-sabina"), clip("ruido")
    alone = run(SileroDetector(model), voice)
    me, others = SileroDetector(model), SileroDetector(model)
    found: list[tuple[float, float]] = []
    for offset in range(0, len(voice), FRAME):
        start = offset / SAMPLE_RATE
        found += [
            (s.start, s.end)
            for s in me.feed(AudioFrame(Speaker.YO, voice[offset : offset + FRAME], start))
        ]
        assert others.feed(AudioFrame(Speaker.OTROS, quiet[offset : offset + FRAME], start)) == []
    found += [(s.start, s.end) for s in me.flush()]
    assert found == [(start, end) for start, end, _ in alone]
