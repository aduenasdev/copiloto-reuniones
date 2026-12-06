"""Tipos de lo que usa `adapters/audio/wasapi.py` de PyAudioWPatch 0.2.12, que no trae los suyos."""

from collections.abc import Callable, Mapping
from typing import Any

# Los nombres son los de la librería: no se pueden cambiar.
paFloat32: int  # noqa: N816
paWASAPI: int  # noqa: N816
paContinue: int  # noqa: N816

StreamCallback = Callable[[bytes | None, int, Mapping[str, float], int], tuple[bytes | None, int]]

class Stream:
    def start_stream(self) -> None: ...
    def stop_stream(self) -> None: ...
    def close(self) -> None: ...
    def is_active(self) -> bool: ...

class PyAudio:
    def __init__(self) -> None: ...
    def terminate(self) -> None: ...
    def get_device_count(self) -> int: ...
    def get_device_info_by_index(self, device_index: int) -> dict[str, Any]: ...
    def get_host_api_info_by_type(self, host_api_type: int) -> dict[str, Any]: ...
    def get_default_wasapi_loopback(self) -> dict[str, Any]: ...
    def open(
        self,
        rate: int,
        channels: int,
        format: int,
        input: bool = ...,
        output: bool = ...,
        input_device_index: int | None = ...,
        output_device_index: int | None = ...,
        frames_per_buffer: int = ...,
        start: bool = ...,
        stream_callback: StreamCallback | None = ...,
    ) -> Stream: ...
