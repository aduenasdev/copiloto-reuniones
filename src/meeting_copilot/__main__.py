"""`python -m meeting_copilot` (o `just panel`): abre el panel.

Con `--falso`, sin hardware ni disco: audio, configuración y reuniones en memoria.
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Sequence

from meeting_copilot.bootstrap import PanelChoice, run_panel


def parse(argv: Sequence[str]) -> PanelChoice:
    parser = argparse.ArgumentParser(prog="meeting_copilot", description="Abre el panel.")
    parser.add_argument(
        "--falso",
        action="store_true",
        help="audio, configuración y reuniones falsos y en memoria (para probar sin hardware)",
    )
    args = parser.parse_args(list(argv))
    if args.falso:
        return PanelChoice(audio="fake", settings="memoria", archive="memoria")
    return PanelChoice()


def main(argv: Sequence[str] | None = None) -> int:  # pragma: no cover - abre el panel
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    args = list(sys.argv[1:] if argv is None else argv)
    return run_panel(parse(args), [sys.argv[0], *args])


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
