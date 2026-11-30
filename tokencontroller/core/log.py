"""Log em arquivo: %APPDATA%\\TokenController\\tokencontroller.log (gira em 1 MB, guarda 2 antigos).

O painel roda com pythonw, sem console: sem este arquivo, qualquer erro some sem deixar rastro.
Nunca registrar o token, o conteúdo das mensagens do Claude Code ou a resposta crua do servidor.
"""

from __future__ import annotations

import logging
import os
import sys
import threading
from logging.handlers import RotatingFileHandler
from typing import Optional

from .paths import app_dir

LOG_NAME = "tokencontroller.log"
MAX_BYTES = 1_000_000
BACKUPS = 2
FORMAT = "%(asctime)s %(levelname)-7s [%(process)d] %(name)s: %(message)s"

_configured_path: Optional[str] = None


def log_path() -> str:
    return os.path.join(app_dir(), LOG_NAME)


def get(name: str) -> logging.Logger:
    """Logger do módulo, ex.: get(__name__) -> 'tokencontroller.sources.api'."""
    return logging.getLogger(name)


def setup(level: int = logging.INFO, path: Optional[str] = None) -> Optional[str]:
    """Liga o log em arquivo e captura exceções não tratadas (inclusive de threads).

    Pode ser chamado mais de uma vez; só configura na primeira. Devolve o caminho do arquivo,
    ou None se não deu para abrir (o programa segue funcionando sem log).
    """
    global _configured_path
    if _configured_path is not None:
        return _configured_path
    path = path or log_path()
    root = logging.getLogger("tokencontroller")
    root.setLevel(level)
    root.propagate = False
    try:
        handler = RotatingFileHandler(path, maxBytes=MAX_BYTES, backupCount=BACKUPS, encoding="utf-8",
                                      delay=True)
    except OSError:
        return None
    handler.setFormatter(logging.Formatter(FORMAT, datefmt="%Y-%m-%d %H:%M:%S"))
    root.addHandler(handler)
    _install_excepthooks(root)
    _configured_path = path
    return path


def shutdown() -> None:
    """Desfaz o setup (fecha o arquivo e devolve os excepthooks originais). Usado nos testes."""
    global _configured_path
    root = logging.getLogger("tokencontroller")
    for h in list(root.handlers):
        root.removeHandler(h)
        h.close()
    sys.excepthook = sys.__excepthook__
    threading.excepthook = threading.__excepthook__
    _configured_path = None


def _install_excepthooks(logger: logging.Logger) -> None:
    previous = sys.excepthook

    def on_exception(exc_type, exc, tb):
        if not issubclass(exc_type, KeyboardInterrupt):
            logger.critical("Erro não tratado", exc_info=(exc_type, exc, tb))
        if sys.stderr is not None:                  # com pythonw não há stderr
            previous(exc_type, exc, tb)

    def on_thread_exception(args):
        if args.exc_type is not SystemExit:
            name = args.thread.name if args.thread is not None else "?"
            logger.critical("Erro não tratado na thread %s", name,
                            exc_info=(args.exc_type, args.exc_value, args.exc_traceback))

    sys.excepthook = on_exception
    threading.excepthook = on_thread_exception
