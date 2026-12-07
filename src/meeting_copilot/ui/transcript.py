"""Lista de frases de la vista en vivo: modelo, dibujo de cada fila y desplazamiento automático.

Una fila es una frase o un trozo «transcribiendo». La hora de cada fila es la de reloj: inicio de
la reunión más el inicio de la frase. Con un modelo propio y `QListView`, añadir una frase con miles
en la lista cuesta poco (spec `panel`, tarea 3.9).
"""

from __future__ import annotations

import bisect
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from PySide6.QtCore import (
    QAbstractListModel,
    QModelIndex,
    QPersistentModelIndex,
    QRect,
    QSize,
    Qt,
)
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter
from PySide6.QtWidgets import QListView, QStyle, QStyledItemDelegate, QStyleOptionViewItem, QWidget

from meeting_copilot.core.model import Speaker, Utterance
from meeting_copilot.ui.i18n.notices import speaker_label
from meeting_copilot.ui.i18n.texts import Texts
from meeting_copilot.ui.theme import Palette

ROW_ROLE = Qt.ItemDataRole.UserRole + 1
PADDING = 6
GAP = 12

type AnyIndex = QModelIndex | QPersistentModelIndex


@dataclass(frozen=True, slots=True)
class Row:
    """Una frase (`text`) o un trozo que se está transcribiendo (`text` es `None`)."""

    speaker: Speaker
    start: float
    text: str | None
    duration: float = 0.0

    @property
    def pending(self) -> bool:
        return self.text is None


def wall_time(started_at: datetime | None, start: float) -> str:
    """`hh:mm:ss` de reloj; sin hora de inicio, el tiempo desde el principio."""
    if started_at is None:
        return elapsed(start)
    return (started_at + timedelta(seconds=int(start))).strftime("%H:%M:%S")


def elapsed(seconds: float) -> str:
    """`hh:mm:ss` de una duración."""
    total = max(int(seconds), 0)
    return f"{total // 3600:02d}:{total % 3600 // 60:02d}:{total % 60:02d}"


class TranscriptModel(QAbstractListModel):
    """Filas ordenadas por su inicio. Las pendientes se casan por hablante e inicio."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._rows: list[Row] = []
        self.started_at: datetime | None = None

    def rowCount(self, parent: AnyIndex | None = None) -> int:  # noqa: N802 - nombre de Qt
        return 0 if parent is not None and parent.isValid() else len(self._rows)

    def data(self, index: AnyIndex, role: int = Qt.ItemDataRole.DisplayRole) -> object:
        if not index.isValid() or not 0 <= index.row() < len(self._rows):
            return None
        row = self._rows[index.row()]
        if role == ROW_ROLE:
            return row
        if role == Qt.ItemDataRole.DisplayRole:
            return row.text or ""
        return None

    @property
    def rows(self) -> tuple[Row, ...]:
        return tuple(self._rows)

    @property
    def phrases(self) -> int:
        return sum(not r.pending for r in self._rows)

    def clear(self, started_at: datetime | None = None) -> None:
        self.beginResetModel()
        self._rows = []
        self.started_at = started_at
        self.endResetModel()

    def add_pending(self, speaker: Speaker, start: float, duration: float) -> None:
        self._insert(Row(speaker, start, None, duration))

    def add_utterance(self, utterance: Utterance) -> None:
        """La frase ocupa el lugar de su fila pendiente, si la hay."""
        row = Row(utterance.speaker, utterance.start, utterance.text)
        index = self._find_pending(utterance.speaker, utterance.start)
        if index is None:
            self._insert(row)
            return
        self._rows[index] = row
        changed = self.index(index)
        self.dataChanged.emit(changed, changed)

    def settle(self, speaker: Speaker, start: float) -> bool:
        """Quita la fila pendiente, si sigue ahí (el motor no dio texto o falló). Dice si la quitó:
        si ya era una frase, no hay nada que quitar."""
        index = self._find_pending(speaker, start)
        if index is None:
            return False
        self.beginRemoveRows(QModelIndex(), index, index)
        del self._rows[index]
        self.endRemoveRows()
        return True

    def set_utterances(
        self, started_at: datetime | None, utterances: tuple[Utterance, ...]
    ) -> None:
        self.beginResetModel()
        self.started_at = started_at
        self._rows = [Row(u.speaker, u.start, u.text) for u in utterances]
        self.endResetModel()

    def _insert(self, row: Row) -> None:
        position = bisect.bisect_right(self._rows, row.start, key=lambda r: r.start)
        self.beginInsertRows(QModelIndex(), position, position)
        self._rows.insert(position, row)
        self.endInsertRows()

    def _find_pending(self, speaker: Speaker, start: float) -> int | None:
        # Las filas van ordenadas por inicio: solo se miran las que empiezan en `start`. Recorrer la
        # lista entera costaba milisegundos por frase en una reunión larga.
        first = bisect.bisect_left(self._rows, start, key=lambda r: r.start)
        for index in range(first, len(self._rows)):
            row = self._rows[index]
            if row.start != start:
                return None
            if row.pending and row.speaker is speaker:
                return index
        return None


class TranscriptDelegate(QStyledItemDelegate):
    """Dibuja `hora  Hablante  texto`, con el hablante en su color y el texto partido en líneas."""

    def __init__(
        self,
        view: QListView,
        texts: Callable[[], Texts],
        palette: Callable[[], Palette],
    ) -> None:
        super().__init__(view)
        self._view = view
        self._texts = texts
        self._palette = palette

    def _columns(self, font: QFont) -> tuple[int, int]:
        metrics = QFontMetrics(font)
        t = self._texts()
        bold = QFont(font)
        bold.setBold(True)
        speaker = max(QFontMetrics(bold).horizontalAdvance(s) for s in (t.me, t.others))
        return metrics.horizontalAdvance("00:00:00"), speaker

    def _text(self, row: Row) -> str:
        if row.text is not None:
            return row.text
        t = self._texts()
        return t.transcribing.format(seconds=f"{row.duration:.1f}".replace(".", t.decimal_point))

    def _text_rect(self, font: QFont, width: int) -> QRect:
        time_w, speaker_w = self._columns(font)
        left = PADDING + time_w + GAP + speaker_w + GAP
        return QRect(left, 0, max(width - left - PADDING, 40), 0)

    def sizeHint(self, option: QStyleOptionViewItem, index: AnyIndex) -> QSize:  # noqa: N802
        row = index.data(ROW_ROLE)
        if not isinstance(row, Row):
            return QSize(0, 0)
        width = self._view.viewport().width()
        rect = self._text_rect(option.font, width)  # pyright: ignore[reportAttributeAccessIssue]
        metrics = QFontMetrics(option.font)  # pyright: ignore[reportAttributeAccessIssue]
        flags = int(Qt.TextFlag.TextWordWrap)
        bounds = metrics.boundingRect(QRect(0, 0, rect.width(), 10_000), flags, self._text(row))
        return QSize(width, bounds.height() + 2 * PADDING)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: AnyIndex) -> None:
        row = index.data(ROW_ROLE)
        if not isinstance(row, Row):
            return
        p = self._palette()
        t = self._texts()
        rect: QRect = option.rect  # pyright: ignore[reportAttributeAccessIssue]
        font: QFont = option.font  # pyright: ignore[reportAttributeAccessIssue]
        painter.save()
        state = option.state  # pyright: ignore[reportAttributeAccessIssue]
        if state & QStyle.StateFlag.State_Selected:
            painter.fillRect(rect, QColor(p.background_2))
        time_w, speaker_w = self._columns(font)
        top = rect.top() + PADDING
        line = QFontMetrics(font).height()
        model = index.model()
        started = model.started_at if isinstance(model, TranscriptModel) else None
        painter.setFont(font)
        painter.setPen(QColor(p.text_3))
        painter.drawText(
            QRect(rect.left() + PADDING, top, time_w, line), 0, wall_time(started, row.start)
        )
        bold = QFont(font)
        bold.setBold(True)
        painter.setFont(bold)
        painter.setPen(QColor(p.speaker(row.speaker)))
        left = rect.left() + PADDING + time_w + GAP
        painter.drawText(QRect(left, top, speaker_w, line), 0, speaker_label(t, row.speaker))
        text_rect = self._text_rect(font, rect.width())
        text_rect = QRect(rect.left() + text_rect.left(), top, text_rect.width(), rect.height())
        italic = QFont(font)
        italic.setItalic(row.pending)
        painter.setFont(italic)
        painter.setPen(QColor(p.text_3 if row.pending else p.text))
        painter.drawText(text_rect, int(Qt.TextFlag.TextWordWrap), self._text(row))
        painter.restore()


def make_view(
    model: TranscriptModel,
    texts: Callable[[], Texts],
    palette: Callable[[], Palette],
    parent: QWidget | None = None,
) -> QListView:
    view = QListView(parent)
    view.setModel(model)
    view.setItemDelegate(TranscriptDelegate(view, texts, palette))
    view.setUniformItemSizes(False)
    view.setWordWrap(True)
    view.setResizeMode(QListView.ResizeMode.Adjust)
    view.setLayoutMode(QListView.LayoutMode.Batched)
    view.setBatchSize(200)
    view.setVerticalScrollMode(QListView.ScrollMode.ScrollPerPixel)
    view.setSelectionMode(QListView.SelectionMode.ExtendedSelection)
    return view


def at_bottom(view: QListView) -> bool:
    bar = view.verticalScrollBar()
    return bar.value() >= bar.maximum() - 4
