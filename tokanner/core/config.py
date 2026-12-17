"""Configuração em JSON simples, editável à mão.

Fica em <pasta de dados do usuário>/Tokanner/config.json.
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
    compact: bool = False                # painel no modo compacto
    scale: float = 1.0                   # tamanho do painel (arraste as bordas ou Ctrl+roda do mouse)
    x: Optional[int] = None              # posição salva do painel
    y: Optional[int] = None
    desktop_file: str = ""               # caminho alternativo do plan-usage-history.json
    claude_code_dirs: List[str] = field(default_factory=list)  # pastas extras do Claude Code
    retention_days: int = 31             # quantos dias de logs do Claude Code manter em memória
    org: str = ""                        # organização (se você tiver mais de uma conta no Desktop)
    data_source: str = "auto"            # auto = servidor (exato) com reserva local | api | local
    api_interval_seconds: int = 120      # consulta ao servidor no máximo a cada N s (mín. 60)
    api_user_agent: str = ""             # vazio = "Tokanner/..." (honesto)
    ais: List[str] = field(default_factory=list)   # IAs no painel ("claude", "codex", "antigravity"); vazio = 1ª instalada
    antigravity_cli: str = ""            # caminho opcional do executável `agy` (vazio = automático)
    antigravity_dirs: List[str] = field(default_factory=list)  # pastas extras de conversas do Antigravity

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
            self.scale = min(2.0, max(0.75, float(self.scale)))
            self.warn_percent = float(self.warn_percent)
            self.crit_percent = max(self.warn_percent, float(self.crit_percent))
            self.retention_days = max(1, int(self.retention_days))
            self.api_interval_seconds = max(60, int(self.api_interval_seconds))
        except (TypeError, ValueError):
            d = Config()
            self.refresh_seconds, self.opacity, self.scale = d.refresh_seconds, d.opacity, d.scale
            self.warn_percent, self.crit_percent = d.warn_percent, d.crit_percent
            self.retention_days = d.retention_days
        if self.data_source not in ("auto", "api", "local"):
            self.data_source = "auto"
        if not isinstance(self.ais, list):
            self.ais = []
        self.ais = [a for a in dict.fromkeys(self.ais) if a in ("claude", "codex", "antigravity")]
        if not isinstance(self.claude_code_dirs, list):
            self.claude_code_dirs = []
        if not isinstance(self.antigravity_dirs, list):
            self.antigravity_dirs = []
