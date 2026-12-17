"""Onde cada coisa fica em cada sistema operacional."""

from __future__ import annotations

import os
import shutil
import sys
from typing import List, Optional

from .. import APP_NAME

PACKAGE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # .../tokanner
PROJECT_DIR = os.path.dirname(PACKAGE_DIR)                                   # raiz do projeto


def resource(name: str) -> str:
    """Caminho de um arquivo em tokanner/resources (ícones etc.)."""
    return os.path.join(PACKAGE_DIR, "resources", name)


def is_frozen() -> bool:
    """True quando roda como executável gerado pelo PyInstaller (Tokanner.exe)."""
    return bool(getattr(sys, "frozen", False))


def launcher_path() -> str:
    """O que abre o painel: o próprio .exe, ou o Tokanner.pyw da raiz quando roda do código."""
    if is_frozen():
        return sys.executable
    return os.path.join(PROJECT_DIR, "Tokanner.pyw")


def launch_command() -> str:
    """Linha de comando para abrir o painel (usada em "iniciar com o Windows")."""
    if is_frozen():
        return f'"{sys.executable}"'
    exe = sys.executable
    if exe.lower().endswith("python.exe"):          # pythonw: sem janela de console
        w = exe[:-10] + "pythonw.exe"
        exe = w if os.path.exists(w) else exe
    return f'"{exe}" "{launcher_path()}"'


def user_data_root() -> str:
    """%APPDATA% no Windows, ~/Library/Application Support no macOS, ~/.config no Linux."""
    if sys.platform.startswith("win"):
        return os.environ.get("APPDATA") or os.path.expanduser(r"~\AppData\Roaming")
    if sys.platform == "darwin":
        return os.path.join(os.path.expanduser("~"), "Library", "Application Support")
    return os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")


LEGACY_APP_NAME = "TokenController"     # nome do app até a 1.2 (pasta de dados, autostart, atalhos)
migration_note: Optional[str] = None    # o que a migração fez (registrado no log assim que ele abre)
_migrated = False
_pending_legacy_cleanup: List[str] = []


def finish_legacy_migration() -> Optional[str]:
    """Chamado depois de fechar a cópia antiga: traz o config.json final dela e apaga a pasta velha.

    Só age se a pasta foi COPIADA nesta execução (a cópia antiga estava aberta e salvou a posição ao sair).
    Devolve uma frase para o log, ou None.
    """
    import shutil

    notes = []
    while _pending_legacy_cleanup:
        old = _pending_legacy_cleanup.pop()
        new = os.path.join(user_data_root(), APP_NAME)
        cfg = os.path.join(old, "config.json")
        if os.path.exists(cfg):
            try:
                shutil.copy2(cfg, os.path.join(new, "config.json"))
            except OSError:
                pass
        shutil.rmtree(old, ignore_errors=True)
        notes.append(f"Pasta antiga removida: {old}" if not os.path.exists(old)
                     else f"Pasta antiga não pôde ser removida (em uso?): {old}")
    return "; ".join(notes) or None


def app_dir() -> str:
    """Pasta do próprio Tokanner (config, histórico, log)."""
    path = os.path.join(user_data_root(), APP_NAME)
    _migrate_legacy_dir(path)
    os.makedirs(path, exist_ok=True)
    return path


def _migrate_legacy_dir(new_path: str) -> None:
    """Na 1ª abertura depois de renomear: traz %APPDATA%\\TokenController para %APPDATA%\\Tokanner."""
    global _migrated, migration_note
    if _migrated:
        return
    _migrated = True
    old = os.path.join(user_data_root(), LEGACY_APP_NAME)
    if not os.path.isdir(old) or os.path.exists(new_path):
        return
    try:
        os.replace(old, new_path)                    # mesmo disco: instantâneo
        how = "movida"
    except OSError:                                  # pasta em uso (cópia antiga aberta): copia
        import shutil

        try:
            shutil.copytree(old, new_path)
        except OSError as exc:
            migration_note = f"Não foi possível migrar {old}: {exc}"
            return
        how = "copiada (a antiga estava em uso)"
        _pending_legacy_cleanup.append(old)
    old_log = os.path.join(new_path, "tokencontroller.log")
    if os.path.exists(old_log):
        try:
            os.replace(old_log, os.path.join(new_path, "tokanner.log"))
        except OSError:
            pass
    migration_note = f"Dados do {LEGACY_APP_NAME} {how}: {old} -> {new_path}"


DESKTOP_FILE_NAME = "plan-usage-history.json"


def desktop_data_dirs() -> List[str]:
    """Pastas de dados do Claude Desktop (instalador normal e Microsoft Store)."""
    dirs = [os.path.join(user_data_root(), "Claude")]
    if sys.platform.startswith("win"):
        local = os.environ.get("LOCALAPPDATA") or os.path.expanduser(r"~\AppData\Local")
        pkgs = os.path.join(local, "Packages")
        try:
            names = sorted(n for n in os.listdir(pkgs) if n.lower().startswith("claude_"))
        except OSError:
            names = []
        for n in names:
            dirs.append(os.path.join(pkgs, n, "LocalCache", "Roaming", "Claude"))
            dirs.append(os.path.join(pkgs, n, "LocalCache", "Local", "Claude"))
        # versão da Store que "saiu" do sandbox: %LOCALAPPDATA%\Claude-Data\claude_<id>\
        data = os.path.join(local, "Claude-Data")
        try:
            subs = sorted(os.listdir(data))
        except OSError:
            subs = []
        dirs += [os.path.join(data, d) for d in subs if os.path.isdir(os.path.join(data, d))]
    return dirs


def find_desktop_files(max_depth: int = 4) -> List[str]:
    """Procura plan-usage-history.json dentro das pastas do Claude Desktop (até max_depth níveis)."""
    found: List[str] = []
    skip = {"cache", "code cache", "gpucache", "dawncache", "crashpad", "logs", "blob_storage",
            "indexeddb", "service worker", "session storage", "vm_bundles", "claude-code"}
    for base in desktop_data_dirs():
        base_depth = base.rstrip("\\/").count(os.sep)
        for dirpath, dirs, files in os.walk(base):
            if dirpath.count(os.sep) - base_depth >= max_depth:
                dirs[:] = []
            dirs[:] = [d for d in dirs if d.lower() not in skip]
            if DESKTOP_FILE_NAME in files:
                found.append(os.path.join(dirpath, DESKTOP_FILE_NAME))
    return found


def desktop_usage_candidates() -> List[str]:
    """Todos os lugares onde o Claude Desktop pode gravar o histórico.

    No Windows há dois tipos de instalação:
      * instalador normal  -> %APPDATA%\\Claude\\
      * Microsoft Store (MSIX) -> o Windows redireciona o AppData do app para
        %LOCALAPPDATA%\\Packages\\Claude_<id>\\LocalCache\\Roaming\\Claude\\
    """
    out = [os.path.join(user_data_root(), "Claude", DESKTOP_FILE_NAME)]
    if sys.platform.startswith("win"):
        local = os.environ.get("LOCALAPPDATA") or os.path.expanduser(r"~\AppData\Local")
        pkgs = os.path.join(local, "Packages")
        try:
            names = sorted(n for n in os.listdir(pkgs) if n.lower().startswith("claude_"))
        except OSError:
            names = []
        for n in names:
            out.append(os.path.join(pkgs, n, "LocalCache", "Roaming", "Claude", DESKTOP_FILE_NAME))
        data = os.path.join(local, "Claude-Data")
        try:
            subs = sorted(os.listdir(data))
        except OSError:
            subs = []
        out += [os.path.join(data, d, DESKTOP_FILE_NAME) for d in subs]
    return out


def desktop_usage_file(override: Optional[str] = None) -> str:
    """Arquivo que o Claude Desktop grava com o histórico de uso do plano.

    Com vários candidatos existentes, usa o modificado mais recentemente.
    Se nenhum existir, devolve o primeiro (para a mensagem de erro).
    """
    if override:
        return os.path.expandvars(os.path.expanduser(override))
    found = []
    for c in dict.fromkeys(desktop_usage_candidates() + find_desktop_files()):
        try:
            found.append((os.path.getmtime(c), c))
        except OSError:
            pass
    if found:
        return max(found)[1]
    return desktop_usage_candidates()[0]


def codex_home() -> str:
    """Pasta do Codex (OpenAI / ChatGPT): variável CODEX_HOME ou ~/.codex."""
    env = os.environ.get("CODEX_HOME", "").strip()
    return os.path.expandvars(os.path.expanduser(env)) if env else os.path.join(os.path.expanduser("~"), ".codex")


def codex_session_dirs() -> List[str]:
    """Pastas com as sessões do Codex que existem (sessions/ e archived_sessions/)."""
    home = codex_home()
    return [d for d in (os.path.join(home, "sessions"), os.path.join(home, "archived_sessions")) if os.path.isdir(d)]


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


def antigravity_cli_path(override: Optional[str] = None) -> Optional[str]:
    """Localiza o executável `agy` (Antigravity CLI) dinamicamente nesta máquina."""
    if override and override.strip():
        cand = os.path.expandvars(os.path.expanduser(override.strip()))
        if os.path.isfile(cand):
            return cand
        return shutil.which(cand)

    resolved = shutil.which("agy")
    if resolved:
        return resolved

    home = os.path.expanduser("~")
    exe = "agy.exe" if sys.platform.startswith("win") else "agy"
    candidates = [
        os.path.join(home, ".gemini", "antigravity-cli", "bin", exe),
        os.path.join(home, ".local", "bin", exe),
    ]
    if sys.platform.startswith("win"):
        local = os.environ.get("LOCALAPPDATA") or os.path.join(home, "AppData", "Local")
        candidates.append(os.path.join(local, "agy", "bin", exe))
    else:
        candidates.append("/usr/local/bin/agy")

    for c in candidates:
        if os.path.isfile(c):
            return c
    return None


def antigravity_conversation_dirs(overrides: Optional[List[str]] = None) -> List[str]:
    """Pastas de bancos de conversa do Antigravity/Gemini que existem nesta máquina."""
    candidates: List[str] = []
    for p in overrides or []:
        if p and p.strip():
            candidates.append(os.path.expandvars(os.path.expanduser(p.strip())))
    home = os.path.expanduser("~")
    candidates += [
        os.path.join(home, ".gemini", "antigravity", "conversations"),
        os.path.join(home, ".gemini", "antigravity-cli", "conversations"),
    ]
    seen, out = set(), []
    for c in candidates:
        real = os.path.normcase(os.path.abspath(c))
        if real in seen:
            continue
        seen.add(real)
        if os.path.isdir(c):
            out.append(c)
    return out
