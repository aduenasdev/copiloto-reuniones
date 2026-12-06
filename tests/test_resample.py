"""Remuestreo a 16 kHz mono (spec `captura`, «Remuestreo a 16 kHz mono»)."""

from __future__ import annotations

import numpy as np
import numpy.typing as npt
import pytest

from meeting_copilot.adapters.audio.resample import Resampler, lowpass
from meeting_copilot.core.model import SAMPLE_RATE, Samples

BLOCK_SIZES = (4800, 1000, 333, 4800, 7, 2400, 4800)


def sine(rate: int, seconds: float, hz: float, amplitude: float = 0.5) -> npt.NDArray[np.float64]:
    t = np.arange(round(rate * seconds)) / rate
    return amplitude * np.sin(2 * np.pi * hz * t)


def interleave(mono: npt.NDArray[np.float64], channels: int) -> npt.NDArray[np.float32]:
    return np.repeat(mono[:, None], channels, axis=1).reshape(-1).astype(np.float32)


def run(resampler: Resampler, signal: npt.NDArray[np.float32], sizes: tuple[int, ...]) -> Samples:
    """Pasa la señal en bloques de los tamaños dados (en tramas), repitiéndolos hasta acabar."""
    out: list[Samples] = []
    offset, i = 0, 0
    frames = len(signal) // resampler.channels
    while offset < frames:
        size = sizes[i % len(sizes)]
        block = signal[offset * resampler.channels : (offset + size) * resampler.channels]
        out.append(resampler.process(block))
        offset, i = offset + size, i + 1
    return np.concatenate(out)


def rms_db(samples: npt.NDArray[np.floating]) -> float:
    return 20 * float(np.log10(np.sqrt(np.mean(np.square(samples.astype(np.float64))))))


def test_resample_tono_de_voz_conserva_nivel_y_continuidad() -> None:
    source = sine(48_000, 1.0, 1_000.0)
    out = run(Resampler(48_000, 2), interleave(source, 2), BLOCK_SIZES)
    assert out.dtype == np.float32
    assert abs(len(out) - SAMPLE_RATE) <= len(BLOCK_SIZES)
    steady = out[400:-400]  # fuera del arranque del filtro
    assert abs(rms_db(steady) - rms_db(source)) <= 1.0
    # Sin saltos: frente al tono ideal a 16 kHz (con el retraso del filtro), el error es pequeño.
    delay = 63 / 48_000
    t = (np.arange(len(out)) / SAMPLE_RATE) - delay
    ideal = 0.5 * np.sin(2 * np.pi * 1_000.0 * t)
    assert float(np.max(np.abs(out[400:-400] - ideal[400:-400]))) < 0.02


def test_resample_atenua_frecuencias_altas() -> None:
    source = sine(48_000, 1.0, 12_000.0)
    out = run(Resampler(48_000, 1), source.astype(np.float32), (4800,))
    assert rms_db(out[400:]) <= rms_db(source) - 30


@pytest.mark.parametrize(("rate", "channels"), [(44_100, 2), (44_100, 1), (16_000, 1), (16_000, 2)])
def test_resample_otras_frecuencias(rate: int, channels: int) -> None:
    sizes = (rate // 10, 1234, rate // 10)
    out = run(Resampler(rate, channels), interleave(sine(rate, 2.0, 440.0), channels), sizes)
    assert abs(len(out) - 2 * SAMPLE_RATE) <= 4
    assert np.all(np.isfinite(out))
    assert abs(rms_db(out[400:-400]) - rms_db(sine(rate, 2.0, 440.0))) <= 1.0


def test_resample_ceros_exactos() -> None:
    resampler = Resampler(48_000, 2)
    resampler.process(interleave(sine(48_000, 0.1, 500.0), 2))  # con historia distinta de cero
    resampler.process(np.zeros(4800 * 2, dtype=np.float32))  # vacía la historia del filtro
    out = resampler.process(np.zeros(4800 * 2, dtype=np.float32))
    assert len(out) == 1600
    assert not out.any()


def test_resample_bloques_vacios_y_formato_invalido() -> None:
    resampler = Resampler(48_000, 2)
    assert len(resampler.process(np.zeros(0, dtype=np.float32))) == 0
    assert len(resampler.process(np.zeros(1, dtype=np.float32))) == 0  # media trama
    with pytest.raises(ValueError, match="0 Hz"):
        Resampler(0, 2)


def test_resample_filtro_con_ganancia_uno() -> None:
    kernel = lowpass(48_000)
    assert abs(float(kernel.sum()) - 1.0) < 1e-12
    assert len(kernel) == 127
