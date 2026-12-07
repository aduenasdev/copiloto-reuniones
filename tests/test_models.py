"""Descarga de modelos (spec `descarga-de-modelos`, ADR 0006), sin red: un servidor en 127.0.0.1."""

from __future__ import annotations

import dataclasses
import hashlib
import io
import re
import sys
import threading
import urllib.request
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import cast

import pytest

from meeting_copilot import __version__
from meeting_copilot.adapters.models import catalog, cli, store
from meeting_copilot.adapters.models import download as dl
from meeting_copilot.adapters.models.catalog import CATALOG, ModelFile, ModelSpec

CONTENT = {"config.json": b'{"model_type": "prueba"}', "modelo.onnx": bytes(range(256)) * 40}


def file_of(name: str, data: bytes | None = None) -> ModelFile:
    data = CONTENT[name] if data is None else data
    return ModelFile(name, len(data), hashlib.sha256(data).hexdigest())


TINY = ModelSpec(
    id="diminuto",
    name="Modelo diminuto",
    license="MIT",
    repo="prueba/diminuto",
    revision="0" * 40,
    files=(file_of("config.json"), file_of("modelo.onnx")),
)


class Server:
    """Servidor de prueba: ficheros, redirecciones, cortes y registro de cabeceras."""

    def __init__(self) -> None:
        self.headers: list[dict[str, str]] = []
        self.files = dict(CONTENT)
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:
                pass

            def do_GET(self) -> None:
                outer.headers.append(dict(self.headers.items()))
                # /<ruta>/<repo>/resolve/<revisión>/<fichero>: la ruta dice qué hace el servidor.
                parts = self.path.lstrip("/").split("/")
                kind, name = parts[0], parts[-1]
                if kind == "files" and name in outer.files:
                    self._send(outer.files[name])
                elif kind == "redir":
                    self.send_response(302)
                    self.send_header("Location", f"/files/{name}")
                    self.end_headers()
                elif kind == "fuera":
                    self.send_response(302)
                    self.send_header("Location", "https://ejemplo.com/modelo.onnx")
                    self.end_headers()
                elif kind == "bucle":
                    self.send_response(302)
                    self.send_header("Location", f"/bucle/{name}")
                    self.end_headers()
                elif kind == "corte":
                    data = outer.files[name]
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data[: len(data) // 2])
                    self.wfile.flush()
                    self.close_connection = True
                else:
                    self.send_error(404)

            def _send(self, data: bytes) -> None:
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def local(self, url: str) -> bool:
        return url.startswith(f"{self.base}/")


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> Iterator[Server]:
    srv = Server()
    # Mientras dura la prueba, el único destino permitido es este servidor (y no Hugging Face).
    monkeypatch.setattr(dl, "allowed", srv.local)
    srv.thread.start()
    yield srv
    srv.httpd.shutdown()
    srv.httpd.server_close()


def fetch(server: Server, root: Path, route: str = "files", spec: ModelSpec = TINY) -> Path:
    return dl.download(dataclasses.replace(spec, base=f"{server.base}/{route}"), root)


def assert_nothing_left(root: Path, spec: ModelSpec = TINY) -> None:
    assert not store.model_dir(spec, root).exists()
    assert not store.partial_dir(spec, root).exists()
    assert store.status(spec, root) is store.Status.FALTA


# ------------------------------------------------------------------ catálogo


def test_catalog_fijado() -> None:
    assert set(CATALOG) == {"parakeet-v3", "silero"}
    for spec in CATALOG.values():
        assert re.fullmatch(r"[0-9a-f]{40}", spec.revision)
        assert spec.files
        for file in spec.files:
            assert file.size > 0
            assert re.fullmatch(r"[0-9a-f]{64}", file.sha256)
            assert spec.url(file) == (
                f"https://huggingface.co/{spec.repo}/resolve/{spec.revision}/{file.name}"
            )
            assert dl.allowed(spec.url(file))
        assert spec.base == "https://huggingface.co"


def test_catalog_nombre_desconocido() -> None:
    with pytest.raises(ValueError, match="Disponibles: parakeet-v3, silero"):
        catalog.get("whisper-gigante")
    assert catalog.get("silero") is catalog.SILERO
    assert catalog.megabytes(670_480_039) == "670,5 MB"
    assert catalog.SILERO.source == "huggingface.co/istupakov/silero-vad-onnx"


# ------------------------------------------------------------------ carpeta y estado


def test_store_carpeta_raiz() -> None:
    assert store.models_root({"MEETING_COPILOT_MODELOS": "D:/otra"}) == Path("D:/otra")
    assert store.models_root({"LOCALAPPDATA": "C:/L"}) == Path("C:/L/meeting-copilot/modelos")
    assert store.models_root({}).parts[-2:] == ("meeting-copilot", "modelos")
    assert isinstance(store.models_root(), Path)


def test_store_carpeta_de_la_aplicacion_empaquetada(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    exe = tmp_path / "Copiloto de reuniones" / "Copiloto de reuniones.exe"
    exe.parent.mkdir()
    assert store.bundled_root() is None  # sin empaquetar
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe))
    bundled = exe.parent / "modelos"
    assert store.bundled_root() == bundled
    env = {"LOCALAPPDATA": "C:/L"}
    # Sin carpeta al lado, como siempre.
    assert store.models_root(env) == Path("C:/L/meeting-copilot/modelos")
    bundled.mkdir()
    assert store.models_root(env) == bundled
    # La variable sigue mandando.
    assert store.models_root({**env, "MEETING_COPILOT_MODELOS": "D:/otra"}) == Path("D:/otra")


def write_model(root: Path, spec: ModelSpec = TINY) -> Path:
    folder = store.model_dir(spec, root)
    folder.mkdir(parents=True)
    for file in spec.files:
        (folder / file.name).write_bytes(CONTENT[file.name])
    return folder


def test_store_estados(tmp_path: Path) -> None:
    assert store.status(TINY, tmp_path) is store.Status.FALTA
    assert store.ready_dir(TINY, tmp_path) is None
    assert store.verify(TINY, tmp_path) == ["diminuto: no está descargado"]
    folder = write_model(tmp_path)
    assert store.status(TINY, tmp_path) is store.Status.COMPLETO
    assert store.ready_dir(TINY, tmp_path) == folder
    assert store.verify(TINY, tmp_path) == []
    # Mismo tamaño, otro contenido: el estado rápido no lo ve; verificar sí.
    tampered = bytearray(CONTENT["modelo.onnx"])
    tampered[0] ^= 0xFF
    (folder / "modelo.onnx").write_bytes(bytes(tampered))
    assert store.status(TINY, tmp_path) is store.Status.COMPLETO
    assert store.verify(TINY, tmp_path) == ["diminuto: el SHA-256 de modelo.onnx no cuadra"]
    (folder / "modelo.onnx").write_bytes(b"corto")
    assert store.status(TINY, tmp_path) is store.Status.DANADO
    assert "mide 5 bytes" in store.verify(TINY, tmp_path)[0]
    (folder / "config.json").unlink()
    assert "diminuto: falta config.json" in store.verify(TINY, tmp_path)


# ------------------------------------------------------------------ descarga


def test_download_buena_y_cabeceras(server: Server, tmp_path: Path) -> None:
    folder = fetch(server, tmp_path)
    assert folder == store.model_dir(TINY, tmp_path)
    assert store.verify(TINY, tmp_path) == []
    assert not store.partial_dir(TINY, tmp_path).exists()
    for headers in server.headers:
        lowered = {k.lower(): v for k, v in headers.items()}
        assert lowered["user-agent"] == f"meeting-copilot/{__version__}"
        assert "authorization" not in lowered
        assert "cookie" not in lowered


def test_download_sigue_redirecciones_permitidas(server: Server, tmp_path: Path) -> None:
    fetch(server, tmp_path, route="redir")
    assert store.verify(TINY, tmp_path) == []


def test_download_hash_equivocado(server: Server, tmp_path: Path) -> None:
    server.files["modelo.onnx"] = bytes(reversed(CONTENT["modelo.onnx"]))  # mismo tamaño
    with pytest.raises(dl.DownloadError, match=r"modelo\.onnx: el SHA-256 no es el del catálogo"):
        fetch(server, tmp_path)
    assert_nothing_left(tmp_path)


def test_download_mas_grande_de_lo_esperado(server: Server, tmp_path: Path) -> None:
    server.files["config.json"] = CONTENT["config.json"] + b" " * 10
    with pytest.raises(dl.DownloadError, match="más de"):
        fetch(server, tmp_path)
    assert_nothing_left(tmp_path)


def test_download_corte_a_mitad(server: Server, tmp_path: Path) -> None:
    with pytest.raises(dl.DownloadError, match=r"config\.json|IncompleteRead|cortó"):
        fetch(server, tmp_path, route="corte")
    assert_nothing_left(tmp_path)


def test_download_404(server: Server, tmp_path: Path) -> None:
    with pytest.raises(dl.DownloadError, match="404"):
        fetch(server, tmp_path, route="nada")
    assert_nothing_left(tmp_path)


def test_download_redireccion_a_otro_host(server: Server, tmp_path: Path) -> None:
    with pytest.raises(dl.DownloadError, match=r"Destino no permitido \(https://ejemplo.com\)"):
        fetch(server, tmp_path, route="fuera")
    assert_nothing_left(tmp_path)


def test_download_demasiadas_redirecciones(server: Server, tmp_path: Path) -> None:
    with pytest.raises(dl.DownloadError, match="Demasiadas redirecciones"):
        fetch(server, tmp_path, route="bucle")
    assert_nothing_left(tmp_path)


def test_download_destino_inicial_no_permitido(tmp_path: Path) -> None:
    with pytest.raises(dl.DownloadError, match="destino no permitido"):
        dl.download(dataclasses.replace(TINY, base="http://huggingface.co"), tmp_path)
    assert_nothing_left(tmp_path)


def test_download_sustituye_un_modelo_danado(server: Server, tmp_path: Path) -> None:
    folder = write_model(tmp_path)
    (folder / "modelo.onnx").write_bytes(b"corto")
    fetch(server, tmp_path)
    assert store.verify(TINY, tmp_path) == []


def test_download_sustitucion_fallida_conserva_lo_que_habia(
    server: Server, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = write_model(tmp_path)
    (folder / "modelo.onnx").write_bytes(b"corto")
    real_replace = Path.replace

    def failing_replace(self: Path, target: Path) -> Path:
        if self.name.endswith(store.PARTIAL_SUFFIX):
            raise PermissionError("carpeta bloqueada")
        return real_replace(self, target)

    monkeypatch.setattr(Path, "replace", failing_replace)
    with pytest.raises(dl.DownloadError, match="carpeta bloqueada"):
        fetch(server, tmp_path)
    assert (folder / "modelo.onnx").read_bytes() == b"corto"
    assert not store.partial_dir(TINY, tmp_path).exists()
    assert not folder.with_name(f"{folder.name}.viejo").exists()


def test_download_ctrl_c_no_deja_nada(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def interrupted(*_: object) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(dl, "_fetch", interrupted)

    def opened(*_: object) -> io.BytesIO:
        return io.BytesIO(b"")

    monkeypatch.setattr(dl, "_open", opened)
    with pytest.raises(KeyboardInterrupt):
        dl.download(TINY, tmp_path)
    assert_nothing_left(tmp_path)


@pytest.mark.parametrize(
    ("url", "ok"),
    [
        ("https://huggingface.co/x", True),
        ("https://us.aws.cdn.hf.co/x", True),
        ("https://cas-bridge.xethub.hf.co/x", True),
        ("http://huggingface.co/x", False),
        ("https://huggingface.co.ejemplo.com/x", False),
        ("https://hf.co.evil/x", False),
        ("https://falsohf.co/x", False),
        ("ftp://huggingface.co/x", False),
        ("file:///C:/x", False),
        ("https://evil.com\\@huggingface.co/x", False),
        ("https://usuario@huggingface.co/x", False),
        ("https://huggingface.co:8443/x", False),
        ("https://huggingface.co:443/x", True),
        ("https://huggingface.co:malo/x", False),
        ("https://hugging face.co/x", False),
    ],
)
def test_download_destinos_permitidos(url: str, ok: bool) -> None:
    assert dl.allowed(url) is ok


def test_download_opener_minimo() -> None:
    opener = dl.build_opener()
    # `handlers` no está en los tipos de la librería estándar, pero es la lista real del opener.
    handlers = cast("list[urllib.request.BaseHandler]", vars(opener)["handlers"])
    kinds: set[type[urllib.request.BaseHandler]] = {type(h) for h in handlers}
    assert urllib.request.HTTPRedirectHandler not in kinds
    assert urllib.request.FileHandler not in kinds
    assert urllib.request.FTPHandler not in kinds
    assert urllib.request.HTTPCookieProcessor not in kinds
    assert not any(issubclass(k, urllib.request.AbstractBasicAuthHandler) for k in kinds)


def test_download_espacio_libre(tmp_path: Path) -> None:
    assert dl.space_needed(TINY) == int(TINY.total_size * 1.1)
    assert dl.free_space(tmp_path / "no" / "existe", lambda p: 123 if p == tmp_path else 0) == 123
    assert dl.free_space(tmp_path) > 0


# ------------------------------------------------------------------ órdenes


@pytest.fixture
def tiny_catalog(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(catalog, "CATALOG", {TINY.id: TINY})
    monkeypatch.setattr(cli, "CATALOG", {TINY.id: TINY})


def fake_downloader(calls: list[str]) -> cli.Downloader:
    def run(spec: ModelSpec, root: Path) -> Path:
        calls.append(spec.id)
        return write_model(root, spec)

    return run


def test_cli_estado(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main([], root=tmp_path) == 0
    out = capsys.readouterr().out
    assert str(tmp_path) in out
    assert "parakeet-v3" in out and "silero" in out and "falta" in out
    for spec in CATALOG.values():
        assert str(store.model_dir(spec, tmp_path)) in out


@pytest.mark.usefixtures("tiny_catalog")
def test_cli_descargar(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    calls: list[str] = []
    assert cli.main(["descargar", "todos"], root=tmp_path, downloader=fake_downloader(calls)) == 0
    out = capsys.readouterr().out
    assert calls == ["diminuto"]
    assert "huggingface.co/prueba/diminuto" in out
    assert str(store.model_dir(TINY, tmp_path)) in out
    assert "Modelo diminuto: completo." in out
    # Ya descargado y verificado: no se vuelve a pedir nada.
    assert (
        cli.main(["descargar", "diminuto"], root=tmp_path, downloader=fake_downloader(calls)) == 0
    )
    assert calls == ["diminuto"]
    assert "ya está descargado y verificado" in capsys.readouterr().out


def test_cli_modelo_desconocido(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    calls: list[str] = []
    assert (
        cli.main(["descargar", "whisper-gigante"], root=tmp_path, downloader=fake_downloader(calls))
        == 2
    )
    assert calls == []
    assert "Disponibles" in capsys.readouterr().err


@pytest.mark.usefixtures("tiny_catalog")
def test_cli_disco_lleno(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def no_space(root: Path) -> int:
        return 10

    monkeypatch.setattr(dl, "free_space", no_space)
    calls: list[str] = []
    assert (
        cli.main(["descargar", "diminuto"], root=tmp_path, downloader=fake_downloader(calls)) == 1
    )
    assert calls == []
    assert "hace falta" in capsys.readouterr().err


@pytest.mark.usefixtures("tiny_catalog")
def test_cli_error_de_descarga(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    def failing(spec: ModelSpec, root: Path) -> Path:
        raise dl.DownloadError("modelo.onnx: el SHA-256 no es el del catálogo; se descarta.")

    assert cli.main(["descargar", "diminuto"], root=tmp_path, downloader=failing) == 1
    assert "SHA-256" in capsys.readouterr().err


@pytest.mark.usefixtures("tiny_catalog")
def test_cli_descarga_por_defecto_usa_el_modulo_de_descarga(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []

    def fake_download(spec: ModelSpec, root: Path, **kwargs: object) -> Path:
        progress = kwargs["progress"]
        assert callable(progress)
        progress("  modelo.onnx: 100 %")
        calls.append(spec.id)
        return write_model(root, spec)

    monkeypatch.setattr(dl, "download", fake_download)
    assert cli.main(["descargar", "diminuto"], root=tmp_path) == 0
    assert calls == ["diminuto"]


@pytest.mark.usefixtures("tiny_catalog")
def test_cli_verificar(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["verificar"], root=tmp_path) == 0
    assert "No hay modelos descargados" in capsys.readouterr().out
    folder = write_model(tmp_path)
    assert cli.main(["verificar"], root=tmp_path) == 0
    assert "Modelo diminuto: verificado" in capsys.readouterr().out
    (folder / "modelo.onnx").write_bytes(b"x" * TINY.files[1].size)
    assert cli.main(["verificar"], root=tmp_path) == 1
    err = capsys.readouterr().err
    assert "dañado" in err and "modelo.onnx" in err
