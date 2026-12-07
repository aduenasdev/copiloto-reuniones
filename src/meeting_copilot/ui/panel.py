"""El panel: une la ventana, la bandeja, la configuración y la sesión, y decide qué pasa.

Solo conoce `app` y `core` (ADR 0005): recibe de `bootstrap.py` un `SessionSetup`, un
`SettingsStore` y un `MeetingArchive`. Una transcripción se guarda solo cuando el usuario lo pide:
con Guardar o contestando la pregunta al parar, al empezar otra reunión o al salir (ADR 0007).
"""

from __future__ import annotations

import logging
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from functools import partial
from pathlib import Path

from PySide6.QtCore import QLocale, QObject, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QSystemTrayIcon, QWidget

from meeting_copilot.app.live_session import LiveSession
from meeting_copilot.app.session_setup import SessionSetup
from meeting_copilot.app.summary import Labels, Progress, Summarizer
from meeting_copilot.core.errors import AudioDeviceError, SettingsError, SetupError
from meeting_copilot.core.model import AudioLevel, Meeting, Notice, Settings, Speaker, Utterance
from meeting_copilot.core.ports import MeetingArchive, SettingsStore
from meeting_copilot.ui.bridge import SessionBridge, SummaryBridge
from meeting_copilot.ui.config_dialog import ConfigDialog
from meeting_copilot.ui.i18n import LANGUAGES, choose
from meeting_copilot.ui.i18n.notices import render
from meeting_copilot.ui.i18n.texts import Texts, plural
from meeting_copilot.ui.icons import Icon, make_icon
from meeting_copilot.ui.look import Look
from meeting_copilot.ui.main_window import MainWindow
from meeting_copilot.ui.meetings_dialog import MeetingsDialog
from meeting_copilot.ui.single_instance import SingleInstance
from meeting_copilot.ui.theme import Palette, ThemeController, load_fonts, text_font
from meeting_copilot.ui.transcript import elapsed
from meeting_copilot.ui.tray import Tray

logger = logging.getLogger(__name__)

CLOCK_MS = 1000


class Answer(Enum):
    """Respuesta a «¿Guardar la transcripción?»."""

    SAVE = "save"
    DISCARD = "discard"
    CANCEL = "cancel"


def _settings_unreadable(t: Texts) -> str:
    return t.notice_settings_unreadable


def _locked(t: Texts) -> str:
    return t.locked_while_listening


def _settings_save_failed(t: Texts, error: str) -> str:
    return t.notice_settings_save_failed.format(error=error)


def _save_failed(t: Texts, error: str) -> str:
    return t.notice_save_failed.format(error=error)


def summary_progress(t: Texts, progress: Progress) -> str:
    if progress.joining:
        return t.summary_joining
    if progress.parts > 1:
        return t.summary_part.format(part=progress.part, parts=progress.parts)
    return t.summary_working


def _summary_done(t: Texts) -> str:
    return t.summary_done


def _summary_cancelled(t: Texts) -> str:
    return t.summary_cancelled


def _summary_failed(t: Texts, notice: Notice) -> str:
    return render(t, notice)


def ask_save(parent: QWidget, t: Texts) -> Answer:  # pragma: no cover - diálogo modal real
    box = QMessageBox(QMessageBox.Icon.Question, t.ask_save_title, t.ask_save_body, parent=parent)
    save = box.addButton(t.save_button, QMessageBox.ButtonRole.AcceptRole)
    discard = box.addButton(t.discard_button, QMessageBox.ButtonRole.DestructiveRole)
    box.addButton(t.cancel_button, QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(save)
    box.exec()
    clicked = box.clickedButton()
    if clicked is save:
        return Answer.SAVE
    return Answer.DISCARD if clicked is discard else Answer.CANCEL


@dataclass(slots=True)
class _Meeting:
    """La reunión en curso o la última: su sesión, con qué configuración y si está guardada."""

    session: LiveSession
    settings: Settings
    path: Path | None = None
    saved_phrases: int = 0
    dismissed: bool = False
    stopped_at: datetime | None = None
    summarizer: Summarizer | None = None
    summary: str = ""
    summary_model: str = ""
    saved_summary: str = ""


@dataclass(frozen=True, slots=True)
class Services:
    """Lo que el panel recibe de `bootstrap.py`: casos de uso y puertos, nunca adaptadores."""

    setup: SessionSetup
    store: SettingsStore
    archive: MeetingArchive


class Panel(QObject):
    """El programa del panel. `quit_app` termina la aplicación (`QApplication.quit`)."""

    def __init__(
        self,
        app: QApplication,
        services: Services,
        *,
        system_languages: Sequence[str] | None = None,
        tray_available: bool | None = None,
    ) -> None:
        super().__init__(app)
        self._setup = services.setup
        self._store = services.store
        self._archive = services.archive
        self._system_languages = (
            list(system_languages)
            if system_languages is not None
            else QLocale.system().uiLanguages()
        )
        self.tray_available = (
            QSystemTrayIcon.isSystemTrayAvailable() if tray_available is None else tray_available
        )
        self.ask_save: Callable[[], Answer] = self._ask_save
        self.confirm_delete: Callable[[], bool] | None = None
        self.quit_app: Callable[[], None] = app.quit
        self.meeting: _Meeting | None = None
        self.settings_dialog: ConfigDialog | None = None
        self.meetings_dialog: MeetingsDialog | None = None
        self._hidden_notified = False
        self._summary_bridge: SummaryBridge | None = None
        self._icons: dict[tuple[Icon, str], QIcon] = {}
        unreadable = self._load_settings()
        self.language = choose(self.settings.language, self._system_languages)
        self.theme = ThemeController(app, self.settings.theme)
        self.bridge = self._new_bridge()
        self.window = MainWindow(self._texts, self._palette)
        self.window.setFont(text_font())
        self.tray = Tray(self)
        self._clock = QTimer(self)
        self._clock.setInterval(CLOCK_MS)
        self._clock.timeout.connect(self.tick)
        self._connect()
        self._apply_on_top()
        self.refresh()
        if unreadable:
            self.window.notices.add("warning", _settings_unreadable)
        if self.tray_available:
            self.tray.icon.show()

    def _load_settings(self) -> bool:
        """La configuración guardada, o la de por defecto. Verdadero si no se pudo leer."""
        try:
            saved = self._store.load()
        except SettingsError as exc:
            logger.warning("%s", exc)
            self.settings = self._setup.defaults()
            return True
        self.settings = saved or self._setup.defaults()
        return False

    def _new_bridge(self) -> SessionBridge:
        """Un puente por reunión: lo que llegue tarde de la anterior se descarta (`_current`)."""
        bridge = SessionBridge(self)
        bridge.utterance.connect(self.show_utterance)
        bridge.pending.connect(self._on_pending)
        bridge.settled.connect(self._on_settled)
        bridge.level.connect(self._on_level)
        bridge.warning.connect(self._on_warning)
        bridge.error.connect(self._on_error)
        return bridge

    def _current(self) -> bool:
        """Si el aviso viene de la reunión de ahora, no de una que ya se paró."""
        sender = self.sender()  # sin señal (una llamada directa) no es un puente
        return not isinstance(sender, SessionBridge) or sender is self.bridge

    def _connect(self) -> None:
        self.window.start_clicked.connect(self.toggle)
        self.window.save_clicked.connect(self.save)
        self.window.settings_clicked.connect(self.open_settings)
        self.window.meetings_clicked.connect(self.open_meetings)
        self.window.close_requested.connect(self.close_window)
        self.window.summary.cancel_clicked.connect(self.cancel_summary)
        self.tray.show_clicked.connect(self.show_window)
        self.tray.toggle_clicked.connect(self.toggle_window)
        self.tray.start_stop_clicked.connect(self.toggle)
        self.tray.save_clicked.connect(self.save)
        self.tray.meetings_clicked.connect(self.open_meetings)
        self.tray.settings_clicked.connect(self.open_settings)
        self.tray.folder_clicked.connect(self.open_folder)
        self.tray.quit_clicked.connect(self.quit)
        self.theme.changed.connect(self._on_theme_changed)

    def _texts(self) -> Texts:
        return self.t

    def _palette(self) -> Palette:
        return self.theme.palette

    def _ask_save(self) -> Answer:  # pragma: no cover - diálogo modal real
        return ask_save(self.window, self.t)

    def look(self) -> Look:
        return Look(self.t, self.icon, self._palette, QLocale(self.language))

    # --- estado ----------------------------------------------------------------------------

    @property
    def t(self) -> Texts:
        return LANGUAGES[self.language]

    @property
    def listening(self) -> bool:
        return self.meeting is not None and self.meeting.session.running

    @property
    def phrases(self) -> int:
        return 0 if self.meeting is None else len(self.meeting.session.transcript)

    @property
    def unsaved(self) -> bool:
        m = self.meeting
        if m is None or m.dismissed:
            return False
        return self.phrases > m.saved_phrases or m.summary != m.saved_summary

    def icon(self, which: Icon) -> QIcon:
        return self._colored(which, self.theme.palette.text)

    def _colored(self, which: Icon, color: str) -> QIcon:
        key = (which, color)
        if key not in self._icons:
            self._icons[key] = make_icon(which, color)
        return self._icons[key]

    def refresh(self) -> None:
        """Vuelve a poner textos, iconos y estado: al cambiar de idioma, de tema o de estado."""
        t = self.t
        self.window.retranslate(t, self.icon)
        self.window.set_dot(self._colored(Icon.DOT, self.theme.palette.danger))
        self.window.setWindowIcon(self.icon(Icon.APP_LISTENING if self.listening else Icon.APP))
        self.window.settings_button.setEnabled(not self.listening)
        self.window.save_button.setEnabled(self.phrases > 0)
        self.window.set_devices(self.settings.microphone, self.settings.output)
        self.tray.update(
            t,
            self.icon,
            listening=self.listening,
            can_save=self.phrases > 0,
            tooltip=self._tooltip(),
        )
        self._update_status()

    def _on_theme_changed(self) -> None:
        """Cambió el tema (Windows o la configuración) o se guardó la configuración: se repintan
        la ventana y los diálogos abiertos, con el idioma, los iconos y la carpeta de ahora."""
        self.refresh()
        if self.settings_dialog is not None:
            self.settings_dialog.restyle(self.icon)
        if self.meetings_dialog is not None:
            self.meetings_dialog.relook(self.look(), self.settings.folder)

    def _update_status(self) -> None:
        t = self.t
        s = self.meeting.settings if self.meeting else self.settings
        parts = [s.recognizer, s.detector, plural(self.phrases, t.phrases_one, t.phrases_other)]
        if self.meeting is not None and self.phrases:
            parts.append(t.unsaved if self.unsaved else t.saved)
        self.window.set_status_line(" · ".join(parts))

    def _seconds(self) -> float:
        m = self.meeting
        started = m.session.started_at if m else None
        if m is None or started is None:
            return 0.0
        end = m.stopped_at or datetime.now(started.tzinfo)
        return (end - started).total_seconds()

    def _tooltip(self) -> str:
        if self.listening:
            return self.t.tooltip_listening.format(elapsed=elapsed(self._seconds()))
        return self.t.tooltip_stopped

    def tick(self) -> None:
        """Cada segundo: el cronómetro y el texto del icono de la bandeja."""
        self.window.set_elapsed(self._seconds())
        self.tray.set_tooltip(self._tooltip())

    # --- reunión ---------------------------------------------------------------------------

    def toggle(self) -> None:
        if self.listening:
            self.stop()
        else:
            self.start()

    def start(self) -> None:
        if self.listening or not self._resolve_unsaved():
            return
        self.window.notices.clear()
        bridge = self._new_bridge()
        try:
            session = self._setup.build(self.settings, bridge)
            session.start()
        except SetupError as exc:
            for notice in exc.notices:
                self._notice("error", notice)
            return
        except AudioDeviceError as exc:
            self._notice("error", exc.notice)
            return
        # El resumen de la anterior se corta solo si la nueva ha empezado: si no, se conserva.
        self.cancel_summary()
        previous, self.bridge = self.bridge, bridge
        previous.deleteLater()
        self.meeting = _Meeting(session, self.settings)
        self.window.summary.reset()
        self.window.model.clear(session.started_at)
        self.window.scroll_to_end()
        self.window.set_listening(True)
        self.window.set_elapsed(0)
        self._clock.start()
        logger.info("Reunión empezada")
        self._notify_hidden(self.t.notify_started)
        self.refresh()

    def stop(self, answer: Answer | None = None) -> bool:
        """Para la reunión. Con frases sin guardar, pregunta antes; Cancelar la deja en marcha."""
        if not self.listening or self.meeting is None:
            return True
        if answer is None and self.unsaved:
            answer = self.ask_save()
        if answer is Answer.CANCEL:
            return False
        self._halt()
        if answer is Answer.SAVE:
            self.save()
        elif answer is Answer.DISCARD:
            self.meeting.dismissed = True
        self._notify_hidden(self.t.notify_stopped)
        if answer is not Answer.DISCARD:  # una reunión que el usuario tira no se resume
            self._summarize()
        self.refresh()
        return True

    def _halt(self) -> None:
        """Para la sesión (transcribe lo pendiente) sin preguntar."""
        if self.meeting is None or not self.meeting.session.running:
            return
        self.meeting.session.stop()
        started = self.meeting.session.started_at
        self.meeting.stopped_at = datetime.now(started.tzinfo if started else None)
        self._clock.stop()
        self.window.set_listening(False)
        logger.info("Reunión parada")

    def _resolve_unsaved(self) -> bool:
        """Antes de empezar otra reunión: si hay frases sin guardar, pregunta."""
        if not self.unsaved or self.meeting is None:
            return True
        answer = self.ask_save()
        if answer is Answer.CANCEL:
            return False
        if answer is Answer.SAVE:
            return self.save()
        self.meeting.dismissed = True
        return True

    def build_meeting(self) -> Meeting | None:
        m = self.meeting
        if m is None:
            return None
        transcript = m.session.transcript
        started = transcript.started_at
        if started is None or not transcript.utterances:
            return None
        t = self.t
        return Meeting(
            title=self.window.title_edit.text().strip() or t.default_title,
            started_at=started,
            duration_s=int(self._seconds()),
            microphone=m.settings.microphone,
            output=m.settings.output,
            detector=m.settings.detector,
            recognizer=m.settings.recognizer,
            utterances=transcript.utterances,
            language=self.language,
            label_me=t.me,
            label_others=t.others,
            path=m.path,
            summary=m.summary,
            summary_model=m.summary_model if m.summary else "",
            label_summary=t.summary_title if m.summary else "",
            label_transcript=t.transcript_heading if m.summary else "",
        )

    def save(self) -> bool:
        """Guarda lo que hay hasta ahora; si ya estaba guardada, en el mismo fichero."""
        meeting = self.build_meeting()
        if meeting is None or self.meeting is None:
            return False
        try:
            path = self._archive.save(meeting, self.meeting.settings.folder)
        except OSError as exc:
            error = type(exc).__name__
            logger.warning("No se pudo guardar la reunión: %s", error)
            self.window.notices.add("error", partial(_save_failed, error=error))
            return False
        self.meeting.path = path
        self.meeting.saved_phrases = len(meeting.utterances)
        self.meeting.saved_summary = meeting.summary
        self._notify(self.t.notify_saved)
        self.refresh()
        return True

    def quit(self) -> None:
        """Salir: pregunta si hay frases sin guardar, para la sesión y termina."""
        answer = self.ask_save() if self.unsaved else None
        if answer is Answer.CANCEL:
            return
        self._halt()
        if answer is Answer.SAVE and not self.save():
            return
        self.cancel_summary()
        self._close_dialogs()
        self.tray.icon.hide()
        self.window.allow_close = True
        self.window.close()
        logger.info("Panel cerrado")
        self.quit_app()

    # --- resumen (spec `resumen`) -----------------------------------------------------------

    def _summarize(self) -> None:
        """Al parar, con frases y un modelo de texto elegido, empieza el resumen en otro hilo.

        Si el modelo no está (Ollama cerrado, el modelo sin descargar o en la nube), lo dice en la
        franja de avisos y la reunión queda como estaba.
        """
        m = self.meeting
        if m is None or not m.session.transcript.utterances:
            return
        try:
            generator = self._setup.text_generator(m.settings)
        except SetupError as exc:
            for notice in exc.notices:
                self._notice("warning", notice)
            return
        if generator is None:
            return
        bridge = SummaryBridge(self)
        bridge.progress.connect(self._on_summary_progress)
        bridge.text.connect(self._on_summary_text)
        bridge.done.connect(self._on_summary_done)
        bridge.failed.connect(self._on_summary_failed)
        self._summary_bridge = bridge
        summarizer = Summarizer(generator, bridge)
        m.summarizer = summarizer
        m.summary_model = summarizer.model
        self.window.summary.begin()
        t = self.t
        summarizer.start(m.session.transcript, Labels(t.me, t.others))
        logger.info("Resumen empezado")

    @property
    def summarizing(self) -> bool:
        m = self.meeting
        return m is not None and m.summarizer is not None and m.summarizer.running

    def cancel_summary(self) -> None:
        """Cancela el resumen en marcha: el hilo deja de leer y cierra la respuesta del modelo.
        Lo que llegue tarde por el puente de ese resumen se descarta."""
        m = self.meeting
        if m is None or m.summarizer is None:
            return
        m.summarizer.cancel()
        m.summarizer = None
        self._drop_summary_bridge()
        self.window.summary.finish(_summary_cancelled)

    def _drop_summary_bridge(self) -> None:
        bridge, self._summary_bridge = self._summary_bridge, None
        if bridge is not None:
            bridge.deleteLater()

    def _summary_current(self) -> bool:
        """Si el aviso viene del resumen de ahora, no de uno cancelado. Un puente ya borrado deja
        `sender()` en `None`: por eso solo vale el puente vivo, nunca una llamada sin señal."""
        return self._summary_bridge is not None and self.sender() is self._summary_bridge

    def _on_summary_progress(self, progress: object) -> None:
        if isinstance(progress, Progress) and self._summary_current():
            self.window.summary.set_status(partial(summary_progress, progress=progress))

    def _on_summary_text(self, text: str) -> None:
        if self._summary_current():
            self.window.summary.append(text)

    def _on_summary_done(self, summary: str) -> None:
        m = self.meeting
        if m is None or not self._summary_current():
            return
        m.summarizer = None
        m.summary = summary
        self._drop_summary_bridge()
        self.window.summary.finish(_summary_done, summary)
        self._notify_hidden(self.t.notify_summary_done)
        self.refresh()

    def _on_summary_failed(self, notice: object) -> None:
        m = self.meeting
        if m is None or not isinstance(notice, Notice) or not self._summary_current():
            return
        m.summarizer = None
        self._drop_summary_bridge()
        self.window.summary.finish(partial(_summary_failed, notice=notice))
        self._notify_hidden(self.t.notify_summary_failed)

    # --- avisos ----------------------------------------------------------------------------

    def show_utterance(self, utterance: object) -> None:
        """Una frase de la sesión; la de una reunión ya parada se descarta."""
        if isinstance(utterance, Utterance) and self._current():
            self.window.add_utterance(utterance)
            self.refresh()

    def _on_pending(self, speaker: object, start: float, duration: float) -> None:
        if isinstance(speaker, Speaker) and self._current():
            self.window.add_pending(speaker, start, duration)

    def _on_settled(self, speaker: object, start: float) -> None:
        if isinstance(speaker, Speaker) and self._current():
            self.window.settle(speaker, start)

    def _on_warning(self, notice: object) -> None:
        if self._current():
            self._notice("warning", notice)

    def _on_error(self, notice: object) -> None:
        if self._current():
            self._notice("error", notice)

    def _on_level(self, level: object) -> None:
        if not isinstance(level, AudioLevel) or not self._current():
            return
        meter = self.window.me_meter if level.speaker is Speaker.YO else self.window.others_meter
        meter.set_level(level.rms)
        if level.rms > 0:
            self.window.notices.clear_silence(level.speaker)

    def _notice(self, severity: str, notice: object) -> None:
        if not isinstance(notice, Notice):
            return
        self.window.notices.add_notice(severity, notice)
        text = self.t.notify_warning if severity == "warning" else self.t.notify_error
        self._notify_hidden(text)

    def _notify(self, message: str) -> None:
        kind = Icon.APP_LISTENING if self.listening else Icon.APP
        self.tray.notify(self.t.app_name, message, self.icon(kind))

    def _notify_hidden(self, message: str) -> None:
        if not self.window.isVisible():
            self._notify(message)

    # --- ventana, bandeja y diálogos -------------------------------------------------------

    def show_window(self) -> None:
        self.window.show()
        self.window.setWindowState(
            (self.window.windowState() & ~Qt.WindowState.WindowMinimized)
            | Qt.WindowState.WindowActive
        )
        self.window.raise_()
        self.window.activateWindow()

    def toggle_window(self) -> None:
        if self.window.isVisible():
            self.window.hide()
        else:
            self.show_window()

    def close_window(self) -> None:
        """✕ esconde en la bandeja; sin bandeja, sale como Salir."""
        if not self.tray_available:
            self.quit()
            return
        self.window.hide()
        if not self._hidden_notified:
            self._hidden_notified = True
            self._notify(self.t.notify_hidden)

    def open_folder(self) -> None:  # pragma: no cover - abre el explorador de Windows
        folder = self.settings.folder
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def open_settings(self) -> None:
        if self.listening:
            self.window.notices.add("warning", _locked)
            return
        if self.settings_dialog is not None:
            self.settings_dialog.raise_()
            return
        self.show_window()
        dialog = ConfigDialog(self._setup, self.settings, self.look(), self.window)
        dialog.setModal(True)
        dialog.finished.connect(self._settings_done)
        self.settings_dialog = dialog
        dialog.open()

    def _settings_done(self, result: int) -> None:
        dialog, self.settings_dialog = self.settings_dialog, None
        if dialog is None:  # pragma: no cover - ya se cerró
            return
        dialog.deleteLater()
        if result == QDialog.DialogCode.Accepted.value:
            self.apply_settings(dialog.settings())

    def apply_settings(self, settings: Settings) -> None:
        """Guarda la configuración y la aplica: tema, idioma y siempre encima, sin reiniciar."""
        try:
            self._store.save(settings)
        except OSError as exc:
            error = type(exc).__name__
            logger.warning("No se pudo guardar la configuración: %s", error)
            self.window.notices.add("error", partial(_settings_save_failed, error=error))
        self.settings = settings
        self.language = choose(settings.language, self._system_languages)
        self._apply_on_top()
        self.theme.set_choice(settings.theme)  # emite `changed`: repinta la ventana y los diálogos

    def _apply_on_top(self) -> None:
        visible = self.window.isVisible()
        self.window.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, self.settings.always_on_top)
        if visible:
            self.window.show()

    def open_meetings(self) -> None:
        if self.meetings_dialog is not None:
            self.meetings_dialog.raise_()
            return
        self.show_window()
        dialog = MeetingsDialog(
            self._archive, self.settings.folder, self.look(), self.window, self.confirm_delete
        )
        dialog.finished.connect(self._meetings_done)
        self.meetings_dialog = dialog
        dialog.open()

    def _meetings_done(self, _result: int) -> None:
        dialog, self.meetings_dialog = self.meetings_dialog, None
        if dialog is not None:
            dialog.deleteLater()

    def _close_dialogs(self) -> None:
        for dialog in (self.settings_dialog, self.meetings_dialog):
            if dialog is not None:
                dialog.reject()


def run(
    setup: SessionSetup,
    store: SettingsStore,
    archive: MeetingArchive,
    argv: Sequence[str] | None = None,
) -> int:  # pragma: no cover - abre el programa de verdad; lo cubre la prueba a mano
    """Abre el panel. Si ya estaba abierto, muestra esa ventana y termina."""
    app = QApplication.instance()
    if not isinstance(app, QApplication):
        app = QApplication(list(argv if argv is not None else sys.argv))
    app.setStyle("Fusion")
    app.setQuitOnLastWindowClosed(False)
    instance = SingleInstance(parent=app)
    if not instance.claim():
        return 0
    load_fonts()
    panel = Panel(app, Services(setup, store, archive))
    app.setApplicationDisplayName(panel.t.app_name)
    instance.show_requested.connect(panel.show_window)
    panel.show_window()
    code = app.exec()
    instance.release()
    return code
