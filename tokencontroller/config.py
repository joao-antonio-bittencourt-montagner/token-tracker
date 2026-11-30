"""Configuração em JSON simples, editável à mão.

Fica em <pasta de dados do usuário>/TokenController/config.json.
Qualquer chave ausente usa o valor padrão abaixo.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field, fields
from typing import List, Optional

from .paths import app_dir


@dataclass
class Config:
    refresh_seconds: int = 60            # de quanto em quanto tempo relê os arquivos
    warn_percent: float = 70.0           # amarelo + alerta
    crit_percent: float = 90.0           # vermelho + alerta
    alerts: bool = True                  # mostrar aviso ao cruzar os limites acima
    opacity: float = 0.95                # transparência do painel (0.3 a 1.0)
    always_on_top: bool = True
    x: Optional[int] = None              # posição salva do painel
    y: Optional[int] = None
    desktop_file: str = ""               # caminho alternativo do plan-usage-history.json
    claude_code_dirs: List[str] = field(default_factory=list)  # pastas extras do Claude Code
    retention_days: int = 31             # quantos dias de logs do Claude Code manter em memória
    org: str = ""                        # organização (se você tiver mais de uma conta no Desktop)

    # ------------------------------------------------------------------
    @staticmethod
    def path() -> str:
        return os.path.join(app_dir(), "config.json")

    @classmethod
    def load(cls) -> "Config":
        cfg = cls()
        try:
            with open(cls.path(), "r", encoding="utf-8") as fh:
                raw = json.load(fh)
        except (OSError, ValueError):
            return cfg
        valid = {f.name for f in fields(cls)}
        for k, v in raw.items():
            if k in valid:
                setattr(cfg, k, v)
        cfg._sanitize()
        return cfg

    def save(self) -> None:
        self._sanitize()
        tmp = self.path() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(asdict(self), fh, indent=2, ensure_ascii=False)
        os.replace(tmp, self.path())

    def _sanitize(self) -> None:
        try:
            self.refresh_seconds = max(10, int(self.refresh_seconds))
            self.opacity = min(1.0, max(0.3, float(self.opacity)))
            self.warn_percent = float(self.warn_percent)
            self.crit_percent = max(self.warn_percent, float(self.crit_percent))
            self.retention_days = max(1, int(self.retention_days))
        except (TypeError, ValueError):
            d = Config()
            self.refresh_seconds, self.opacity = d.refresh_seconds, d.opacity
            self.warn_percent, self.crit_percent = d.warn_percent, d.crit_percent
            self.retention_days = d.retention_days
        if not isinstance(self.claude_code_dirs, list):
            self.claude_code_dirs = []
