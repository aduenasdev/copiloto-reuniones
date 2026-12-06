"""Audio sintético para las pruebas. Las grabaciones reales llegan con `banco-de-audio`."""

from __future__ import annotations

import numpy as np

from meeting_copilot.core.model import SAMPLE_RATE, Samples


def tone(seconds: float, amplitude: float = 0.3, hz: float = 220.0) -> Samples:
    """Tono puro: hace de «voz» para los adaptadores falsos."""
    t = np.arange(round(seconds * SAMPLE_RATE), dtype=np.float32) / SAMPLE_RATE
    return (amplitude * np.sin(2 * np.pi * hz * t)).astype(np.float32)


def silence(seconds: float) -> Samples:
    return np.zeros(round(seconds * SAMPLE_RATE), dtype=np.float32)
