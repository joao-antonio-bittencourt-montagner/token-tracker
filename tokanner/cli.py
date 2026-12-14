"""Linha de comando: gui (padrão), report, config e diagnostico."""

from __future__ import annotations

import argparse
import os
import sys
import time

from . import __version__
from .core import log
from .core.config import Config

_log = log.get(__name__)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="tokanner", description="Monitor local do seu uso do Claude.")
    ap.add_argument("--version", action="version", version=f"Tokanner {__version__}")
    sub = ap.add_subparsers(dest="cmd")
    rp = sub.add_parser("report", help="relatório no terminal")
    rp.add_argument("--json", action="store_true", help="saída em JSON")
    rp.add_argument("--watch", type=int, metavar="SEG", help="repete a cada SEG segundos")
    sub.add_parser("config", help="mostra o caminho do config.json (e cria se não existir)")
    sub.add_parser("gui", help="abre o painel (padrão)")
    sub.add_parser("diagnostico", help="mostra onde o programa procurou os arquivos e o que achou")
    args = ap.parse_args(argv)
    log.setup()
    from .core import paths

    if paths.migration_note:
        _log.info("%s", paths.migration_note)
    _log.info("Início: Tokanner %s, comando '%s', Python %s (%s)", __version__, args.cmd or "gui",
              sys.version.split()[0], sys.executable)

    if args.cmd == "config":
        cfg = Config.load()
        if not os.path.exists(Config.path()):
            cfg.save()
        print(Config.path())
        return 0

    if args.cmd == "diagnostico":
        return _diagnostico()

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
        from .ui.qt.app import run          # interface nova (PySide6)
        return run()
    except ImportError as exc:
        _log.warning("PySide6 indisponível (%s); usando a interface tkinter", exc)
        print(f"PySide6 não disponível ({exc}); usando a interface simples em tkinter.\n"
              "Para a interface nova rode scripts\\instalar_dependencias.bat", file=sys.stderr)
    try:
        from .ui.tk.app import run
    except ImportError as exc:  # Python sem tkinter
        _log.error("Nenhuma interface disponível: %s", exc)
        print(f"Não foi possível abrir a interface ({exc}).\n"
              "Instale o Python com o Tcl/Tk (padrão no instalador do python.org) "
              "ou use:  python -m tokanner report", file=sys.stderr)
        return 1
    return run()


def _diagnostico() -> int:
    from .core.paths import (claude_code_roots, desktop_data_dirs, desktop_usage_candidates,
                        desktop_usage_file, find_desktop_files)

    cfg = Config.load()
    print(f"Tokanner {__version__} · Python {sys.version.split()[0]} · {sys.executable}")
    print(f"config: {Config.path()}")
    print(f"log:    {log.log_path()}\n")
    if "\\WindowsApps\\" in sys.executable:
        print("ATENÇÃO: este é o Python da Microsoft Store. Ele roda isolado e não enxerga a pasta\n"
              "%APPDATA%\\Claude do Claude Desktop. Instale o Python do python.org e recrie o atalho.\n")
    print("Pastas do Claude Desktop:")
    for d in desktop_data_dirs():
        print(f"  [{'existe' if os.path.isdir(d) else 'não existe'}] {d}")
        if os.path.isdir(d):
            try:
                print("        conteúdo:", ", ".join(sorted(os.listdir(d))[:40]))
            except OSError as exc:
                print("        sem permissão para listar:", exc)
    print("\nCaminhos esperados do histórico:")
    for c in desktop_usage_candidates():
        print(f"  [{'OK' if os.path.isfile(c) else '--'}] {c}")
    extra = find_desktop_files()
    print("\nEncontrados na busca:", *(extra or ["(nenhum)"]), sep="\n  ")
    print("\nArquivo que será usado:", desktop_usage_file(cfg.desktop_file))
    roots = claude_code_roots(cfg.claude_code_dirs)
    print("\nClaude Code:", ", ".join(roots) or "(não encontrado)")

    from .sources.api import ApiUsageClient, DEFAULT_UA, read_token

    print(f"\nServidor (fonte configurada: {cfg.data_source}):")
    tok, exp, err = read_token(roots)
    if tok is None:
        print("  ", err)
    else:
        left = (exp / 1000 - time.time()) / 60 if exp else None
        print(f"   login do Claude Code encontrado (token termina em ...{tok[-4:]}"
              + (f", vence em {left:.0f} min)" if left is not None else ")"))
        r = ApiUsageClient(user_agent=cfg.api_user_agent or DEFAULT_UA).fetch(roots)
        if r.ok:
            print(f"   OK: sessão {r.five_pct:.0f}% · semana {r.week_pct:.0f}%")
        else:
            print("   ERRO:", r.error)
    return 0


def gui_main() -> int:
    """Abre direto o painel (usado pelo Tokanner.pyw e pelo comando tokanner-gui)."""
    return main(["gui"])
