"""Órdenes de `just modelos`: estado, descargar y verificar."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TextIO

from meeting_copilot.adapters.models import download as dl
from meeting_copilot.adapters.models.catalog import CATALOG, ModelSpec, get, megabytes
from meeting_copilot.adapters.models.store import Status, model_dir, models_root, status, verify

Downloader = Callable[[ModelSpec, Path], Path]


def _utf8(stream: TextIO) -> None:
    reconfigure = getattr(stream, "reconfigure", None)
    if callable(reconfigure):
        reconfigure(encoding="utf-8")


def show_status(root: Path, out: TextIO) -> int:
    print(f"Carpeta de modelos: {root}", file=out)
    for spec in CATALOG.values():
        size = megabytes(spec.total_size)
        line = (
            f"  {spec.id:<12} {spec.name:<28} {size:>10}  {spec.license:<20} {status(spec, root)}"
        )
        print(line, file=out)
        print(f"  {'':<12} {model_dir(spec, root)}", file=out)
    print("Para descargar: just modelos descargar <modelo>|todos", file=out)
    return 0


def download_models(
    ids: Sequence[str],
    root: Path,
    out: TextIO,
    err: TextIO,
    *,
    downloader: Downloader | None = None,
) -> int:
    try:
        specs = list(CATALOG.values()) if list(ids) == ["todos"] else [get(i) for i in ids]
    except ValueError as exc:
        print(exc, file=err)
        return 2

    def default_fetch(spec: ModelSpec, where: Path) -> Path:
        return dl.download(spec, where, progress=lambda line: print(line, file=err))

    fetch = downloader or default_fetch
    for spec in specs:
        if status(spec, root) is Status.COMPLETO and not verify(spec, root):
            print(f"{spec.name}: ya está descargado y verificado.", file=out)
            continue
        needed, free = dl.space_needed(spec), dl.free_space(root)
        if free < needed:
            print(
                f"{spec.name}: hace falta {megabytes(needed)} libres y hay {megabytes(free)}.",
                file=err,
            )
            return 1
        print(
            f"{spec.name} ({spec.license}): {megabytes(spec.total_size)} desde {spec.source}\n"
            f"  revisión {spec.revision}\n  destino {model_dir(spec, root)}",
            file=out,
        )
        try:
            fetch(spec, root)
        except dl.DownloadError as exc:
            print(f"{spec.name}: {exc}", file=err)
            return 1
        print(f"{spec.name}: {status(spec, root)}.", file=out)
    return 0


def verify_models(root: Path, out: TextIO, err: TextIO) -> int:
    downloaded = [spec for spec in CATALOG.values() if status(spec, root) is not Status.FALTA]
    if not downloaded:
        print("No hay modelos descargados.", file=out)
        return 0
    failed = False
    for spec in downloaded:
        problems = verify(spec, root)
        if problems:
            failed = True
            print(f"{spec.name}: {Status.DANADO}", file=err)
            for problem in problems:
                print(f"  {problem}", file=err)
        else:
            print(f"{spec.name}: verificado", file=out)
    return 1 if failed else 0


def main(
    argv: Sequence[str] | None = None,
    *,
    root: Path | None = None,
    downloader: Downloader | None = None,
) -> int:
    _utf8(sys.stdout)
    _utf8(sys.stderr)
    parser = argparse.ArgumentParser(prog="just modelos", description="Modelos locales.")
    sub = parser.add_subparsers(dest="order")
    sub.add_parser("estado", help="estado de cada modelo (por defecto)")
    get_parser = sub.add_parser("descargar", help="descarga un modelo, varios o «todos»")
    get_parser.add_argument("modelos", nargs="+")
    sub.add_parser("verificar", help="recalcula los SHA-256 de lo descargado")
    args = parser.parse_args(argv)
    where = root or models_root()
    if args.order == "descargar":
        return download_models(args.modelos, where, sys.stdout, sys.stderr, downloader=downloader)
    if args.order == "verificar":
        return verify_models(where, sys.stdout, sys.stderr)
    return show_status(where, sys.stdout)
