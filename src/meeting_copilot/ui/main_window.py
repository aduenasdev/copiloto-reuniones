"""Vista en vivo: la ventana principal (spec `panel`). Solo muestra; decide `panel.py`."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QRect, Qt, QTimer, Signal
from PySide6.QtGui import QCloseEvent, QColor, QIcon, QPainter, QPaintEvent
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from meeting_copilot.core.model import Notice, NoticeCode, Speaker, Utterance
from meeting_copilot.ui.i18n.notices import render
from meeting_copilot.ui.i18n.texts import Texts
from meeting_copilot.ui.icons import Icon
from meeting_copilot.ui.look import IconFactory
from meeting_copilot.ui.summary_zone import SummaryZone
from meeting_copilot.ui.theme import Palette
from meeting_copilot.ui.transcript import TranscriptModel, at_bottom, elapsed, make_view

METER_FLOOR_DB = -60.0
REPAINT_MS = 50


def level_fraction(rms: float) -> float:
    """Del valor eficaz (0 a 1) a la parte del medidor, en decibelios de -60 a 0."""
    if rms <= 0:
        return 0.0
    db = 20 * math.log10(rms)
    return min(max((db - METER_FLOOR_DB) / -METER_FLOOR_DB, 0.0), 1.0)


class LevelMeter(QWidget):
    """Medidor de nivel. Guarda el último valor y se repinta con un temporizador de 50 ms."""

    def __init__(
        self, speaker: Speaker, palette: Callable[[], Palette], parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.speaker = speaker
        self._palette = palette
        self.value = 0.0
        self._shown = 0.0
        self.setMinimumSize(90, 10)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._timer = QTimer(self)
        self._timer.setInterval(REPAINT_MS)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def set_level(self, rms: float) -> None:
        self.value = level_fraction(rms)

    def reset(self) -> None:
        self.value = 0.0
        self._tick()

    def _tick(self) -> None:
        if self._shown != self.value:
            self._shown = self.value
            self.update()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - nombre de Qt
        p = self._palette()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(p.border))
        painter.drawRoundedRect(self.rect(), 4, 4)
        width = round(self.width() * self._shown)
        if width:
            painter.setBrush(QColor(p.accent if self.speaker is Speaker.YO else p.others))
            painter.drawRoundedRect(QRect(0, 0, width, self.height()), 4, 4)
        painter.end()


@dataclass(slots=True)
class _Entry:
    severity: str
    text: Callable[[Texts], str]
    notice: Notice | None
    row: QWidget
    label: QLabel
    icon: QLabel
    button: QToolButton


class NoticeBand(QFrame):
    """Franja de avisos y errores. Los avisos de fuente silenciada se quitan solos."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("noticeBand")
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(10, 6, 10, 6)
        self._entries: list[_Entry] = []
        self._texts: Texts | None = None
        self._icon: IconFactory | None = None
        self.hide()

    @property
    def texts(self) -> list[str]:
        return [entry.label.text() for entry in self._entries]

    def add(
        self, severity: str, text: Callable[[Texts], str], notice: Notice | None = None
    ) -> None:
        if notice is not None and any(e.notice == notice for e in self._entries):
            return
        row = QWidget(self)
        line = QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        icon = QLabel(row)
        label = QLabel(row)
        label.setWordWrap(True)
        label.setProperty("severity", severity)
        button = QToolButton(row)
        button.setAutoRaise(True)
        line.addWidget(icon)
        line.addWidget(label, 1)
        line.addWidget(button)
        entry = _Entry(severity, text, notice, row, label, icon, button)
        button.clicked.connect(lambda: self.remove(entry))
        self._entries.append(entry)
        self._layout.addWidget(row)
        self._refresh(entry)
        self.show()

    def add_notice(self, severity: str, notice: Notice) -> None:
        self.add(severity, lambda t: render(t, notice), notice)

    def remove(self, entry: _Entry) -> None:
        if entry in self._entries:
            self._entries.remove(entry)
            entry.row.deleteLater()
        self.setVisible(bool(self._entries))

    def clear_silence(self, speaker: Speaker) -> None:
        for entry in list(self._entries):
            notice = entry.notice
            if (
                notice is not None
                and notice.code is NoticeCode.SOURCE_SILENT
                and notice.params.get("speaker") == speaker.value
            ):
                self.remove(entry)

    def clear(self) -> None:
        for entry in list(self._entries):
            self.remove(entry)

    def retranslate(self, t: Texts, icon: IconFactory) -> None:
        self._texts = t
        self._icon = icon
        for entry in self._entries:
            self._refresh(entry)

    def _refresh(self, entry: _Entry) -> None:
        if self._texts is None or self._icon is None:
            return
        entry.label.setText(entry.text(self._texts))
        entry.button.setToolTip(self._texts.dismiss)
        entry.button.setIcon(self._icon(Icon.CLOSE))
        kind = Icon.WARNING if entry.severity == "warning" else Icon.ERROR
        entry.icon.setPixmap(self._icon(kind).pixmap(16, 16))
        entry.label.style().unpolish(entry.label)
        entry.label.style().polish(entry.label)


class MainWindow(QMainWindow):
    """La ventana principal. Avisa de lo que pulsa el usuario con señales."""

    start_clicked = Signal()
    save_clicked = Signal()
    settings_clicked = Signal()
    meetings_clicked = Signal()
    close_requested = Signal()

    def __init__(self, texts: Callable[[], Texts], palette: Callable[[], Palette]) -> None:
        super().__init__()
        self._texts = texts
        self._palette = palette
        self.listening = False
        self.allow_close = False
        self.model = TranscriptModel(self)
        self._unseen: set[tuple[Speaker, float]] = set()
        """Filas que llegaron con la lista subida: mientras quede alguna, sale «Nuevas frases»."""
        self.resize(720, 560)

        central = QWidget(self)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_bar(central, palette))
        self.summary = SummaryZone(central)
        root.addWidget(self.summary)
        root.addWidget(self._build_body(central, texts, palette), 1)
        self.notices = NoticeBand(central)
        root.addWidget(self.notices)
        self.status_line = QLabel(central)
        self.status_line.setObjectName("statusLine")
        self.status_line.setContentsMargins(12, 4, 12, 4)
        root.addWidget(self.status_line)
        self.setCentralWidget(central)

        self.start_button.clicked.connect(self.start_clicked)
        self.save_button.clicked.connect(self.save_clicked)
        self.settings_button.clicked.connect(self.settings_clicked)
        self.meetings_button.clicked.connect(self.meetings_clicked)
        self.new_phrases.clicked.connect(self.scroll_to_end)
        self.view.verticalScrollBar().valueChanged.connect(self._on_scroll)
        self.model.modelReset.connect(self._update_hint)
        self.model.rowsInserted.connect(self._update_hint)
        self.model.rowsRemoved.connect(self._update_hint)
        self._update_hint()

    def _build_bar(self, parent: QWidget, palette: Callable[[], Palette]) -> QWidget:
        bar = QWidget(parent)
        bar.setObjectName("bar")
        grid = QGridLayout(bar)
        grid.setContentsMargins(12, 10, 12, 10)
        self.start_button = QPushButton(bar)
        self.start_button.setObjectName("primary")
        self.status_dot = QLabel(bar)
        self.status_dot.hide()
        self.status = QLabel(bar)
        self.timer_label = QLabel(bar)
        self.timer_label.setObjectName("muted")
        self.save_button = QPushButton(bar)
        self.settings_button = QToolButton(bar)
        self.meetings_button = QToolButton(bar)
        top = QHBoxLayout()
        for widget in (self.start_button, self.status_dot, self.status, self.timer_label):
            top.addWidget(widget)
        top.addStretch(1)
        for widget in (self.save_button, self.settings_button, self.meetings_button):
            top.addWidget(widget)
        grid.addLayout(top, 0, 0, 1, 3)
        self.title_label = QLabel(bar)
        self.title_edit = QLineEdit(bar)
        grid.addWidget(self.title_label, 1, 0)
        grid.addWidget(self.title_edit, 1, 1, 1, 2)
        self.me_label = QLabel(bar)
        self.me_meter = LevelMeter(Speaker.YO, palette, bar)
        self.me_device = QLabel(bar)
        self.others_label = QLabel(bar)
        self.others_meter = LevelMeter(Speaker.OTROS, palette, bar)
        self.others_device = QLabel(bar)
        for row, widgets in enumerate(
            (
                (self.me_label, self.me_meter, self.me_device),
                (self.others_label, self.others_meter, self.others_device),
            ),
            start=2,
        ):
            for column, widget in enumerate(widgets):
                grid.addWidget(widget, row, column)
        self.me_device.setObjectName("muted")
        self.others_device.setObjectName("muted")
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(2, 1)
        return bar

    def _build_body(
        self, parent: QWidget, texts: Callable[[], Texts], palette: Callable[[], Palette]
    ) -> QWidget:
        body = QWidget(parent)
        grid = QGridLayout(body)
        grid.setContentsMargins(8, 8, 8, 8)
        self.view = make_view(self.model, texts, palette, body)
        self.hint = QLabel(body)
        self.hint.setObjectName("hint")
        self.hint.setWordWrap(True)
        self.hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.new_phrases = QPushButton(body)
        self.new_phrases.setObjectName("newPhrases")
        self.new_phrases.hide()
        grid.addWidget(self.view, 0, 0)
        grid.addWidget(self.hint, 0, 0)
        bottom = Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignHCenter
        grid.addWidget(self.new_phrases, 0, 0, bottom)
        return body

    # --- filas -----------------------------------------------------------------------------

    def add_pending(self, speaker: Speaker, start: float, duration: float) -> None:
        self._keeping_bottom(
            (speaker, start), lambda: self.model.add_pending(speaker, start, duration)
        )

    def add_utterance(self, utterance: Utterance) -> None:
        key = (utterance.speaker, utterance.start)
        self._keeping_bottom(key, lambda: self.model.add_utterance(utterance))

    def _keeping_bottom(self, key: tuple[Speaker, float], change: Callable[[], None]) -> None:
        """Baja con la fila nueva solo si ya estaba abajo; si no, la apunta como no vista y avisa
        con «Nuevas frases»."""
        was_bottom = at_bottom(self.view)
        change()
        if was_bottom:
            self.view.scrollToBottom()
        else:
            self._unseen.add(key)
            self.new_phrases.show()

    def settle(self, speaker: Speaker, start: float) -> None:
        """Quita la fila «transcribiendo» que quedó sin texto. Si era lo único sin ver, también se
        quita «Nuevas frases». `settled` llega tras cada trozo: si el trozo ya es una frase, sigue
        sin ver."""
        if not self.model.settle(speaker, start):
            return
        self._unseen.discard((speaker, start))
        if not self._unseen:
            self.new_phrases.hide()

    def scroll_to_end(self) -> None:
        self.view.scrollToBottom()
        self._seen()

    def _on_scroll(self, _value: int) -> None:
        if at_bottom(self.view):
            self._seen()

    def _seen(self) -> None:
        self._unseen.clear()
        self.new_phrases.hide()

    def _update_hint(self) -> None:
        self.hint.setVisible(self.model.rowCount() == 0 and not self.listening)

    # --- estado ----------------------------------------------------------------------------

    def set_dot(self, dot: QIcon) -> None:
        """El punto rojo de «Escuchando», del color de peligro del tema."""
        self.status_dot.setPixmap(dot.pixmap(12, 12))

    def set_listening(self, listening: bool) -> None:
        self.listening = listening
        self.start_button.setProperty("listening", listening)
        self.start_button.style().unpolish(self.start_button)
        self.start_button.style().polish(self.start_button)
        self.status.setObjectName("listening" if listening else "muted")
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)
        self.timer_label.setVisible(listening)
        self.status_dot.setVisible(listening)
        if not listening:
            self.me_meter.reset()
            self.others_meter.reset()
        self._update_hint()

    def set_elapsed(self, seconds: float) -> None:
        self.timer_label.setText(elapsed(seconds))

    def set_devices(self, microphone: str, output: str) -> None:
        self.me_device.setText(microphone)
        self.others_device.setText(output)

    def set_status_line(self, text: str) -> None:
        self.status_line.setText(text)

    def retranslate(self, t: Texts, icon: IconFactory) -> None:
        self.setWindowTitle(t.app_name)
        self.start_button.setText(t.stop if self.listening else t.start)
        self.start_button.setIcon(icon(Icon.STOP if self.listening else Icon.START))
        self.status.setText(t.listening if self.listening else t.stopped)
        self.save_button.setText(t.save)
        self.save_button.setIcon(icon(Icon.SAVE))
        self.settings_button.setToolTip(t.settings)
        self.settings_button.setIcon(icon(Icon.SETTINGS))
        self.meetings_button.setToolTip(t.meetings)
        self.meetings_button.setIcon(icon(Icon.MEETINGS))
        self.title_label.setText(t.title_label)
        self.title_edit.setPlaceholderText(t.title_placeholder)
        self.me_label.setText(t.level_me)
        self.others_label.setText(t.level_others)
        self.hint.setText(t.empty_hint)
        self.new_phrases.setText(t.new_phrases)
        self.new_phrases.setIcon(icon(Icon.DOWN))
        self.notices.retranslate(t, icon)
        self.summary.retranslate(t, icon)
        self.view.doItemsLayout()
        self.view.viewport().update()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - nombre de Qt
        """Cerrar no sale: lo decide `panel.py` (a la bandeja o, sin bandeja, como Salir)."""
        if self.allow_close:
            event.accept()
            return
        event.ignore()
        self.close_requested.emit()
