"""Abrir junto com o Windows: valor "Tokanner" em HKCU\\...\\CurrentVersion\\Run (sem precisar de admin).

Também migra o que o TokenController (nome até a 1.2) deixou: o valor "TokenController" do registro
e o atalho TokenController.lnk da pasta Inicializar, que apontavam para arquivos que não existem mais.
"""

from __future__ import annotations

import os
from typing import Optional

from .. import APP_NAME
from .paths import LEGACY_APP_NAME, launch_command

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def enabled() -> bool:
    return _get(APP_NAME) is not None


def set_enabled(on: bool) -> None:
    if os.name != "nt":
        return
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, launch_command())
        else:
            _delete(k, APP_NAME)


def migrate_legacy() -> Optional[str]:
    """Troca o autostart do nome antigo pelo novo. Devolve uma frase para o log, ou None se não havia nada."""
    if os.name != "nt":
        return None
    notes = []
    had_legacy = False
    if _get(LEGACY_APP_NAME) is not None:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            _delete(k, LEGACY_APP_NAME)
        had_legacy = True
        notes.append(f"registro '{LEGACY_APP_NAME}' removido")
    lnk = os.path.join(_startup_folder(), f"{LEGACY_APP_NAME}.lnk")
    if os.path.exists(lnk):
        try:
            os.remove(lnk)
            had_legacy = True
            notes.append(f"atalho {lnk} removido")
        except OSError as exc:
            notes.append(f"atalho {lnk} não pôde ser removido ({exc})")
    if had_legacy and not enabled():
        set_enabled(True)
        notes.append(f"'{APP_NAME}' ativado no lugar")
    return ("Abrir com o Windows migrado: " + "; ".join(notes)) if notes else None


# ---------------------------------------------------------------- detalhes
def _get(name: str) -> Optional[str]:
    if os.name != "nt":
        return None
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return None


def _delete(key, name: str) -> None:
    import winreg

    try:
        winreg.DeleteValue(key, name)
    except OSError:
        pass


def _startup_folder() -> str:
    appdata = os.environ.get("APPDATA") or os.path.expanduser(r"~\AppData\Roaming")
    return os.path.join(appdata, "Microsoft", "Windows", "Start Menu", "Programs", "Startup")
