"""Ponto de entrada.

    python -m tokencontroller            -> abre o painel (padrão)
    python -m tokencontroller report     -> imprime um relatório no terminal
    python -m tokencontroller report --json
    python -m tokencontroller report --watch 30   -> atualiza a cada 30 s
    python -m tokencontroller config     -> mostra onde fica o config.json
"""

from __future__ import annotations

import argparse
import os
import sys
import time

from . import __version__
from .config import Config


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="tokencontroller", description="Monitor local do seu uso do Claude.")
    ap.add_argument("--version", action="version", version=f"TokenController {__version__}")
    sub = ap.add_subparsers(dest="cmd")
    rp = sub.add_parser("report", help="relatório no terminal")
    rp.add_argument("--json", action="store_true", help="saída em JSON")
    rp.add_argument("--watch", type=int, metavar="SEG", help="repete a cada SEG segundos")
    sub.add_parser("config", help="mostra o caminho do config.json (e cria se não existir)")
    sub.add_parser("gui", help="abre o painel (padrão)")
    args = ap.parse_args(argv)

    if args.cmd == "config":
        cfg = Config.load()
        if not os.path.exists(Config.path()):
            cfg.save()
        print(Config.path())
        return 0

    if args.cmd == "report":
        from .report import dumps_json, to_text
        from .service import UsageService

        svc = UsageService(Config.load())
        while True:
            snap = svc.snapshot()
            text = dumps_json(snap) if args.json else to_text(snap)
            if args.watch:
                os.system("cls" if os.name == "nt" else "clear")
            print(text)
            if not args.watch:
                return 0
            time.sleep(max(5, args.watch))

    try:
        from .gui.app import run
    except ImportError as exc:  # Python sem tkinter
        print(f"Não foi possível abrir a interface ({exc}).\n"
              "Instale o Python com o Tcl/Tk (padrão no instalador do python.org) "
              "ou use:  python -m tokencontroller report", file=sys.stderr)
        return 1
    return run()


if __name__ == "__main__":
    sys.exit(main())
