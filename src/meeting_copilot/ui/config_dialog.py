"""Diálogo de configuración (spec `configuracion`).

Los selectores salen de `SessionSetup.options()`: ni un dispositivo ni un motor escrito aquí.
Mientras está abierto, mide el micrófono y la salida elegidos; al cerrarse, no queda ninguna fuente
abierta.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Sequence
from pathlib import Path

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from meeting_copilot.app.session_setup import Options, SessionSetup
from meeting_copilot.core.errors import AudioDeviceError
from meeting_copilot.core.model import (
    NO_GENERATOR,
    SYSTEM_LANGUAGE,
    AudioDevice,
    AudioFrame,
    AudioLevel,
    EngineOption,
    Settings,
    Speaker,
    ThemeChoice,
)
from meeting_copilot.core.ports import AudioSource
from meeting_copilot.ui.i18n import LANGUAGES
from meeting_copilot.ui.i18n.notices import render
from meeting_copilot.ui.icons import Icon
from meeting_copilot.ui.look import IconFactory, Look
from meeting_copilot.ui.main_window import LevelMeter

logger = logging.getLogger(__name__)


class _Levels(QObject):
    """Los niveles de las fuentes de prueba llegan desde otros hilos: por señal."""

    level = Signal(object)


class TestMeters:
    """Abre solo la fuente elegida de cada tipo, para medirla, y la cierra al cambiar o al salir."""

    def __init__(self, setup: SessionSetup, on_level: Callable[[AudioLevel], None]) -> None:
        self._setup = setup
        self._levels = _Levels()
        self._levels.level.connect(on_level)
        self._open: dict[Speaker, AudioSource] = {}
        self._origin = time.monotonic()

    @property
    def open_sources(self) -> int:
        return len(self._open)

    def measure(self, device: AudioDevice | None, speaker: Speaker) -> None:
        self._close(speaker)
        if device is None:
            return
        try:
            source = self._setup.devices.open(device)
            self._open[speaker] = source
            source.start(self._on_frame, lambda: time.monotonic() - self._origin)
        except AudioDeviceError as exc:
            logger.info("No se pudo medir un dispositivo: %s", exc)
            self._open.pop(speaker, None)

    def close(self) -> None:
        for speaker in list(self._open):
            self._close(speaker)

    def _on_frame(self, frame: AudioFrame) -> None:
        self._levels.level.emit(AudioLevel.of(frame))

    def _close(self, speaker: Speaker) -> None:
        source = self._open.pop(speaker, None)
        if source is not None:
            try:
                source.stop()
            except Exception as exc:
                logger.warning("Una fuente de prueba falló al cerrar: %s", type(exc).__name__)


class _Form:
    """Rejilla de tres columnas: etiqueta, control y un extra (medidor, estado o botón)."""

    def __init__(self, owner: QWidget) -> None:
        self.owner = owner
        self.grid = QGridLayout()
        self.grid.setColumnStretch(1, 1)
        self.row = 0

    def section(self, title: str) -> None:
        label = QLabel(title.upper(), self.owner)
        label.setObjectName("sectionTitle")
        self.grid.addWidget(label, self.row, 0, 1, 3)
        self.row += 1

    def field(self, label: str, widget: QWidget, extra: QWidget | None = None) -> None:
        self.grid.addWidget(QLabel(label, self.owner), self.row, 0)
        self.grid.addWidget(widget, self.row, 1)
        if extra is not None:
            self.grid.addWidget(extra, self.row, 2)
        self.row += 1

    def wide(self, widget: QWidget) -> None:
        self.grid.addWidget(widget, self.row, 1, 1, 2)
        self.row += 1


class ConfigDialog(QDialog):
    """La configuración mínima: nueve campos. Guardar devuelve `Accepted` y `settings()`."""

    def __init__(
        self,
        setup: SessionSetup,
        current: Settings,
        look: Look,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._setup = setup
        self._t = look.t
        self._current = current
        self._options: Options = setup.options()
        self.setWindowTitle(look.t.settings_title)
        self.setMinimumWidth(560)
        root = QVBoxLayout(self)
        form = _Form(self)
        root.addLayout(form.grid)
        self._build_audio(form, look)
        self._build_engines(form)
        self._build_saving(form, look)
        self._build_panel(form)
        root.addLayout(self._build_buttons())
        self.meters = TestMeters(setup, self._on_level)
        self._fill(current)
        self.microphone.currentIndexChanged.connect(self._on_microphone)
        self.output.currentIndexChanged.connect(self._on_output)
        self.detector.currentIndexChanged.connect(self._on_engine)
        self.recognizer.currentIndexChanged.connect(self._on_engine)
        self.generator.currentIndexChanged.connect(self._on_engine)
        self.refresh.clicked.connect(self._refresh)
        self.choose.clicked.connect(self._choose_folder)
        self.cancel_button.clicked.connect(self.reject)
        self.save_button.clicked.connect(self.accept)
        self.finished.connect(self._on_finished)
        self._measure(Speaker.YO)
        self._measure(Speaker.OTROS)

    def _build_audio(self, form: _Form, look: Look) -> None:
        t = look.t
        form.section(t.section_audio)
        self.microphone = QComboBox(self)
        self.me_meter = LevelMeter(Speaker.YO, look.palette, self)
        form.field(t.microphone_label, self.microphone, self.me_meter)
        self.output = QComboBox(self)
        self.others_meter = LevelMeter(Speaker.OTROS, look.palette, self)
        form.field(t.output_label, self.output, self.others_meter)
        self.refresh = QPushButton(look.icon(Icon.REFRESH), t.refresh_devices, self)
        form.wide(self.refresh)

    def _build_engines(self, form: _Form) -> None:
        t = self._t
        form.section(t.section_engines)
        self.detector = QComboBox(self)
        self.detector_state = QLabel(self)
        form.field(t.detector_label, self.detector, self.detector_state)
        self.recognizer = QComboBox(self)
        self.recognizer_state = QLabel(self)
        form.field(t.recognizer_label, self.recognizer, self.recognizer_state)
        self.generator = QComboBox(self)
        self.generator_state = QLabel(self)
        form.field(t.generator_label, self.generator, self.generator_state)
        self.reason = QLabel(self)
        self.reason.setObjectName("muted")
        self.reason.setWordWrap(True)
        self.reason.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        form.wide(self.reason)

    def _build_saving(self, form: _Form, look: Look) -> None:
        t = self._t
        form.section(t.section_saving)
        self.folder = QLineEdit(str(self._current.folder), self)
        self.choose = QPushButton(look.icon(Icon.FOLDER), t.choose_folder, self)
        form.field(t.folder_label, self.folder, self.choose)

    def _build_panel(self, form: _Form) -> None:
        t, current = self._t, self._current
        form.section(t.section_panel)
        self.theme = QComboBox(self)
        for text, choice in (
            (t.theme_system, ThemeChoice.SYSTEM),
            (t.theme_dark, ThemeChoice.DARK),
            (t.theme_light, ThemeChoice.LIGHT),
        ):
            self.theme.addItem(text, choice.value)
        self.theme.setCurrentIndex(max(self.theme.findData(current.theme.value), 0))
        form.field(t.theme_label, self.theme)
        self.language = QComboBox(self)
        self.language.addItem(t.language_system, SYSTEM_LANGUAGE)
        for code, texts in LANGUAGES.items():
            self.language.addItem(texts.language_name, code)
        self.language.setCurrentIndex(max(self.language.findData(current.language), 0))
        form.field(t.language_label, self.language)
        self.on_top = QCheckBox(t.always_on_top, self)
        self.on_top.setChecked(current.always_on_top)
        form.wide(self.on_top)

    def _build_buttons(self) -> QHBoxLayout:
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.cancel_button = QPushButton(self._t.cancel_button, self)
        self.save_button = QPushButton(self._t.save_button, self)
        self.save_button.setObjectName("primary")
        self.save_button.setDefault(True)
        buttons.addWidget(self.cancel_button)
        buttons.addWidget(self.save_button)
        return buttons

    def _on_microphone(self, _index: int) -> None:
        self._measure(Speaker.YO)

    def _on_output(self, _index: int) -> None:
        self._measure(Speaker.OTROS)

    def _on_engine(self, _index: int) -> None:
        self._update_engines()

    def _on_finished(self, _result: int) -> None:
        self.meters.close()

    # --- valores ---------------------------------------------------------------------------

    def settings(self) -> Settings:
        return Settings(
            microphone=str(self.microphone.currentData() or ""),
            output=str(self.output.currentData() or ""),
            detector=str(self.detector.currentData() or ""),
            recognizer=str(self.recognizer.currentData() or ""),
            generator=str(self.generator.currentData() or NO_GENERATOR),
            folder=Path(self.folder.text().strip() or str(self._current.folder)),
            theme=ThemeChoice(str(self.theme.currentData())),
            language=str(self.language.currentData()),
            always_on_top=self.on_top.isChecked(),
        )

    def _fill(self, current: Settings) -> None:
        self._fill_devices(self.microphone, self._options.microphones, current.microphone)
        self._fill_devices(self.output, self._options.outputs, current.output)
        self._fill_engines(self.detector, self._options.detectors, current.detector)
        self._fill_engines(self.recognizer, self._options.recognizers, current.recognizer)
        self._fill_engines(self.generator, self._options.generators, current.generator)
        self.generator.insertItem(0, self._t.generator_none, NO_GENERATOR)
        self.generator.setCurrentIndex(max(self.generator.findData(current.generator), 0))
        self._update_engines()

    def _fill_devices(self, combo: QComboBox, devices: Sequence[AudioDevice], chosen: str) -> None:
        combo.blockSignals(True)
        combo.clear()
        for device in devices:
            text = (
                self._t.device_default.format(name=device.name)
                if device.is_default
                else device.name
            )
            combo.addItem(text, device.name)
        if chosen and combo.findData(chosen) < 0:
            combo.addItem(self._t.device_not_found.format(name=chosen), chosen)
        if not devices and not chosen:
            combo.addItem(self._t.device_none, "")
        combo.setCurrentIndex(max(combo.findData(chosen), 0))
        combo.blockSignals(False)

    def _fill_engines(self, combo: QComboBox, engines: Sequence[EngineOption], chosen: str) -> None:
        combo.clear()
        for engine in engines:
            combo.addItem(engine.label, engine.name)
        combo.setCurrentIndex(max(combo.findData(chosen), 0))

    def _engine(self, combo: QComboBox, engines: Sequence[EngineOption]) -> EngineOption | None:
        name = combo.currentData()
        return next((e for e in engines if e.name == name), None)

    def _update_engines(self) -> None:
        """El estado de cada motor.

        Un detector o un motor de voz que falta impide guardar. Un modelo de texto que falta, no:
        solo deja la reunión sin resumen (spec `configuracion`).
        """
        reasons: list[str] = []
        ready = True
        for combo, label, engines, required in (
            (self.detector, self.detector_state, self._options.detectors, True),
            (self.recognizer, self.recognizer_state, self._options.recognizers, True),
            (self.generator, self.generator_state, self._options.generators, False),
        ):
            engine = self._engine(combo, engines)
            if engine is None and not required:  # «Ninguno»
                label.setText("")
                continue
            available = engine is not None and engine.available
            ready = ready and (available or not required)
            self._show_state(label, available=available)
            if engine is not None and engine.reason is not None:
                reasons.append(render(self._t, engine.reason))
        self.reason.setText("\n".join(reasons))
        self.reason.setVisible(bool(reasons))
        self.save_button.setEnabled(ready)

    def _show_state(self, label: QLabel, *, available: bool) -> None:
        label.setText(self._t.engine_ready if available else self._t.engine_missing)
        label.setProperty("engine", "ready" if available else "missing")
        label.style().unpolish(label)
        label.style().polish(label)

    # --- medidores y acciones --------------------------------------------------------------

    def _device(self, combo: QComboBox, devices: Sequence[AudioDevice]) -> AudioDevice | None:
        name = combo.currentData()
        return next((d for d in devices if d.name == name), None)

    def _measure(self, speaker: Speaker) -> None:
        if speaker is Speaker.YO:
            self.me_meter.reset()
            self.meters.measure(self._device(self.microphone, self._options.microphones), speaker)
        else:
            self.others_meter.reset()
            self.meters.measure(self._device(self.output, self._options.outputs), speaker)

    def _on_level(self, level: AudioLevel) -> None:
        meter = self.me_meter if level.speaker is Speaker.YO else self.others_meter
        meter.set_level(level.rms)

    def _refresh(self) -> None:
        chosen = self.settings()
        self.meters.close()
        self._options = self._setup.options()
        self._fill(chosen)
        self._measure(Speaker.YO)
        self._measure(Speaker.OTROS)

    def restyle(self, icon: IconFactory) -> None:
        """Repinta los iconos con el color del tema, que Windows puede cambiar con esto abierto."""
        self.refresh.setIcon(icon(Icon.REFRESH))
        self.choose.setIcon(icon(Icon.FOLDER))

    def _choose_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(
            self, self._t.choose_folder_title, self.folder.text()
        )
        if folder:
            self.folder.setText(folder)
