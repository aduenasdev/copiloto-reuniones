"""Mezcla a mono y remuestreo a 16 kHz por bloques, solo con numpy (diseño de `captura`, punto 4).

1. Media de los canales.
2. Paso bajo FIR (sinc con ventana de Hann) con la historia del bloque anterior: sin saltos.
3. Interpolación lineal en posiciones fraccionarias, con la fase guardada entre bloques.

Los ceros siguen siendo ceros exactos: de eso depende el aviso de fuente silenciada.
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt

from meeting_copilot.core.model import SAMPLE_RATE, Samples

TAPS = 127
CUTOFF_HZ = 7_200.0

_Float64 = npt.NDArray[np.float64]


def lowpass(rate: int, taps: int = TAPS, cutoff: float = CUTOFF_HZ) -> _Float64:
    """Coeficientes de un paso bajo con ganancia 1 en continua."""
    center = (taps - 1) / 2
    n = np.arange(taps, dtype=np.float64) - center
    ratio = 2 * cutoff / rate
    kernel = ratio * np.sinc(ratio * n) * np.hanning(taps)
    return kernel / kernel.sum()


class Resampler:
    """Convierte bloques intercalados de `rate` Hz y `channels` canales en 16 kHz mono float32."""

    def __init__(self, rate: int, channels: int) -> None:
        if rate <= 0 or channels <= 0:
            msg = f"Formato de audio no válido: {rate} Hz y {channels} canales."
            raise ValueError(msg)
        self.rate = rate
        self.channels = channels
        self._step = rate / SAMPLE_RATE
        self._kernel: _Float64 | None = lowpass(rate) if rate > SAMPLE_RATE else None
        self._history: _Float64 = np.zeros(TAPS - 1)
        self._last = 0.0  # última muestra filtrada del bloque anterior (posición -1)
        self._pos = 0.0  # siguiente posición de salida, en muestras de entrada del bloque actual

    def process(self, block: npt.NDArray[np.float32]) -> Samples:
        """Un bloque de muestras intercaladas; devuelve las de 16 kHz que ya se pueden dar."""
        frames = len(block) // self.channels
        if frames == 0:
            return np.zeros(0, dtype=np.float32)
        mono = block[: frames * self.channels].astype(np.float64).reshape(frames, self.channels)
        signal = mono.mean(axis=1)
        if self._kernel is not None:
            padded = np.concatenate((self._history, signal))
            self._history = padded[-(TAPS - 1) :]
            signal = np.convolve(padded, self._kernel, mode="valid")
        positions = np.arange(self._pos, frames - 1 + 1e-9, self._step)
        # El índice 0 de `known` es la posición -1: la última muestra del bloque anterior.
        known = np.concatenate(([self._last], signal))
        out = np.interp(positions + 1, np.arange(frames + 1, dtype=np.float64), known)
        next_pos = positions[-1] + self._step if len(positions) else self._pos
        self._pos = next_pos - frames
        self._last = float(signal[-1])
        return out.astype(np.float32)
