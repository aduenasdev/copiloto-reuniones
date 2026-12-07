"""Zona del resumen, encima de las frases (spec `panel`). Solo muestra; decide `panel.py`."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QTextBrowser,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from meeting_copilot.ui.i18n.texts import Texts
from meeting_copilot.ui.icons import Icon
from meeting_copilot.ui.look import IconFactory

StatusText = Callable[[Texts], str]
"""El estado se guarda como función del idioma: así cambia con él."""

MAX_HEIGHT = 260


def _working(t: Texts) -> str:
    return t.summary_working


class SummaryZone(QFrame):
    """Barra con título, estado, Plegar y Cancelar, y debajo el resumen en Markdown."""

    cancel_clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("summaryZone")
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 6, 10, 6)
        bar = QHBoxLayout()
        self.title = QLabel(self)
        self.title.setObjectName("sectionTitle")
        self.status = QLabel(self)
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        self.status.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.cancel_button = QPushButton(self)
        self.fold_button = QToolButton(self)
        self.fold_button.setAutoRaise(True)
        bar.addWidget(self.title)
        bar.addWidget(self.status, 1)
        bar.addWidget(self.cancel_button)
        bar.addWidget(self.fold_button)
        root.addLayout(bar)
        self.body = QTextBrowser(self)
        self.body.setOpenLinks(False)
        self.body.setMaximumHeight(MAX_HEIGHT)
        root.addWidget(self.body)
        self.text = ""
        self.collapsed = False
        self._status: StatusText = _working
        self._texts: Texts | None = None
        self._icon: IconFactory | None = None
        self.cancel_button.clicked.connect(self.cancel_clicked)
        self.fold_button.clicked.connect(self.toggle_fold)
        self.hide()

    @property
    def working(self) -> bool:
        return not self.cancel_button.isHidden()

    @property
    def status_text(self) -> str:
        return self.status.text()

    def begin(self) -> None:
        """Un resumen nuevo: vacío, desplegado, con «Resumiendo…» y Cancelar."""
        self.text = ""
        self.body.clear()
        self.collapsed = False
        self.body.show()
        self.cancel_button.show()
        self.set_status(_working)
        self.show()

    def set_status(self, status: StatusText) -> None:
        self._status = status
        self._refresh()

    def append(self, piece: str) -> None:
        """Un trozo más del resumen, a medida que se escribe."""
        self.text += piece
        self.body.setMarkdown(self.text)
        bar = self.body.verticalScrollBar()
        bar.setValue(bar.maximum())

    def finish(self, status: StatusText, text: str | None = None) -> None:
        """Termina: sin Cancelar, con el estado final y, si se da, el texto completo."""
        if text is not None:
            self.text = text
            self.body.setMarkdown(text)
        self.cancel_button.hide()
        self.set_status(status)

    def reset(self) -> None:
        self.text = ""
        self.body.clear()
        self.cancel_button.hide()
        self.hide()

    def toggle_fold(self) -> None:
        self.collapsed = not self.collapsed
        self.body.setVisible(not self.collapsed)
        self._refresh()

    def retranslate(self, t: Texts, icon: IconFactory) -> None:
        self._texts = t
        self._icon = icon
        self._refresh()

    def _refresh(self) -> None:
        t, icon = self._texts, self._icon
        if t is None or icon is None:
            return
        self.title.setText(t.summary_title.upper())
        self.status.setText(self._status(t))
        self.cancel_button.setText(t.summary_cancel)
        self.fold_button.setToolTip(t.summary_expand if self.collapsed else t.summary_collapse)
        self.fold_button.setIcon(icon(Icon.EXPAND if self.collapsed else Icon.COLLAPSE))
