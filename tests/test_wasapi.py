"""Adaptador WASAPI (spec `captura`) con una librería de audio falsa: sin tarjeta de sonido."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import numpy as np
import numpy.typing as npt
import pytest

from meeting_copilot.adapters.audio import wasapi
from meeting_copilot.adapters.audio.wasapi import Backend, StreamCallback, WasapiDevices
from meeting_copilot.core.errors import AudioDeviceError
from meeting_copilot.core.model import AudioDevice, AudioFrame, DeviceKind, Speaker

WASAPI, FLOAT32, CONTINUE = 13, 1, 0
MIC = "Varios micrófonos (Realtek(R) Audio)"
SPEAKERS = "Altavoces (Realtek(R) Audio)"
HDMI = "GFTY989 (HD Audio Driver for Display Audio)"
MEETING_TEXT = "texto privado de la reunión"


def info(
    index: int, name: str, *, api: int = 0, inputs: int = 0, loopback: bool = False
) -> dict[str, Any]:
    return {
        "index": index,
        "name": name,
        "hostApi": api,
        "maxInputChannels": inputs,
        "maxOutputChannels": 0 if inputs else 2,
        "defaultSampleRate": 48_000.0,
        "isLoopbackDevice": loopback,
    }


def system() -> list[dict[str, Any]]:
    """Lo que tiene este equipo: los mismos dispositivos en MME (api 1) y en WASAPI (api 0).

    Como en PortAudio, el índice es la posición en la lista.
    """
    return [
        info(0, "Micrófono (Realtek(R) Au", api=1, inputs=2),
        info(1, "Altavoces (Realtek(R) Au", api=1),
        info(2, HDMI),
        info(3, SPEAKERS),
        info(4, MIC, inputs=2),
        info(5, f"{HDMI} [Loopback]", inputs=2, loopback=True),
        info(6, f"{SPEAKERS} [Loopback]", inputs=2, loopback=True),
    ]


class FakeStream:
    def __init__(self, callback: StreamCallback, settings: dict[str, Any]) -> None:
        self.callback = callback
        self.settings = settings
        self.started = self.stopped = self.closed = False
        self.fail_start = self.fail_stop = False

    def start_stream(self) -> None:
        if self.fail_start:
            raise OSError("[Errno -9999] Unanticipated host error")
        self.started = True

    def stop_stream(self) -> None:
        self.stopped = True
        if self.fail_stop:
            raise OSError("[Errno -9988] Stream is stopped")

    def close(self) -> None:
        self.closed = True

    def feed(self, block: npt.NDArray[np.floating]) -> tuple[bytes | None, int]:
        frames = len(block) // int(self.settings["channels"])
        times: Mapping[str, float] = {}
        return self.callback(block.astype(np.float32).tobytes(), frames, times, 0)


class FakePyAudio:
    def __init__(self, world: World) -> None:
        self.world = world
        world.instances.append(self)
        self.terminated = False

    def terminate(self) -> None:
        self.terminated = True

    def get_device_count(self) -> int:
        return len(self.world.devices)

    def get_device_info_by_index(self, device_index: int) -> dict[str, Any]:
        return dict(self.world.devices[device_index])

    def get_host_api_info_by_type(self, host_api_type: int) -> dict[str, Any]:
        if host_api_type != WASAPI or self.world.no_wasapi:
            raise OSError("no hay WASAPI")
        mic = next((d["index"] for d in self.world.devices if d["name"] == MIC), -1)
        return {"index": 0, "defaultInputDevice": mic}

    def get_default_wasapi_loopback(self) -> dict[str, Any]:
        if self.world.no_default_loopback:
            raise LookupError("sin loopback")
        name = f"{HDMI} [Loopback]"
        return next(dict(d) for d in self.world.devices if d["name"] == name)

    def open(
        self,
        rate: int,
        channels: int,
        format: int,
        input: bool = False,
        *,
        input_device_index: int | None = None,
        frames_per_buffer: int = 1024,
        start: bool = True,
        stream_callback: StreamCallback | None = None,
    ) -> FakeStream:
        if self.world.open_fails:
            raise OSError("[Errno -9996] Invalid device")
        assert stream_callback is not None
        settings: dict[str, Any] = {
            "rate": rate,
            "channels": channels,
            "format": format,
            "input": input,
            "input_device_index": input_device_index,
            "frames_per_buffer": frames_per_buffer,
            "start": start,
        }
        stream = FakeStream(stream_callback, settings)
        stream.fail_start = stream.fail_stop = self.world.stream_fails
        self.world.streams.append(stream)
        return stream


class World:
    def __init__(self) -> None:
        self.devices = system()
        self.instances: list[FakePyAudio] = []
        self.streams: list[FakeStream] = []
        self.no_wasapi = False
        self.no_default_loopback = False
        self.open_fails = False
        self.stream_fails = False

    def backend(self) -> Backend:
        def factory() -> FakePyAudio:
            return FakePyAudio(self)

        return Backend(factory=factory, float32=FLOAT32, wasapi=WASAPI, keep_going=CONTINUE)

    def all_released(self) -> bool:
        return all(pa.terminated for pa in self.instances)

    def remove(self, name: str) -> None:
        self.devices = [d for d in self.devices if not str(d["name"]).startswith(name)]


@pytest.fixture
def world() -> World:
    return World()


def device(devices: WasapiDevices, kind: DeviceKind, name: str) -> AudioDevice:
    return next(d for d in devices.devices() if d.kind is kind and d.name == name)


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def ignore(frame: AudioFrame) -> None:
    del frame


BLOCK = np.full(9600, 0.1, dtype=np.float32)  # 100 ms a 48 kHz estéreo


# ------------------------------------------------------------------ dispositivos


def test_wasapi_lista_solo_wasapi_sin_sufijo(world: World) -> None:
    devices = WasapiDevices(world.backend()).devices()
    assert devices == [
        AudioDevice(MIC, DeviceKind.MICROFONO, is_default=True),
        AudioDevice(HDMI, DeviceKind.SALIDA, is_default=True),
        AudioDevice(SPEAKERS, DeviceKind.SALIDA, is_default=False),
    ]
    for kind in DeviceKind:
        assert sum(d.is_default for d in devices if d.kind is kind) <= 1
    assert world.all_released()


def test_wasapi_sin_salida_predeterminada(world: World) -> None:
    world.no_default_loopback = True
    devices = WasapiDevices(world.backend()).devices()
    assert not any(d.is_default for d in devices if d.kind is DeviceKind.SALIDA)


def test_wasapi_sin_wasapi(world: World) -> None:
    world.no_wasapi = True
    with pytest.raises(AudioDeviceError, match="WASAPI"):
        WasapiDevices(world.backend()).devices()
    assert world.all_released()


def test_wasapi_hablante_segun_el_tipo(world: World) -> None:
    devices = WasapiDevices(world.backend())
    assert devices.open(device(devices, DeviceKind.MICROFONO, MIC)).speaker is Speaker.YO
    assert devices.open(device(devices, DeviceKind.SALIDA, SPEAKERS)).speaker is Speaker.OTROS


def test_wasapi_dispositivo_desconectado_al_abrir(world: World) -> None:
    devices = WasapiDevices(world.backend())
    speakers = device(devices, DeviceKind.SALIDA, SPEAKERS)
    world.remove(SPEAKERS)
    with pytest.raises(
        AudioDeviceError, match=r"No encuentro la salida «Altavoces \(Realtek\(R\) Audio\)»"
    ):
        devices.open(speakers)
    assert not world.streams
    assert world.all_released()


def test_wasapi_dispositivo_desconectado_al_arrancar(world: World) -> None:
    devices = WasapiDevices(world.backend())
    source = devices.open(device(devices, DeviceKind.MICROFONO, MIC))
    world.remove(MIC)
    with pytest.raises(AudioDeviceError, match="desconectado"):
        source.start(ignore, Clock())
    assert not world.streams
    assert world.all_released()


def test_wasapi_busca_por_nombre_aunque_cambie_el_indice(world: World) -> None:
    devices = WasapiDevices(world.backend())
    source = devices.open(device(devices, DeviceKind.SALIDA, SPEAKERS))
    world.devices.insert(0, info(99, "Auriculares USB", api=1))  # todo se desplaza un puesto
    for position, d in enumerate(world.devices):
        d["index"] = position
    source.start(ignore, Clock())
    assert world.streams[-1].settings["input_device_index"] == 7
    source.stop()


# ------------------------------------------------------------------ captura


def test_wasapi_abre_en_callback_con_el_formato_del_dispositivo(world: World) -> None:
    devices = WasapiDevices(world.backend())
    source = devices.open(device(devices, DeviceKind.SALIDA, SPEAKERS))
    source.start(ignore, Clock())
    stream = world.streams[-1]
    assert stream.settings == {
        "rate": 48_000,
        "channels": 2,
        "format": FLOAT32,
        "input": True,
        "input_device_index": 6,
        "frames_per_buffer": 4800,
        "start": False,
    }
    assert stream.started
    with pytest.raises(RuntimeError, match="ya está en marcha"):
        source.start(ignore, Clock())
    source.stop()


def test_wasapi_bloques_del_dispositivo(world: World) -> None:
    devices = WasapiDevices(world.backend())
    source = devices.open(device(devices, DeviceKind.SALIDA, SPEAKERS))
    frames: list[AudioFrame] = []
    clock = Clock()
    source.start(frames.append, clock)
    stream = world.streams[-1]
    t = np.arange(48_000) / 48_000
    stereo = np.repeat((0.3 * np.sin(2 * np.pi * 440 * t))[:, None], 2, axis=1).reshape(-1)
    for i in range(10):
        clock.now = 0.1 * (i + 1)
        assert stream.feed(stereo[i * 9600 : (i + 1) * 9600]) == (None, CONTINUE)
    source.stop()
    assert len(frames) == 10
    assert all(f.speaker is Speaker.OTROS and f.samples.dtype == np.float32 for f in frames)
    assert abs(sum(len(f.samples) for f in frames) - 16_000) <= len(frames)
    starts = [f.start for f in frames]
    assert starts == sorted(starts)


def test_wasapi_hora_tras_una_pausa_del_loopback(world: World) -> None:
    devices = WasapiDevices(world.backend())
    source = devices.open(device(devices, DeviceKind.SALIDA, SPEAKERS))
    frames: list[AudioFrame] = []
    clock = Clock()
    source.start(frames.append, clock)
    stream = world.streams[-1]
    clock.now = 1.0
    stream.feed(BLOCK)
    clock.now = 6.1  # cinco segundos sin que suene nada
    stream.feed(BLOCK)
    source.stop()
    second = frames[1]
    assert second.start == pytest.approx(6.1 - second.duration)
    assert second.start > frames[0].end + 4


def test_wasapi_jitter_no_va_hacia_atras(world: World) -> None:
    devices = WasapiDevices(world.backend())
    source = devices.open(device(devices, DeviceKind.MICROFONO, MIC))
    frames: list[AudioFrame] = []
    clock = Clock()
    source.start(frames.append, clock)
    stream = world.streams[-1]
    clock.now = 1.0
    stream.feed(BLOCK)
    clock.now = 1.02  # el siguiente llega antes de lo que dura el anterior
    stream.feed(BLOCK)
    source.stop()
    assert frames[1].start == pytest.approx(frames[0].end)


def test_wasapi_fallo_dentro_del_callback(world: World, caplog: pytest.LogCaptureFixture) -> None:
    devices = WasapiDevices(world.backend())
    source = devices.open(device(devices, DeviceKind.MICROFONO, MIC))
    received: list[AudioFrame] = []

    def on_frame(frame: AudioFrame) -> None:
        received.append(frame)
        if len(received) == 1:
            raise ValueError(MEETING_TEXT)

    source.start(on_frame, Clock())
    stream = world.streams[-1]
    with caplog.at_level(logging.WARNING, logger=wasapi.__name__):
        assert stream.feed(BLOCK) == (None, CONTINUE)
    assert stream.feed(BLOCK) == (None, CONTINUE)
    source.stop()
    assert len(received) == 2
    assert "ValueError" in caplog.text
    assert MEETING_TEXT not in caplog.text


def test_wasapi_parar(world: World) -> None:
    devices = WasapiDevices(world.backend())
    source = devices.open(device(devices, DeviceKind.MICROFONO, MIC))
    received: list[AudioFrame] = []
    source.start(received.append, Clock())
    stream = world.streams[-1]
    source.stop()
    assert stream.stopped and stream.closed
    assert world.all_released()
    assert stream.feed(BLOCK) == (None, CONTINUE)
    assert received == []
    source.stop()  # dos veces no falla


def test_wasapi_bloque_vacio(world: World) -> None:
    devices = WasapiDevices(world.backend())
    source = devices.open(device(devices, DeviceKind.MICROFONO, MIC))
    received: list[AudioFrame] = []
    source.start(received.append, Clock())
    stream = world.streams[-1]
    assert stream.callback(None, 0, {}, 0) == (None, CONTINUE)
    assert stream.feed(np.zeros(1, dtype=np.float32)) == (None, CONTINUE)  # media trama
    source.stop()
    assert received == []


def test_wasapi_error_al_abrir(world: World) -> None:
    devices = WasapiDevices(world.backend())
    source = devices.open(device(devices, DeviceKind.MICROFONO, MIC))
    world.open_fails = True
    with pytest.raises(
        AudioDeviceError, match=r"No se pudo abrir el micrófono «Varios micrófonos.*» \(OSError\)"
    ):
        source.start(ignore, Clock())
    assert world.all_released()
    world.open_fails = False  # la fuente queda parada y se puede volver a intentar
    source.start(ignore, Clock())
    source.stop()


def test_wasapi_backend_por_defecto_es_pyaudiowpatch() -> None:
    pyaudiowpatch = pytest.importorskip("pyaudiowpatch")
    backend = wasapi.default_backend()
    assert backend.factory is pyaudiowpatch.PyAudio
    assert (backend.float32, backend.wasapi, backend.keep_going) == (
        pyaudiowpatch.paFloat32,
        pyaudiowpatch.paWASAPI,
        pyaudiowpatch.paContinue,
    )
    assert WasapiDevices().backend == backend


def test_wasapi_fallo_al_arrancar_y_al_cerrar(world: World) -> None:
    devices = WasapiDevices(world.backend())
    source = devices.open(device(devices, DeviceKind.MICROFONO, MIC))
    world.stream_fails = True
    with pytest.raises(AudioDeviceError, match=r"No se pudo abrir el micrófono .* \(OSError\)"):
        source.start(ignore, Clock())
    assert world.streams[-1].closed
    assert world.all_released()
