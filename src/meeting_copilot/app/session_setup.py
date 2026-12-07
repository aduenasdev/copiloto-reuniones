"""Preparar una reunión: qué se puede elegir, la configuración por defecto y comprobarla.

La interfaz solo ve este caso de uso y `LiveSession`: los dispositivos salen de `AudioDevices` y los
motores de `EngineCatalog`, así que un motor nuevo aparece en los selectores sin tocar la interfaz.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from meeting_copilot.app.live_session import LiveSession
from meeting_copilot.core.errors import AudioDeviceError, EngineUnavailableError, SetupError
from meeting_copilot.core.model import (
    NO_GENERATOR,
    AudioDevice,
    DeviceKind,
    EngineKind,
    EngineOption,
    Notice,
    NoticeCode,
    Settings,
)
from meeting_copilot.core.ports import AudioDevices, EngineCatalog, SessionListener, TextGenerator

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Options:
    """Lo que ofrece cada selector de la configuración."""

    microphones: tuple[AudioDevice, ...]
    outputs: tuple[AudioDevice, ...]
    detectors: tuple[EngineOption, ...]
    recognizers: tuple[EngineOption, ...]
    generators: tuple[EngineOption, ...]


class SessionSetup:
    """Opciones, valores por defecto, comprobación y construcción de la sesión de una reunión."""

    def __init__(self, devices: AudioDevices, catalog: EngineCatalog, default_folder: Path) -> None:
        self._devices = devices
        self._catalog = catalog
        self._default_folder = default_folder

    @property
    def devices(self) -> AudioDevices:
        """Para los medidores de prueba de la configuración."""
        return self._devices

    def options(self) -> Options:
        """Dispositivos y motores de cada tipo. Si el audio no está, sin dispositivos."""
        try:
            found = self._devices.devices()
        except AudioDeviceError as exc:
            logger.warning("No se pudieron listar los dispositivos: %s", exc)
            found = []
        return Options(
            microphones=tuple(d for d in found if d.kind is DeviceKind.MICROFONO),
            outputs=tuple(d for d in found if d.kind is DeviceKind.SALIDA),
            detectors=tuple(self._catalog.engines(EngineKind.DETECTOR)),
            recognizers=tuple(self._catalog.engines(EngineKind.RECOGNIZER)),
            generators=tuple(self._catalog.engines(EngineKind.GENERATOR)),
        )

    def defaults(self) -> Settings:
        """Predeterminados de Windows, el primer motor disponible y la carpeta por defecto.

        El modelo de texto es el primero real y disponible; si no hay, «Ninguno» (nunca el falso).
        """
        options = self.options()
        return Settings(
            microphone=_default_device(options.microphones),
            output=_default_device(options.outputs),
            detector=_first_available(options.detectors),
            recognizer=_first_available(options.recognizers),
            folder=self._default_folder,
            generator=next(
                (e.name for e in options.generators if e.available and not e.fake), NO_GENERATOR
            ),
        )

    def problems(self, settings: Settings, options: Options | None = None) -> list[Notice]:
        """Lo que impide empezar con esta configuración. Vacío si se puede empezar.

        El modelo de texto no impide empezar: si falta, se avisa al parar y no se resume.
        """
        options = options or self.options()
        found: list[Notice] = []
        for kind, name, devices in (
            (DeviceKind.MICROFONO, settings.microphone, options.microphones),
            (DeviceKind.SALIDA, settings.output, options.outputs),
        ):
            if not any(d.name == name for d in devices):
                found.append(Notice(NoticeCode.DEVICE_MISSING, {"kind": kind.value, "name": name}))
        for kind, name, engines in (
            (EngineKind.DETECTOR, settings.detector, options.detectors),
            (EngineKind.RECOGNIZER, settings.recognizer, options.recognizers),
        ):
            engine = next((e for e in engines if e.name == name), None)
            if engine is None:
                params = {"engine": kind.value, "name": name}
                found.append(Notice(NoticeCode.ENGINE_MISSING, params))
            elif not engine.available and engine.reason is not None:
                found.append(engine.reason)
        return found

    def build(self, settings: Settings, listener: SessionListener) -> LiveSession:
        """La sesión de la reunión, sin empezar. Lanza `SetupError` si algo falta.

        Nunca abre otro dispositivo en lugar del guardado: si no está, lo dice.
        """
        options = self.options()
        problems = self.problems(settings, options)
        if problems:
            raise SetupError(problems)
        by_name = {(d.kind, d.name): d for d in (*options.microphones, *options.outputs)}
        try:
            sources = [
                self._devices.open(by_name[DeviceKind.MICROFONO, settings.microphone]),
                self._devices.open(by_name[DeviceKind.SALIDA, settings.output]),
            ]
            recognizer = self._catalog.recognizer(settings.recognizer)
            self._catalog.detector(settings.detector)  # que falle aquí y no en el hilo de trabajo
        except (AudioDeviceError, EngineUnavailableError) as exc:
            raise SetupError([exc.notice]) from exc
        catalog, detector = self._catalog, settings.detector
        return LiveSession(sources, lambda: catalog.detector(detector), recognizer, listener)

    def text_generator(self, settings: Settings) -> TextGenerator | None:
        """El modelo de texto para resumir, o `None` con «Ninguno». Lanza `SetupError` con el
        motivo si no se puede usar ahora (por ejemplo, Ollama cerrado)."""
        if settings.generator == NO_GENERATOR:
            return None
        options = self._catalog.engines(EngineKind.GENERATOR)
        engine = next((e for e in options if e.name == settings.generator), None)
        if engine is None:
            params = {"engine": EngineKind.GENERATOR.value, "name": settings.generator}
            raise SetupError([Notice(NoticeCode.ENGINE_MISSING, params)])
        if not engine.available and engine.reason is not None:
            raise SetupError([engine.reason])
        try:
            return self._catalog.generator(settings.generator)
        except EngineUnavailableError as exc:
            raise SetupError([exc.notice]) from exc


def _default_device(devices: tuple[AudioDevice, ...]) -> str:
    chosen = next((d for d in devices if d.is_default), devices[0] if devices else None)
    return chosen.name if chosen else ""


def _first_available(engines: tuple[EngineOption, ...]) -> str:
    chosen = next((e for e in engines if e.available), engines[0] if engines else None)
    return chosen.name if chosen else ""
