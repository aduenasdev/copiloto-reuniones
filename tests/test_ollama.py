"""Adaptador de Ollama (spec `resumen`, ADR 0012), con un servidor falso en 127.0.0.1."""

from __future__ import annotations

import http.client
import json
import logging
import socket
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest

from meeting_copilot.adapters.llm import ollama
from meeting_copilot.adapters.llm.ollama import OllamaError, OllamaGenerator
from meeting_copilot.core.model import ChatMessage, EngineInfo, NoticeCode, Role

ABOUT = EngineInfo(name="Modelo de prueba", license="Apache-2.0")
MEETING_TEXT = "presupuesto confidencial de marketing"
"""Texto de la reunión: no puede salir en ningún log."""


class FakeOllama:
    """Servidor falso: guarda lo que recibe y responde lo que diga la prueba."""

    def __init__(self) -> None:
        self.lines: list[dict[str, Any]] = []
        self.tags: dict[str, Any] = {"models": []}
        self.status = 200
        self.received: list[dict[str, Any]] = []
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:
                pass

            def do_GET(self) -> None:
                self._send(json.dumps(owner.tags).encode())

            def do_POST(self) -> None:
                size = int(self.headers["Content-Length"])
                owner.received.append(json.loads(self.rfile.read(size)))
                body = b"".join(json.dumps(line).encode() + b"\n" for line in owner.lines)
                self._send(body, owner.status)

            def _send(self, data: bytes, status: int = 200) -> None:
                self.send_response(status)
                self.send_header("Content-Type", "application/x-ndjson")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)


@pytest.fixture
def server() -> Iterator[FakeOllama]:
    srv = FakeOllama()
    srv.thread.start()
    yield srv
    srv.httpd.shutdown()
    srv.httpd.server_close()


def generator(port: int, model: str = "qwen3.5:4b") -> OllamaGenerator:
    return OllamaGenerator(model, ABOUT, port=port)


def chunk(text: str) -> dict[str, Any]:
    return {"message": {"role": "assistant", "content": text}, "done": False}


DONE = {"message": {"role": "assistant", "content": ""}, "done": True, "eval_count": 3}


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


# ------------------------------------------------------------------ dirección


@pytest.mark.parametrize("host", ["192.168.1.10", "localhost", "0.0.0.0", "ollama.com"])  # noqa: S104
def test_ollama_otra_direccion_no_se_acepta(host: str) -> None:
    with pytest.raises(ValueError, match=r"127\.0\.0\.1"):
        OllamaGenerator("m", ABOUT, host=host)


def test_ollama_direccion_fija() -> None:
    assert (ollama.HOST, ollama.PORT) == ("127.0.0.1", 11434)


# ------------------------------------------------------------------ stream


def test_ollama_respuesta_a_trozos(server: FakeOllama, caplog: pytest.LogCaptureFixture) -> None:
    server.lines = [chunk("### Decisiones"), chunk("\n- Subir"), chunk(" el precio"), DONE]
    messages = [ChatMessage(Role.SYSTEM, "Resume."), ChatMessage(Role.USER, MEETING_TEXT)]
    with caplog.at_level(logging.DEBUG):
        pieces = list(generator(server.port).stream(messages))
    assert pieces == ["### Decisiones", "\n- Subir", " el precio"]
    (request,) = server.received
    assert request["model"] == "qwen3.5:4b"
    assert request["think"] is False
    assert request["stream"] is True
    assert request["options"]["num_ctx"] == ollama.NUM_CTX
    assert request["options"]["temperature"] == ollama.TEMPERATURE
    assert request["messages"] == [
        {"role": "system", "content": "Resume."},
        {"role": "user", "content": MEETING_TEXT},
    ]
    logged = " ".join(r.getMessage() for r in caplog.records)
    assert "tokens" in logged
    assert MEETING_TEXT not in logged
    assert "precio" not in logged


def test_ollama_cortada_antes_de_terminar(server: FakeOllama) -> None:
    server.lines = [chunk("hola")]
    stream = generator(server.port).stream([ChatMessage(Role.USER, MEETING_TEXT)])
    assert next(stream) == "hola"
    with pytest.raises(OllamaError, match="cortó") as error:
        next(stream)
    assert MEETING_TEXT not in str(error.value)


def test_ollama_error_del_servidor(server: FakeOllama) -> None:
    server.lines = [{"error": f"model failed: {MEETING_TEXT}"}]
    with pytest.raises(OllamaError) as error:
        list(generator(server.port).stream([ChatMessage(Role.USER, "x")]))
    assert MEETING_TEXT not in str(error.value)


def test_ollama_estado_http_distinto_de_200(server: FakeOllama) -> None:
    server.status = 404
    with pytest.raises(OllamaError, match="404"):
        list(generator(server.port).stream([ChatMessage(Role.USER, "x")]))


def test_ollama_cerrar_a_mitad(server: FakeOllama) -> None:
    server.lines = [chunk("uno"), chunk("dos"), chunk("tres"), DONE]
    stream = generator(server.port).stream([ChatMessage(Role.USER, "x")])
    assert next(stream) == "uno"
    stream.close()
    with pytest.raises(StopIteration):
        next(stream)


def test_ollama_lineas_vacias_y_sin_contenido(server: FakeOllama) -> None:
    server.lines = [chunk(""), {"done": False}, chunk("a"), DONE]
    assert list(generator(server.port).stream([ChatMessage(Role.USER, "x")])) == ["a"]


def test_ollama_sin_servidor_falla_al_leer() -> None:
    with pytest.raises(OSError):
        list(generator(free_port()).stream([ChatMessage(Role.USER, "x")]))


def test_ollama_info() -> None:
    assert generator(1).info() == ABOUT


# ------------------------------------------------------------------ disponibilidad


def test_ollama_disponible(server: FakeOllama) -> None:
    server.tags = {"models": [{"name": "qwen3.5:4b", "model": "qwen3.5:4b", "size": 3_000_000}]}
    assert generator(server.port).availability() is None


def test_ollama_nombre_sin_etiqueta_es_latest(server: FakeOllama) -> None:
    server.tags = {"models": [{"name": "gemma4:latest", "size": 3_000_000}]}
    assert generator(server.port, "gemma4").availability() is None


def test_ollama_cerrado() -> None:
    notice = generator(free_port()).availability()
    assert notice is not None
    assert notice.code is NoticeCode.SERVER_MISSING
    assert notice.params == {"name": "Ollama"}


def test_ollama_falta_el_modelo(server: FakeOllama) -> None:
    server.tags = {"models": [{"name": "llama3.2:3b", "size": 2_000_000}]}
    notice = generator(server.port).availability()
    assert notice is not None
    assert notice.code is NoticeCode.MODEL_MISSING
    assert notice.params == {"name": "Modelo de prueba", "command": "ollama pull qwen3.5:4b"}


@pytest.mark.parametrize(
    "entry",
    [
        {"name": "qwen3.5:4b", "size": 3_000_000, "remote_host": "https://ollama.com:443"},
        {"name": "qwen3.5:4b", "size": 0},
        {"name": "qwen3.5:4b"},
    ],
)
def test_ollama_modelo_remoto_no_se_usa(server: FakeOllama, entry: dict[str, Any]) -> None:
    server.tags = {"models": [entry]}
    notice = generator(server.port).availability()
    assert notice is not None
    assert notice.code is NoticeCode.MODEL_REMOTE


@pytest.mark.parametrize("tags", [{}, {"models": "raro"}, {"models": [3, None]}])
def test_ollama_respuesta_rara_de_tags(server: FakeOllama, tags: dict[str, Any]) -> None:
    server.tags = tags
    notice = generator(server.port).availability()
    assert notice is not None
    assert notice.code is NoticeCode.MODEL_MISSING


# ------------------------------------------------------------------ cortar desde otro hilo


def test_ollama_abort_corta_la_espera_sin_respuesta() -> None:
    # Un servidor que acepta y no contesta: como Ollama leyendo una transcripción larga.
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        model = generator(listener.getsockname()[1])
        model.abort()  # sin nada abierto, no hace nada
        outcome: list[BaseException | None] = []

        def consume() -> None:
            try:
                list(model.stream([ChatMessage(Role.USER, MEETING_TEXT)]))
                outcome.append(None)
            except (OllamaError, OSError, http.client.HTTPException) as exc:
                outcome.append(exc)

        reader = threading.Thread(target=consume, daemon=True)
        reader.start()
        peer, _ = listener.accept()
        with peer:
            while not model.busy:  # la petición ya está en vuelo
                threading.Event().wait(0.01)
            threading.Event().wait(0.1)
            model.abort()
            reader.join(3)
            assert not reader.is_alive()  # sin `abort`, esperaría hasta READ_TIMEOUT_S
    assert outcome
    assert outcome[0] is not None
    assert not model.busy


# ------------------------------------------------------------------ memoria y estadísticas


def test_ollama_memoria_del_modelo_cargado(server: FakeOllama) -> None:
    server.tags = {"models": [{"name": "qwen3.5:4b", "size": 4096, "size_vram": 1024}]}
    assert generator(server.port).memory() == ollama.Memory(4096, 1024)
    server.tags = {"models": [{"name": "qwen3.5:4b", "size": "mucho"}]}
    assert generator(server.port).memory() == ollama.Memory(0, 0)
    server.tags = {"models": []}
    assert generator(server.port).memory() is None  # no está cargado


def test_ollama_memoria_sin_servidor() -> None:
    assert generator(free_port()).memory() is None


def test_ollama_estadisticas_raras_valen_cero() -> None:
    stats = ollama.RequestStats.of({"prompt_eval_count": "?", "eval_duration": 2_000_000_000})
    assert (stats.prompt_tokens, stats.output_s) == (0, 2.0)
