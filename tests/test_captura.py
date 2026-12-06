"""`just captura` con dispositivos falsos (spec `captura`, «Diagnóstico con just captura»)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from tests.synth import silence, tone

from meeting_copilot.adapters.audio.fake import FakeAudioDevices
from meeting_copilot.core.model import AudioDevice, DeviceKind
from scripts import captura

MIC = AudioDevice("Micrófono de prueba", DeviceKind.MICROFONO, is_default=True)
USB = AudioDevice("Micrófono USB", DeviceKind.MICROFONO)
SPEAKERS = AudioDevice("Altavoces de prueba", DeviceKind.SALIDA, is_default=True)
HDMI = AudioDevice("Monitor HDMI", DeviceKind.SALIDA)


def catalog() -> FakeAudioDevices:
    return FakeAudioDevices(
        {
            MIC: [tone(0.5, amplitude=0.1)],
            USB: [tone(1.0)],
            SPEAKERS: [tone(1.0, amplitude=0.3)],
            HDMI: [silence(1.0)],
        }
    )


def no_wait(seconds: float) -> None:
    del seconds


def test_captura_lista_los_dispositivos(capsys: pytest.CaptureFixture[str]) -> None:
    assert captura.main([], catalog=catalog()) == 0
    out = capsys.readouterr().out
    assert "micrófono  Micrófono de prueba  (predeterminado)" in out
    assert "salida     Monitor HDMI\n" in out
    assert out.index("Micrófono USB") < out.index("Altavoces de prueba")


def test_captura_mide_niveles(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    before = set(tmp_path.iterdir())
    assert captura.main(["--segundos", "2"], catalog=catalog(), sleep=no_wait) == 0
    out = capsys.readouterr().out.splitlines()
    assert "Escuchando micrófono  Micrófono de prueba  (predeterminado)" in out
    first = next(line for line in out if line.startswith("  1 s"))
    assert "Yo" in first and "8000 muestras" in first
    assert "Otros" in first and "16000 muestras" in first
    assert "-23.0 dB" in first  # tono de amplitud 0,1: 20·log10(0,1/√2)
    second = next(line for line in out if line.startswith("  2 s"))
    assert second.count("sin datos") == 2
    assert out[-1] == "Listo. No se ha guardado audio."
    assert set(tmp_path.iterdir()) == before


def test_captura_elige_por_nombre_y_avisa_del_silencio(capsys: pytest.CaptureFixture[str]) -> None:
    args = ["--segundos", "1", "--microfono", "Micrófono USB", "--salida", "Monitor HDMI"]
    assert captura.main(args, catalog=catalog(), sleep=no_wait) == 0
    line = next(x for x in capsys.readouterr().out.splitlines() if x.startswith("  1 s"))
    assert "silencio absoluto" in line
    assert "-13.5 dB" in line  # tono de amplitud 0,3


def test_captura_dispositivo_desconocido(capsys: pytest.CaptureFixture[str]) -> None:
    assert captura.main(["--segundos", "1", "--salida", "No existe"], catalog=catalog()) == 1
    err = capsys.readouterr().err
    assert "No encuentro la salida «No existe»" in err
    assert "«Altavoces de prueba»" in err


def test_captura_sin_predeterminado(capsys: pytest.CaptureFixture[str]) -> None:
    devices = FakeAudioDevices({USB: [], HDMI: []})
    assert captura.main(["--segundos", "1"], catalog=devices) == 1
    assert "No encuentro el micrófono predeterminado" in capsys.readouterr().err


def test_captura_segundos_negativos() -> None:
    with pytest.raises(SystemExit):
        captura.main(["--segundos", "-1"], catalog=catalog())


def test_captura_medidor_vacio() -> None:
    meter = captura.Meter()
    assert meter.db() == captura.SILENCE_DB
    assert np.isfinite(meter.db())
