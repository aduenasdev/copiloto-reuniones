"""`just captura`: dispositivos de audio y niveles en vivo, para comprobar la captura con hardware.

- Sin argumentos, lista micrófonos y salidas y marca los predeterminados.
- Con `--segundos N`, escucha el micrófono (Yo) y la salida (Otros) y escribe, cada segundo, el
  nivel de cada fuente y cuántas muestras de 16 kHz llegaron.

Nada va a disco: solo se cuentan muestras y se calcula el nivel.
"""

from __future__ import annotations

import argparse
import math
import sys
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import TextIO

import numpy as np

from meeting_copilot.bootstrap import EngineChoice, build_audio_devices
from meeting_copilot.core.errors import AudioDeviceError
from meeting_copilot.core.model import (
    AudioDevice,
    AudioFrame,
    DeviceKind,
    Notice,
    NoticeCode,
    Speaker,
)
from meeting_copilot.core.ports import AudioDevices, AudioSource

SILENCE_DB = -120.0


@dataclass(slots=True)
class Meter:
    """Muestras y energía de una fuente desde la última lectura."""

    samples: int = 0
    energy: float = 0.0
    nonzero: bool = False

    def add(self, frame: AudioFrame) -> None:
        self.samples += len(frame.samples)
        self.energy += float(np.sum(np.square(frame.samples, dtype=np.float64)))
        self.nonzero = self.nonzero or bool(frame.samples.any())

    def db(self) -> float:
        if self.samples == 0 or self.energy == 0.0:
            return SILENCE_DB
        return 10 * math.log10(self.energy / self.samples)


def describe(device: AudioDevice) -> str:
    mark = f"  ({device.kind.default_label})" if device.is_default else ""
    return f"  {device.kind:<10} {device.name}{mark}"


def list_devices(catalog: AudioDevices, out: TextIO) -> int:
    devices = catalog.devices()
    print("Dispositivos de audio (WASAPI):", file=out)
    for kind in DeviceKind:
        for device in (d for d in devices if d.kind is kind):
            print(describe(device), file=out)
    print("Para medir: just captura --segundos 5 [--microfono NOMBRE] [--salida NOMBRE]", file=out)
    return 0


def choose(devices: Sequence[AudioDevice], kind: DeviceKind, name: str | None) -> AudioDevice:
    candidates = [d for d in devices if d.kind is kind]
    found = next(
        (d for d in candidates if (d.name == name if name else d.is_default)),
        None,
    )
    if found is None:
        wanted = f"«{name}»" if name else kind.default_label
        names = ", ".join(f"«{d.name}»" for d in candidates) or "ninguno"
        msg = f"No encuentro {kind.with_article} {wanted}. Disponibles: {names}."
        notice = Notice(NoticeCode.DEVICE_MISSING, {"kind": kind.value, "name": name or ""})
        raise AudioDeviceError(msg, notice)
    return found


def level_line(second: int, meters: dict[Speaker, Meter]) -> str:
    parts = [f"{second:>3} s"]
    for speaker, meter in meters.items():
        db = meter.db()
        shown = "silencio absoluto" if not meter.nonzero and meter.samples else f"{db:6.1f} dB"
        if meter.samples == 0:
            shown = "sin datos"
        parts.append(f"{speaker.value.capitalize():<6} {shown:<18} {meter.samples:>6} muestras")
    return "   ".join(parts)


def measure(
    catalog: AudioDevices,
    seconds: int,
    microphone: str | None,
    output: str | None,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    out = sys.stdout
    devices = catalog.devices()
    chosen = [
        choose(devices, DeviceKind.MICROFONO, microphone),
        choose(devices, DeviceKind.SALIDA, output),
    ]
    sources: list[AudioSource] = [catalog.open(device) for device in chosen]
    lock = threading.Lock()
    meters = {source.speaker: Meter() for source in sources}

    def on_frame(frame: AudioFrame) -> None:
        with lock:
            meters[frame.speaker].add(frame)

    origin = time.monotonic()
    for device in chosen:
        print(f"Escuchando {describe(device).strip()}", file=out)
    started: list[AudioSource] = []
    try:
        for source in sources:
            source.start(on_frame, lambda: time.monotonic() - origin)
            started.append(source)
        for second in range(1, seconds + 1):
            sleep(1.0)
            with lock:
                line = level_line(second, meters)
                for speaker in meters:
                    meters[speaker] = Meter()
            print(line, file=out, flush=True)
    finally:
        for source in started:
            source.stop()
    print("Listo. No se ha guardado audio.", file=out)
    return 0


def main(
    argv: Sequence[str] | None = None,
    *,
    catalog: AudioDevices | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8")
    description = "Dispositivos de audio y niveles en vivo."
    parser = argparse.ArgumentParser(prog="just captura", description=description)
    parser.add_argument("--segundos", type=int, default=0, help="segundos de medición")
    parser.add_argument("--microfono", help="nombre del micrófono (por defecto, el predeterminado)")
    parser.add_argument("--salida", help="nombre de la salida (por defecto, la predeterminada)")
    args = parser.parse_args(argv)
    if args.segundos < 0:
        parser.error("--segundos no puede ser negativo")
    catalog = catalog or build_audio_devices(EngineChoice(audio="wasapi"))
    try:
        if args.segundos == 0:
            return list_devices(catalog, sys.stdout)
        return measure(catalog, args.segundos, args.microfono, args.salida, sleep)
    except AudioDeviceError as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
