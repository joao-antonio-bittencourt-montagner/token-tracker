"""Onde cada coisa fica em cada sistema operacional."""

from __future__ import annotations

import os
import sys
from typing import List, Optional

from . import APP_NAME


def user_data_root() -> str:
    """%APPDATA% no Windows, ~/Library/Application Support no macOS, ~/.config no Linux."""
    if sys.platform.startswith("win"):
        return os.environ.get("APPDATA") or os.path.expanduser(r"~\AppData\Roaming")
    if sys.platform == "darwin":
        return os.path.join(os.path.expanduser("~"), "Library", "Application Support")
    return os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")


def app_dir() -> str:
    """Pasta do próprio TokenController (config)."""
    path = os.path.join(user_data_root(), APP_NAME)
    os.makedirs(path, exist_ok=True)
    return path


def desktop_usage_file(override: Optional[str] = None) -> str:
    """Arquivo que o Claude Desktop grava com o histórico de uso do plano."""
    if override:
        return os.path.expandvars(os.path.expanduser(override))
    return os.path.join(user_data_root(), "Claude", "plan-usage-history.json")


def claude_code_roots(overrides: Optional[List[str]] = None) -> List[str]:
    """Pastas de configuração do Claude Code que existem nesta máquina.

    Ordem: pastas da config do usuário > variável CLAUDE_CONFIG_DIR (aceita vírgulas)
    > ~/.claude > ~/.config/claude. Retorna só as que têm uma subpasta `projects`.
    """
    candidates: List[str] = []
    for p in overrides or []:
        if p and p.strip():
            candidates.append(os.path.expandvars(os.path.expanduser(p.strip())))
    env = os.environ.get("CLAUDE_CONFIG_DIR", "")
    candidates += [p.strip() for p in env.split(",") if p.strip()]
    home = os.path.expanduser("~")
    candidates += [os.path.join(home, ".claude"), os.path.join(home, ".config", "claude")]

    seen, out = set(), []
    for c in candidates:
        real = os.path.normcase(os.path.abspath(c))
        if real in seen:
            continue
        seen.add(real)
        if os.path.isdir(os.path.join(c, "projects")):
            out.append(c)
    return out
