"""Icono de la bandeja del sistema, su menú y las notificaciones (spec `panel`).

Las notificaciones solo dicen el estado: nunca texto ni título de la reunión (ADR 0007), porque se
ven en una pantalla compartida.
"""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from meeting_copilot.ui.i18n.texts import Texts
from meeting_copilot.ui.icons import Icon
from meeting_copilot.ui.look import IconFactory

MESSAGE_MS = 5000


class Tray(QObject):
    """El icono y su menú de clic derecho. Avisa de cada opción con una señal."""

    show_clicked = Signal()
    toggle_clicked = Signal()
    start_stop_clicked = Signal()
    save_clicked = Signal()
    meetings_clicked = Signal()
    settings_clicked = Signal()
    folder_clicked = Signal()
    quit_clicked = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.icon = QSystemTrayIcon(self)
        self.menu = QMenu()
        self.show_action = QAction(self.menu)
        self.start_stop_action = QAction(self.menu)
        self.save_action = QAction(self.menu)
        self.meetings_action = QAction(self.menu)
        self.settings_action = QAction(self.menu)
        self.folder_action = QAction(self.menu)
        self.quit_action = QAction(self.menu)
        self.menu.addAction(self.show_action)
        self.menu.addAction(self.start_stop_action)
        self.menu.addAction(self.save_action)
        self.menu.addSeparator()
        self.menu.addAction(self.meetings_action)
        self.menu.addAction(self.settings_action)
        self.menu.addAction(self.folder_action)
        self.menu.addSeparator()
        self.menu.addAction(self.quit_action)
        self.icon.setContextMenu(self.menu)
        self.messages: list[str] = []
        """Las notificaciones enviadas, para las pruebas y para comprobar que no llevan texto."""
        self.listening = False

        self.show_action.triggered.connect(self.show_clicked)
        self.start_stop_action.triggered.connect(self.start_stop_clicked)
        self.save_action.triggered.connect(self.save_clicked)
        self.meetings_action.triggered.connect(self.meetings_clicked)
        self.settings_action.triggered.connect(self.settings_clicked)
        self.folder_action.triggered.connect(self.folder_clicked)
        self.quit_action.triggered.connect(self.quit_clicked)
        self.icon.activated.connect(self._on_activated)
        self.icon.messageClicked.connect(self.show_clicked)

    def update(
        self,
        t: Texts,
        icon: IconFactory,
        *,
        listening: bool,
        can_save: bool,
        tooltip: str,
    ) -> None:
        self.listening = listening
        self.icon.setIcon(icon(Icon.APP_LISTENING if listening else Icon.APP))
        self.icon.setToolTip(tooltip)
        self.show_action.setText(t.tray_show)
        self.show_action.setIcon(icon(Icon.SHOW))
        self.start_stop_action.setText(t.stop if listening else t.start)
        self.start_stop_action.setIcon(icon(Icon.STOP if listening else Icon.START))
        self.save_action.setText(t.save)
        self.save_action.setIcon(icon(Icon.SAVE))
        self.save_action.setEnabled(can_save)
        self.meetings_action.setText(t.tray_meetings)
        self.meetings_action.setIcon(icon(Icon.MEETINGS))
        self.settings_action.setText(t.tray_settings)
        self.settings_action.setIcon(icon(Icon.SETTINGS))
        self.settings_action.setEnabled(not listening)
        self.folder_action.setText(t.tray_open_folder)
        self.folder_action.setIcon(icon(Icon.FOLDER))
        self.quit_action.setText(t.tray_quit)
        self.quit_action.setIcon(icon(Icon.QUIT))

    def set_tooltip(self, tooltip: str) -> None:
        self.icon.setToolTip(tooltip)

    def notify(self, title: str, message: str, icon: QIcon) -> None:
        self.messages.append(message)
        if self.icon.isVisible():
            self.icon.showMessage(title, message, icon, MESSAGE_MS)

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.toggle_clicked.emit()
