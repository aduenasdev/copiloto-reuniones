"""Descarga de modelos: el ÚNICO módulo de la aplicación con red (ADR 0006).

- Solo HTTPS a `huggingface.co` o a hosts `*.hf.co`, también al seguir redirecciones.
- Sin token, sin cookies y sin datos del usuario: solo `User-Agent: meeting-copilot/<versión>`.
- Cada fichero se comprueba con su tamaño y su SHA-256 mientras baja, en una carpeta `.parcial`.
  La carpeta final aparece de golpe (se renombra) cuando todo cuadra; si algo falla, no queda nada.

Solo lo usa la orden `just modelos descargar`. La aplicación en marcha nunca descarga.
"""

from __future__ import annotations

import hashlib
import shutil
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import IO
from urllib.parse import urljoin, urlsplit

from meeting_copilot import __version__
from meeting_copilot.adapters.models.catalog import HUB, ModelFile, ModelSpec
from meeting_copilot.adapters.models.store import model_dir, partial_dir

USER_AGENT = f"meeting-copilot/{__version__}"
TIMEOUT_S = 30
SPACE_MARGIN = 1.10
MAX_REDIRECTS = 5
REDIRECT_CODES = frozenset({301, 302, 303, 307, 308})
_CHUNK = 1 << 20

Progress = Callable[[str], None]


class DownloadError(RuntimeError):
    """La descarga no se pudo completar. El mensaje dice qué fichero y por qué."""


def allowed(url: str) -> bool:
    """Solo HTTPS a huggingface.co o a su CDN (`*.hf.co`).

    Sin usuario en la URL, sin otro puerto que el 443, sin barra invertida ni espacios.
    """
    if "\\" in url or any(ord(c) < 0x21 for c in url):
        return False
    parts = urlsplit(url)
    try:
        port = parts.port
    except ValueError:
        return False
    host = (parts.hostname or "").lower()
    return (
        parts.scheme == "https"
        and "@" not in parts.netloc
        and port in (None, 443)
        and (host == HUB or host.endswith(".hf.co"))
    )


def build_opener() -> urllib.request.OpenerDirector:
    """Opener mínimo: sin cookies ni credenciales, sin `file://` ni `ftp://` ni redirecciones.

    Las redirecciones se siguen a mano en `_open`, después de comprobar cada destino con `allowed`.
    """
    opener = urllib.request.OpenerDirector()
    for handler in (
        urllib.request.ProxyHandler(),
        urllib.request.HTTPHandler(),
        urllib.request.HTTPSHandler(),
        urllib.request.HTTPDefaultErrorHandler(),
        urllib.request.HTTPErrorProcessor(),
    ):
        opener.add_handler(handler)
    return opener


def _open(opener: urllib.request.OpenerDirector, url: str) -> IO[bytes]:
    """Abre `url` siguiendo redirecciones solo hacia destinos permitidos."""
    for _ in range(MAX_REDIRECTS + 1):
        if not allowed(url):
            target = urlsplit(url)
            msg = f"Destino no permitido ({target.scheme}://{target.hostname})."
            raise DownloadError(msg)
        # La URL acaba de pasar por `allowed`; el opener no sabe abrir `file://` ni `ftp://`.
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})  # noqa: S310
        try:
            return opener.open(request, timeout=TIMEOUT_S)
        except urllib.error.HTTPError as exc:
            location = exc.headers.get("Location")
            exc.close()
            if exc.code not in REDIRECT_CODES or not location:
                raise
            url = urljoin(url, location)
    msg = f"Demasiadas redirecciones (más de {MAX_REDIRECTS})."
    raise DownloadError(msg)


def space_needed(spec: ModelSpec) -> int:
    return int(spec.total_size * SPACE_MARGIN)


def free_space(root: Path, disk_usage: Callable[[Path], int] | None = None) -> int:
    """Espacio libre donde irá el modelo (la carpeta más cercana que ya existe)."""
    probe = root
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    if disk_usage is None:
        return shutil.disk_usage(probe).free
    return disk_usage(probe)


def download(spec: ModelSpec, root: Path, *, progress: Progress | None = None) -> Path:
    """Baja todos los ficheros del modelo y devuelve su carpeta final, o lanza `DownloadError`.

    Dos descargas a la vez del mismo modelo comparten la carpeta `.parcial`: no se protege, porque
    solo se lanza a mano con `just modelos descargar`.
    """
    for file in spec.files:
        if not allowed(spec.url(file)):
            msg = f"{file.name}: destino no permitido ({spec.url(file)})."
            raise DownloadError(msg)
    opener = build_opener()
    final, partial = model_dir(spec, root), partial_dir(spec, root)
    shutil.rmtree(partial, ignore_errors=True)
    partial.mkdir(parents=True)
    try:
        for file in spec.files:
            _fetch(_open(opener, spec.url(file)), partial / file.name, file, progress)
        _install(partial, final)
    except DownloadError:
        shutil.rmtree(partial, ignore_errors=True)
        raise
    except Exception as exc:  # HTTP 404, timeout, corte (IncompleteRead no es OSError)…
        shutil.rmtree(partial, ignore_errors=True)
        msg = f"No se pudo completar la descarga ({type(exc).__name__}): {exc}"
        raise DownloadError(msg) from exc
    except BaseException:  # Ctrl+C: tampoco deja nada a medias
        shutil.rmtree(partial, ignore_errors=True)
        raise
    return final


def _install(partial: Path, final: Path) -> None:
    """Pone la carpeta verificada en su sitio.

    Si había una dañada, se aparta y vuelve a su sitio si el cambio falla.
    """
    if not final.exists():
        partial.replace(final)
        return
    old = final.with_name(f"{final.name}.viejo")
    shutil.rmtree(old, ignore_errors=True)
    final.replace(old)
    try:
        partial.replace(final)
    except BaseException:
        old.replace(final)
        raise
    shutil.rmtree(old, ignore_errors=True)


def _fetch(response: IO[bytes], target: Path, file: ModelFile, progress: Progress | None) -> None:
    digest = hashlib.sha256()
    received = 0
    next_report = 0
    with response, target.open("wb") as out:
        while chunk := response.read(_CHUNK):
            received += len(chunk)
            if received > file.size:
                msg = f"{file.name}: el servidor entrega más de {file.size} bytes."
                raise DownloadError(msg)
            digest.update(chunk)
            out.write(chunk)
            percent = received * 100 // file.size
            if progress is not None and percent >= next_report:
                progress(f"  {file.name}: {percent} %")
                next_report = percent - percent % 5 + 5
    if received != file.size:
        msg = f"{file.name}: llegaron {received} bytes de {file.size}; la descarga se cortó."
        raise DownloadError(msg)
    if digest.hexdigest() != file.sha256:
        msg = f"{file.name}: el SHA-256 no es el del catálogo; se descarta."
        raise DownloadError(msg)
