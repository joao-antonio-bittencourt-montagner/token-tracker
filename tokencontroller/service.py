"""Junta as duas fontes num único 'snapshot' que a interface e o terminal consomem."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Optional

from .code_logs import CodeLogScanner, CodeUsage
from .config import Config
from .paths import claude_code_roots, desktop_usage_file
from .plan_usage import PlanStatus, PlanUsageReader


@dataclass
class Snapshot:
    plan: PlanStatus
    code: CodeUsage
    taken_at: float


class UsageService:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.plan_reader = PlanUsageReader(desktop_usage_file(cfg.desktop_file))
        self.scanner = CodeLogScanner(claude_code_roots(cfg.claude_code_dirs), cfg.retention_days)

    def apply_config(self, cfg: Config) -> None:
        self.cfg = cfg
        path = desktop_usage_file(cfg.desktop_file)
        if path != self.plan_reader.path:
            self.plan_reader = PlanUsageReader(path)
        self.scanner.retention_s = cfg.retention_days * 86400
        self.scanner.set_roots(claude_code_roots(cfg.claude_code_dirs))

    def snapshot(self, now: Optional[float] = None) -> Snapshot:
        now = now if now is not None else time.time()
        # reprocura as pastas do Claude Code (pode ter sido instalado depois)
        self.scanner.set_roots(claude_code_roots(self.cfg.claude_code_dirs))
        plan = self.plan_reader.read(self.cfg.org, now_ms=int(now * 1000))
        code = self.scanner.scan(now)
        return Snapshot(plan=plan, code=code, taken_at=now)
