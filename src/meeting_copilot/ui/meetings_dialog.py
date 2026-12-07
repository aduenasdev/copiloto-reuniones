"""Reuniones guardadas: lista, lectura y borrar con confirmación (spec `archivo-de-reuniones`)."""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QDateTime, QLocale, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTextEdit,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from meeting_copilot.core.errors import MeetingFormatError
from meeting_copilot.core.model import Meeting, MeetingSummary, Speaker
from meeting_copilot.core.ports import MeetingArchive
from meeting_copilot.ui.i18n.texts import Texts
from meeting_copilot.ui.icons import Icon
from meeting_copilot.ui.look import Look
from meeting_copilot.ui.transcript import elapsed

logger = logging.getLogger(__name__)

PATH_COLUMN = 0
SUMMARY_ROLE = Qt.ItemDataRole.UserRole


def format_date(summary: MeetingSummary, t: Texts, locale: QLocale) -> str:
    if summary.started_at is None:
        return ""
    moment = QDateTime(summary.started_at)
    return f"{locale.toString(moment.date(), t.date_format)} {summary.started_at:%H:%M}"


def transcript_lines(meeting: Meeting) -> list[str]:
    """Las frases para leer: `hh:mm:ss  Etiqueta  texto`, con las etiquetas del fichero."""
    labels = {Speaker.YO: meeting.label_me, Speaker.OTROS: meeting.label_others}
    return [
        f"{meeting.wall_clock(u):%H:%M:%S}  {labels[u.speaker]}  {u.text}"
        for u in meeting.utterances
    ]


def reading_text(meeting: Meeting) -> str:
    """Lo que se lee de la reunión: el resumen, si lo tiene, encima de las frases.

    Va como texto plano, con los títulos que anota el fichero: el resumen se lee bien así, y las
    frases no deben interpretarse como Markdown.
    """
    phrases = "\n".join(transcript_lines(meeting))
    if not meeting.summary:
        return phrases
    parts = (meeting.label_summary, meeting.summary, meeting.label_transcript, phrases)
    return "\n\n".join(parts)


def ask_delete(parent: QWidget, t: Texts) -> bool:  # pragma: no cover - diálogo modal real
    box = QMessageBox(QMessageBox.Icon.Warning, t.delete_title, t.delete_body, parent=parent)
    delete = box.addButton(t.delete, QMessageBox.ButtonRole.DestructiveRole)
    box.addButton(t.cancel_button, QMessageBox.ButtonRole.RejectRole)
    box.exec()
    return box.clickedButton() is delete


class MeetingsDialog(QDialog):
    """Lista de las reuniones de la carpeta, de la más nueva a la más vieja."""

    def __init__(
        self,
        archive: MeetingArchive,
        folder: Path,
        look: Look,
        parent: QWidget | None = None,
        confirm_delete: Callable[[], bool] | None = None,
    ) -> None:
        super().__init__(parent)
        self._archive = archive
        self._folder = folder
        self._t = look.t
        self._locale = look.locale
        self._confirm = confirm_delete or (lambda: ask_delete(self, self._t))
        self.resize(760, 560)
        root = QVBoxLayout(self)
        splitter = QSplitter(Qt.Orientation.Vertical, self)
        self.list = QTreeWidget(splitter)
        self.list.setRootIsDecorated(False)
        self.text = QTextEdit(splitter)
        self.text.setReadOnly(True)
        root.addWidget(splitter, 1)
        buttons = QHBoxLayout()
        self.open_folder = QPushButton(self)
        self.open_editor = QPushButton(self)
        self.delete_button = QPushButton(self)
        self.close_button = QPushButton(self)
        for button in (self.open_folder, self.open_editor, self.delete_button):
            buttons.addWidget(button)
        buttons.addStretch(1)
        buttons.addWidget(self.close_button)
        root.addLayout(buttons)
        self.list.itemSelectionChanged.connect(self._show_selected)
        self.open_folder.clicked.connect(lambda: _open(self._folder))
        self.open_editor.clicked.connect(self._open_selected)
        self.delete_button.clicked.connect(self.delete_selected)
        self.close_button.clicked.connect(self.accept)
        self.relook(look, folder)

    @property
    def folder(self) -> Path:
        return self._folder

    def relook(self, look: Look, folder: Path) -> None:
        """Textos, iconos, formato de fecha y carpeta: al abrir y cuando cambian el idioma, el tema
        o la configuración con la ventana abierta. Si la reunión elegida sigue, sigue elegida."""
        t = look.t
        self._t = t
        self._locale = look.locale
        self._folder = folder
        self.setWindowTitle(t.meetings_title)
        self.list.setHeaderLabels([t.col_date, t.col_title, t.col_duration, t.col_phrases])
        self.open_folder.setText(t.open_folder)
        self.open_folder.setIcon(look.icon(Icon.FOLDER))
        self.open_editor.setText(t.open_in_editor)
        self.delete_button.setText(t.delete)
        self.delete_button.setIcon(look.icon(Icon.DELETE))
        self.close_button.setText(t.close)
        chosen = self._selected()
        self.reload()
        if chosen is not None:
            paths = [s.path for s in self.summaries]
            if chosen.path in paths:
                self.select(paths.index(chosen.path))

    @property
    def summaries(self) -> list[MeetingSummary]:
        found: list[MeetingSummary] = []
        for index in range(self.list.topLevelItemCount()):
            item = self.list.topLevelItem(index)
            summary = item.data(PATH_COLUMN, SUMMARY_ROLE) if item is not None else None
            if isinstance(summary, MeetingSummary):
                found.append(summary)
        return found

    def reload(self) -> None:
        self.list.clear()
        self.text.clear()
        summaries = self._archive.summaries(self._folder)
        for summary in summaries:
            if summary.readable:
                columns = [
                    format_date(summary, self._t, self._locale),
                    summary.title or "",
                    elapsed(summary.duration_s),
                    str(summary.phrases),
                ]
            else:
                columns = ["", f"{summary.path.name} ({self._t.unreadable})", "", ""]
            item = QTreeWidgetItem(columns)
            item.setData(PATH_COLUMN, SUMMARY_ROLE, summary)
            self.list.addTopLevelItem(item)
        if not summaries:
            self.text.setPlaceholderText(self._t.no_meetings)
        for column in range(4):
            self.list.resizeColumnToContents(column)
        has = bool(summaries)
        self.delete_button.setEnabled(has)
        self.open_editor.setEnabled(has)
        if has:
            self.select(0)

    def select(self, index: int) -> None:
        item = self.list.topLevelItem(index)
        if item is not None:
            self.list.setCurrentItem(item)

    def _selected(self) -> MeetingSummary | None:
        item = self.list.currentItem()
        summary = item.data(PATH_COLUMN, SUMMARY_ROLE) if item is not None else None
        return summary if isinstance(summary, MeetingSummary) else None

    def _show_selected(self) -> None:
        summary = self._selected()
        if summary is None:
            self.text.clear()
            return
        if not summary.readable:
            self.text.setPlainText(self._t.notice_load_failed)
            return
        try:
            meeting = self._archive.load(summary.path)
        except (OSError, MeetingFormatError) as exc:
            logger.info("No se pudo leer una reunión: %s", type(exc).__name__)
            self.text.setPlainText(self._t.notice_load_failed)
            return
        self.text.setPlainText(reading_text(meeting))

    def delete_selected(self) -> None:
        summary = self._selected()
        if summary is None or not self._confirm():
            return
        try:
            self._archive.delete(summary.path)
        except OSError as exc:
            self.text.setPlainText(self._t.notice_delete_failed.format(error=type(exc).__name__))
            return
        self.reload()

    def _open_selected(self) -> None:  # pragma: no cover - abre el programa del sistema
        summary = self._selected()
        if summary is not None:
            _open(summary.path)


def _open(path: Path) -> None:  # pragma: no cover - abre el explorador o el editor del sistema
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
