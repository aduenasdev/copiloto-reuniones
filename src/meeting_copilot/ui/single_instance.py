"""Una sola instancia: si el panel ya está abierto, la segunda copia lo muestra y termina.

Dos piezas del propio equipo, nunca la red, con un nombre que lleva el usuario para que dos
usuarios del mismo equipo no se mezclen:

- un *mutex* con nombre de Windows decide quién es la primera copia. Solo un proceso puede crearlo,
  así que dos copias abiertas a la vez no pueden quedarse las dos;
- un canal local (`QLocalServer`, una tubería con nombre) lleva el aviso «muéstrate» de la segunda
  a la primera.
"""

from __future__ import annotations

import ctypes
import getpass
import hashlib
import sys
import time

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

WAIT_MS = 500
SHOW_RETRY_S = 3.0
"""Cuánto insiste la segunda copia en avisar a una primera que aún está arrancando."""
MESSAGE = b"show"
ERROR_ALREADY_EXISTS = 183


def channel_name(user: str | None = None) -> str:
    who = user if user is not None else getpass.getuser()
    digest = hashlib.sha256(who.encode("utf-8")).hexdigest()[:16]
    return f"meeting-copilot-{digest}"


class _Mutex:
    """Mutex con nombre de Windows. `owner` es verdadero si este proceso lo ha creado."""

    def __init__(self, name: str) -> None:
        self._handle: int | None = None
        self.owner = True
        if sys.platform != "win32":  # pragma: no cover - la aplicación solo es para Windows
            return
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        self._kernel32 = kernel32
        handle = kernel32.CreateMutexW(None, False, f"Local\\{name}")
        if not handle:  # pragma: no cover - sin mutex, queda la tubería como antes
            return
        self._handle = handle
        self.owner = ctypes.get_last_error() != ERROR_ALREADY_EXISTS

    def close(self) -> None:
        if self._handle is not None:
            self._kernel32.CloseHandle(self._handle)
            self._handle = None


class SingleInstance(QObject):
    """`claim()` es verdadero si esta es la primera copia. Si no, avisa a la primera."""

    show_requested = Signal()

    def __init__(self, name: str | None = None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.name = name or channel_name()
        self._server: QLocalServer | None = None
        self._mutex: _Mutex | None = None

    def claim(self) -> bool:
        mutex = _Mutex(self.name)
        if not mutex.owner:
            mutex.close()
            self._ask_to_show()
            return False
        if self._notify_first():  # sin mutex (otro sistema): la tubería decide, como antes
            mutex.close()
            return False
        QLocalServer.removeServer(self.name)  # un canal que quedó de una copia que se colgó
        server = QLocalServer(self)
        server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        server.newConnection.connect(self._on_connection)
        self._server = server
        self._mutex = mutex
        return server.listen(self.name)

    def release(self) -> None:
        if self._server is not None:
            self._server.close()
            self._server = None
        if self._mutex is not None:
            self._mutex.close()
            self._mutex = None

    def _ask_to_show(self) -> None:
        """La primera copia existe: se le pide que se muestre, esperando un poco si aún arranca."""
        deadline = time.monotonic() + SHOW_RETRY_S
        while not self._notify_first() and time.monotonic() < deadline:
            time.sleep(0.1)

    def _notify_first(self) -> bool:
        socket = QLocalSocket(self)
        socket.connectToServer(self.name)
        if not socket.waitForConnected(WAIT_MS):
            return False
        socket.write(MESSAGE)
        socket.flush()
        socket.waitForBytesWritten(WAIT_MS)
        socket.disconnectFromServer()
        return True

    def _on_connection(self) -> None:
        if self._server is None:  # pragma: no cover - carrera al cerrar
            return
        while self._server.hasPendingConnections():
            socket = self._server.nextPendingConnection()
            socket.disconnected.connect(socket.deleteLater)
            self.show_requested.emit()
