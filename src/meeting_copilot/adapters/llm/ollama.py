"""Modelo de texto local con Ollama, solo por `127.0.0.1` (ADR 0012).

Spec `resumen`. Es el único módulo de la aplicación con `http.client`, y solo lo importa
`bootstrap`. Habla con la API propia de Ollama, no con la compatible con OpenAI: esa no deja fijar
el contexto, y Ollama recortaría sin avisar una reunión que no cabe.

- `stream` usa `/api/chat`, con la respuesta a trozos (un JSON por línea), sin el modo «pensar» y
  con el contexto fijado.
- `availability` mira `/api/tags`: si Ollama responde, si el modelo está y si es local. Un modelo
  «cloud» mandaría el texto fuera del equipo: no se usa.

Los logs llevan el modelo, los tokens y los tiempos, nunca los mensajes ni la respuesta.
"""

from __future__ import annotations

import http.client
import json
import logging
import threading
import time
from collections.abc import Generator, Sequence
from dataclasses import dataclass
from typing import Any, cast

from meeting_copilot.core.model import ChatMessage, EngineInfo, Notice, NoticeCode

logger = logging.getLogger(__name__)

HOST = "127.0.0.1"
"""La única dirección: la del propio equipo. No se lee `OLLAMA_HOST`."""
PORT = 11434
SERVER_NAME = "Ollama"
NUM_CTX = 16384
"""Tokens de contexto por petición (design de `resumen`, decisión 6)."""
TEMPERATURE = 0.2
KEEP_ALIVE = "5m"
CONNECT_TIMEOUT_S = 2.0
TAGS_TIMEOUT_S = 1.0
READ_TIMEOUT_S = 600.0
"""Espera máxima entre trozos: leer un texto largo en la CPU puede tardar minutos."""
SHUT_RDWR = 2
"""`socket.SHUT_RDWR`. Sin importar `socket`: la barrera solo deja `http.client` aquí."""
NS = 1e9


class OllamaError(Exception):
    """Ollama respondió con un error o cortó la respuesta. Sin texto de la reunión."""


@dataclass(frozen=True, slots=True)
class RequestStats:
    """Lo que Ollama cuenta de una respuesta terminada: tokens y segundos, nunca texto."""

    prompt_tokens: int
    prompt_s: float
    output_tokens: int
    output_s: float
    load_s: float
    total_s: float

    @classmethod
    def of(cls, data: dict[str, Any]) -> RequestStats:
        def number(key: str) -> float:
            value = data.get(key, 0)
            return float(value) if isinstance(value, int | float) else 0.0

        return cls(
            prompt_tokens=int(number("prompt_eval_count")),
            prompt_s=number("prompt_eval_duration") / NS,
            output_tokens=int(number("eval_count")),
            output_s=number("eval_duration") / NS,
            load_s=number("load_duration") / NS,
            total_s=number("total_duration") / NS,
        )


@dataclass(frozen=True, slots=True)
class Memory:
    """Memoria del modelo cargado, según `/api/ps`: en total y en la gráfica."""

    total_bytes: int
    vram_bytes: int


class OllamaGenerator:
    """Puerto `TextGenerator` con un modelo de Ollama.

    `port` existe para las pruebas, con un servidor falso; la dirección siempre es `127.0.0.1`.
    """

    def __init__(
        self,
        model: str,
        about: EngineInfo,
        *,
        host: str = HOST,
        port: int = PORT,
        num_ctx: int = NUM_CTX,
    ) -> None:
        if host != HOST:
            msg = f"Ollama solo se usa en {HOST} (ADR 0012), no en «{host}»."
            raise ValueError(msg)
        self.model = model
        self._about = about
        self._port = port
        self._num_ctx = num_ctx
        self._lock = threading.Lock()
        self._open: set[http.client.HTTPConnection] = set()
        self.stats: list[RequestStats] = []
        """Una entrada por respuesta terminada, para medir (`scripts/resumen/medir.py`)."""

    def info(self) -> EngineInfo:
        return self._about

    def stream(self, messages: Sequence[ChatMessage]) -> Generator[str, None, None]:
        body = {
            "model": self.model,
            "messages": [{"role": m.role.value, "content": m.content} for m in messages],
            "stream": True,
            "think": False,
            "keep_alive": KEEP_ALIVE,
            "options": {"num_ctx": self._num_ctx, "temperature": TEMPERATURE},
        }
        connection = http.client.HTTPConnection(HOST, self._port, timeout=CONNECT_TIMEOUT_S)
        begin = time.monotonic()
        with self._lock:
            self._open.add(connection)
        try:
            connection.request(
                "POST",
                "/api/chat",
                json.dumps(body).encode("utf-8"),
                {"Content-Type": "application/json"},
            )
            if connection.sock is not None:
                connection.sock.settimeout(READ_TIMEOUT_S)
            response = connection.getresponse()
            if response.status != http.HTTPStatus.OK:
                msg = f"Ollama respondió {response.status}."
                raise OllamaError(msg)
            while line := response.readline():
                if not line.strip():
                    continue
                data = _object(json.loads(line))
                if "error" in data:
                    msg = "Ollama devolvió un error."
                    raise OllamaError(msg)
                message = _object(data.get("message", {}))
                piece = message.get("content", "")
                if isinstance(piece, str) and piece:
                    yield piece
                if data.get("done") is True:
                    self.stats.append(RequestStats.of(data))
                    logger.info(
                        "Ollama %s: %s tokens leídos, %s escritos, %.1f s",
                        self.model,
                        data.get("prompt_eval_count", "?"),
                        data.get("eval_count", "?"),
                        time.monotonic() - begin,
                    )
                    return
            msg = "Ollama cortó la respuesta antes de terminar."
            raise OllamaError(msg)
        finally:
            with self._lock:
                self._open.discard(connection)
            connection.close()

    @property
    def busy(self) -> bool:
        """Si hay alguna respuesta en curso."""
        with self._lock:
            return bool(self._open)

    def abort(self) -> None:
        """Corta cada conexión abierta desde otro hilo: la lectura que espera vuelve en seguida con
        un error, y Ollama, al ver la conexión cerrada, deja de generar.

        En Windows, `shutdown` no despierta una lectura que espera: hay que cerrar el *handle*. Y
        `close()` no lo cierra mientras la respuesta tiene el fichero del socket abierto, así que
        se suelta el *handle* (`detach`) y se cierra con un socket nuevo de la misma clase. Todo
        va con el cerrojo: `stream` quita la conexión del registro antes de cerrarla.
        """
        with self._lock:
            sockets = [c.sock for c in self._open if c.sock is not None]
            for sock in sockets:
                try:
                    sock.shutdown(SHUT_RDWR)
                    type(sock)(fileno=sock.detach()).close()
                except OSError:
                    pass  # ya estaba cerrada
        if sockets:
            logger.info("Respuesta de Ollama cortada")

    def availability(self) -> Notice | None:
        """`None` si se puede usar; si no, el aviso que dice por qué. Espera 1 s como mucho."""
        connection = http.client.HTTPConnection(HOST, self._port, timeout=TAGS_TIMEOUT_S)
        try:
            connection.request("GET", "/api/tags")
            response = connection.getresponse()
            data = _object(json.loads(response.read()))
        except (OSError, http.client.HTTPException, ValueError):
            return Notice(NoticeCode.SERVER_MISSING, {"name": SERVER_NAME})
        finally:
            connection.close()
        found = _find(data, self.model)
        if found is None:
            command = f"ollama pull {self.model}"
            return Notice(NoticeCode.MODEL_MISSING, {"name": self._about.name, "command": command})
        if found.get("remote_host") or not found.get("size"):
            return Notice(NoticeCode.MODEL_REMOTE, {"name": self._about.name})
        return None

    def memory(self) -> Memory | None:
        """Memoria del modelo si está cargado (`/api/ps`); `None` si no lo está o no responde."""
        connection = http.client.HTTPConnection(HOST, self._port, timeout=TAGS_TIMEOUT_S)
        try:
            connection.request("GET", "/api/ps")
            data = _object(json.loads(connection.getresponse().read()))
        except (OSError, http.client.HTTPException, ValueError):
            return None
        finally:
            connection.close()
        found = _find(data, self.model)
        if found is None:
            return None
        size, vram = found.get("size", 0), found.get("size_vram", 0)
        return Memory(
            int(size) if isinstance(size, int) else 0, int(vram) if isinstance(vram, int) else 0
        )


def _object(value: object) -> dict[str, Any]:
    return cast(dict[str, Any], value) if isinstance(value, dict) else {}


def _find(data: dict[str, Any], model: str) -> dict[str, Any] | None:
    """La entrada del modelo en la lista `models` de `/api/tags` o `/api/ps`."""
    models = data.get("models")
    entries = (
        [_object(item) for item in cast(list[object], models)] if isinstance(models, list) else []
    )
    return next((entry for entry in entries if _matches(entry, model)), None)


def _matches(entry: dict[str, Any], model: str) -> bool:
    """Ollama da `qwen3.5:4b` o `nombre:latest` cuando se pidió `nombre`."""
    wanted = {model, f"{model}:latest"} if ":" not in model else {model}
    return entry.get("name") in wanted or entry.get("model") in wanted
