"""Micrófono y salida (*loopback*) con WASAPI y PyAudioWPatch, en modo *callback* (spec `captura`).

- Solo se listan los dispositivos de la API WASAPI; las salidas, sin el sufijo « [Loopback]».
- El nombre identifica al dispositivo: se busca otra vez al abrirlo, porque el índice cambia.
- El flujo se abre con la frecuencia y los canales del dispositivo (WASAPI compartido no acepta
  otros), en float32 y con bloques de 100 ms; `Resampler` lo pasa a 16 kHz mono.
- El *loopback* no entrega nada mientras no suena nada: la hora sale del reloj de la sesión.

Nada se escribe en disco. `pyaudiowpatch` se importa al usarlo, no al importar este módulo, y las
pruebas lo sustituyen por una librería falsa (`Backend`).
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Protocol

import numpy as np

from meeting_copilot.adapters.audio.resample import Resampler
from meeting_copilot.core.errors import AudioDeviceError
from meeting_copilot.core.model import (
    SAMPLE_RATE,
    AudioDevice,
    AudioFrame,
    DeviceKind,
    Notice,
    NoticeCode,
    Speaker,
    missing,
    speaker_for,
)
from meeting_copilot.core.ports import Clock, FrameCallback

logger = logging.getLogger(__name__)

BLOCK_SECONDS = 0.1
LOOPBACK_SUFFIX = " [Loopback]"

StreamCallback = Callable[[bytes | None, int, Mapping[str, float], int], tuple[bytes | None, int]]


class StreamLike(Protocol):
    def start_stream(self) -> None: ...
    def stop_stream(self) -> None: ...
    def close(self) -> None: ...


class PyAudioLike(Protocol):
    """Lo que se usa de `pyaudiowpatch.PyAudio`."""

    def terminate(self) -> None: ...
    def get_device_count(self) -> int: ...
    def get_device_info_by_index(self, device_index: int) -> dict[str, Any]: ...
    def get_host_api_info_by_type(self, host_api_type: int) -> dict[str, Any]: ...
    def get_default_wasapi_loopback(self) -> dict[str, Any]: ...
    def open(  # noqa: PLR0913 (es la firma de PyAudio)
        self,
        rate: int,
        channels: int,
        format: int,
        input: bool = ...,
        *,
        input_device_index: int | None = ...,
        frames_per_buffer: int = ...,
        start: bool = ...,
        stream_callback: StreamCallback | None = ...,
    ) -> StreamLike: ...


@dataclass(frozen=True, slots=True)
class Backend:
    """La librería de audio y sus constantes. Las pruebas pasan una falsa."""

    factory: Callable[[], PyAudioLike]
    float32: int
    wasapi: int
    keep_going: int


def default_backend() -> Backend:
    import pyaudiowpatch  # noqa: PLC0415 (solo al capturar: las pruebas no la cargan)

    return Backend(
        factory=pyaudiowpatch.PyAudio,
        float32=pyaudiowpatch.paFloat32,
        wasapi=pyaudiowpatch.paWASAPI,
        keep_going=pyaudiowpatch.paContinue,
    )


def _scan(pa: PyAudioLike, backend: Backend) -> list[tuple[AudioDevice, dict[str, Any]]]:
    """Dispositivos WASAPI con su información de PortAudio."""
    try:
        api = pa.get_host_api_info_by_type(backend.wasapi)
    except OSError as exc:
        msg = "Windows no ofrece WASAPI en este equipo: no se puede capturar audio."
        raise AudioDeviceError(msg, Notice(NoticeCode.AUDIO_UNAVAILABLE)) from exc
    try:
        default_loopback = str(pa.get_default_wasapi_loopback()["name"])
    except (OSError, LookupError):
        default_loopback = None
    found: list[tuple[AudioDevice, dict[str, Any]]] = []
    for index in range(pa.get_device_count()):
        info = pa.get_device_info_by_index(index)
        if info["hostApi"] != api["index"]:
            continue
        name = str(info["name"])
        if info.get("isLoopbackDevice"):
            label = name.removesuffix(LOOPBACK_SUFFIX)
            device = AudioDevice(label, DeviceKind.SALIDA, name == default_loopback)
        elif int(info["maxInputChannels"]) > 0:
            is_default = index == api["defaultInputDevice"]
            device = AudioDevice(name, DeviceKind.MICROFONO, is_default)
        else:
            continue
        found.append((device, info))
    return found


def _find(pa: PyAudioLike, backend: Backend, device: AudioDevice) -> dict[str, Any]:
    for candidate, info in _scan(pa, backend):
        if (candidate.kind, candidate.name) == (device.kind, device.name):
            return info
    msg = f"No encuentro {device.kind.with_article} «{device.name}»: ¿se ha desconectado?"
    raise AudioDeviceError(msg, missing(device))


class WasapiDevices:
    """Puerto `AudioDevices` con WASAPI."""

    def __init__(self, backend: Backend | None = None) -> None:
        self._backend = backend

    @property
    def backend(self) -> Backend:
        if self._backend is None:
            self._backend = default_backend()
        return self._backend

    def devices(self) -> list[AudioDevice]:
        pa = self.backend.factory()
        try:
            return [device for device, _ in _scan(pa, self.backend)]
        finally:
            pa.terminate()

    def open(self, device: AudioDevice) -> WasapiSource:
        pa = self.backend.factory()
        try:
            _find(pa, self.backend, device)
        finally:
            pa.terminate()
        return WasapiSource(device, self.backend)


class WasapiSource:
    """Fuente de un micrófono (Yo) o de una salida (Otros)."""

    def __init__(self, device: AudioDevice, backend: Backend) -> None:
        self.device = device
        self._backend = backend
        self._speaker = speaker_for(device.kind)
        self._lock = threading.Lock()  # el callback no entrega mientras stop() cierra
        self._running = False
        self._pa: PyAudioLike | None = None
        self._stream: StreamLike | None = None
        self._on_frame: FrameCallback = _ignore
        self._clock: Clock = _zero
        self._resampler: Resampler | None = None
        self._last_end = float("-inf")

    @property
    def speaker(self) -> Speaker:
        return self._speaker

    def start(self, on_frame: FrameCallback, clock: Clock) -> None:
        if self._pa is not None:
            msg = "La fuente ya está en marcha."
            raise RuntimeError(msg)
        pa = self._backend.factory()
        self._pa = pa
        try:
            info = _find(pa, self._backend, self.device)
            rate = round(float(info["defaultSampleRate"]))
            channels = int(info["maxInputChannels"])
            self._resampler = Resampler(rate, channels)
            self._on_frame, self._clock = on_frame, clock
            self._last_end = float("-inf")
            self._running = True
            self._stream = pa.open(
                rate,
                channels,
                self._backend.float32,
                True,
                input_device_index=int(info["index"]),
                frames_per_buffer=round(rate * BLOCK_SECONDS),
                start=False,
                stream_callback=self._callback,
            )
            self._stream.start_stream()
        except AudioDeviceError:
            self._release_quietly()
            raise
        except Exception as exc:
            self._release_quietly()
            kind = type(exc).__name__
            msg = f"No se pudo abrir {self.device.kind.with_article} «{self.device.name}» ({kind})."
            params = {"kind": self.device.kind.value, "name": self.device.name, "error": kind}
            raise AudioDeviceError(msg, Notice(NoticeCode.DEVICE_FAILED, params)) from exc

    def stop(self) -> None:
        """Para y cierra el flujo y libera la librería, aunque alguno de los pasos falle.

        No se puede llamar desde `on_frame`: el *callback* tiene el cerrojo mientras entrega.
        """
        with self._lock:
            self._running = False
        stream, pa = self._stream, self._pa
        self._stream, self._pa = None, None
        try:
            if stream is not None:
                try:
                    stream.stop_stream()
                finally:
                    stream.close()
        finally:
            if pa is not None:
                pa.terminate()

    def _release_quietly(self) -> None:
        """Libera tras un arranque fallido sin tapar el error original con otro del cierre."""
        try:
            self.stop()
        except Exception as exc:
            logger.warning("Cerrar tras un arranque fallido también falló: %s", type(exc).__name__)

    def _callback(
        self, in_data: bytes | None, frame_count: int, time_info: Mapping[str, float], status: int
    ) -> tuple[bytes | None, int]:
        with self._lock:
            if self._running and in_data and self._resampler is not None:
                try:
                    self._deliver(self._resampler, in_data)
                except Exception as exc:
                    # Solo el tipo: nunca audio. Una excepción hacia PortAudio pararía el flujo.
                    kind = type(exc).__name__
                    logger.warning("La captura de %s falló con un bloque: %s", self._speaker, kind)
        return None, self._backend.keep_going

    def _deliver(self, resampler: Resampler, in_data: bytes) -> None:
        samples = resampler.process(np.frombuffer(in_data, dtype=np.float32))
        if len(samples) == 0:
            return
        duration = len(samples) / SAMPLE_RATE
        start = max(self._clock() - duration, self._last_end)
        self._last_end = start + duration
        self._on_frame(AudioFrame(self._speaker, samples, start))


def _ignore(frame: AudioFrame) -> None:
    del frame


def _zero() -> float:
    return 0.0
