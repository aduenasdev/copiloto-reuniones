"""Una sola instancia: si el panel ya está abierto, la segunda copia lo muestra y termina.

Usa un canal local del propio equipo (`QLocalServer`, una tubería con nombre de Windows), nunca la
red. El nombre lleva el usuario, para que dos usuarios del mismo equipo no se mezclen.
"""

from __future__ import annotations

import getpass
import hashlib

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

WAIT_MS = 500
MESSAGE = b"show"


def channel_name(user: str | None = None) -> str:
    who = user if user is not None else getpass.getuser()
    digest = hashlib.sha256(who.encode("utf-8")).hexdigest()[:16]
    return f"meeting-copilot-{digest}"


class SingleInstance(QObject):
    """`claim()` es verdadero si esta es la primera copia. Si no, avisa a la primera."""

    show_requested = Signal()

    def __init__(self, name: str | None = None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.name = name or channel_name()
        self._server: QLocalServer | None = None

    def claim(self) -> bool:
        socket = QLocalSocket(self)
        socket.connectToServer(self.name)
        if socket.waitForConnected(WAIT_MS):
            socket.write(MESSAGE)
            socket.flush()
            socket.waitForBytesWritten(WAIT_MS)
            socket.disconnectFromServer()
            return False
        QLocalServer.removeServer(self.name)  # un canal que quedó de una copia que se colgó
        server = QLocalServer(self)
        server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        server.newConnection.connect(self._on_connection)
        self._server = server
        return server.listen(self.name)

    def release(self) -> None:
        if self._server is not None:
            self._server.close()
            self._server = None

    def _on_connection(self) -> None:
        if self._server is None:  # pragma: no cover - carrera al cerrar
            return
        while self._server.hasPendingConnections():
            socket = self._server.nextPendingConnection()
            socket.disconnected.connect(socket.deleteLater)
            self.show_requested.emit()
