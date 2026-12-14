"""Junta as fontes num único 'snapshot' que a interface e o terminal consomem.

Prioridade para os limites do plano (5h / semana):
  1. servidor da Anthropic, com o login do Claude Code   -> exato (data_source = auto | api)
  2. arquivo do Claude Desktop                            -> estimado (reserva)
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from typing import List, Optional

from .sources.api import ApiResult, ApiUsageClient, DEFAULT_UA, credentials_paths
from .sources.code_logs import CodeLogScanner, CodeUsage
from .sources.codex_logs import CodexLogScanner, CodexUsage
from .core.config import Config
from .core.paths import app_dir, claude_code_roots, codex_session_dirs, desktop_usage_file
from .sources.desktop import (HOUR_MS, WEEK_MS, Gauge, PlanStatus, PlanUsageReader, Sample, burn_rate)

KEEP_HISTORY_MS = 35 * 86400 * 1000


@dataclass
class Snapshot:
    plan: PlanStatus
    code: CodeUsage
    taken_at: float
    codex: Optional[CodexUsage] = None   # None = Codex não está entre as IAs exibidas
    show_claude: bool = True             # False = Claude não exibido (e sem consulta ao servidor)


AIS = (("claude", "Claude"), ("codex", "Codex"))     # IAs que o painel sabe mostrar, nesta ordem


def claude_present(cfg: Config) -> bool:
    """Há sinal do Claude nesta máquina? (Claude Code, login dele ou arquivo do Claude Desktop)"""
    roots = claude_code_roots(cfg.claude_code_dirs)
    if roots or any(os.path.exists(p) for p in credentials_paths(roots)):
        return True
    return os.path.exists(desktop_usage_file(cfg.desktop_file))


def selected_ais(cfg: Config) -> List[str]:
    """IAs exibidas. Sem escolha salva: a primeira instalada (Claude, senão Codex)."""
    if cfg.ais:
        return [k for k, _ in AIS if k in cfg.ais]
    if claude_present(cfg):
        return ["claude"]
    return ["codex"] if codex_session_dirs() else ["claude"]


class ApiHistory:
    """Guarda as leituras do servidor em %APPDATA%/Tokanner/history.json
    (mesmo formato do arquivo do Desktop), para os gráficos e o cálculo de consumo/hora."""

    def __init__(self, path: Optional[str] = None):
        self.path = path or os.path.join(app_dir(), "history.json")
        self.reader = PlanUsageReader(self.path)

    def add(self, t_ms: int, fh: float, sd: float) -> None:
        try:
            with open(self.path, "r", encoding="utf-8") as fh_:
                raw = json.load(fh_)
            samples = raw.get("samples", []) if isinstance(raw, dict) else []
        except (OSError, ValueError):
            samples = []
        samples = [x for x in samples if isinstance(x, dict) and x.get("t", 0) >= t_ms - KEEP_HISTORY_MS]
        if any(x.get("t") == t_ms for x in samples):
            return                      # mesma leitura já gravada (por outro processo ou antes de reabrir)
        samples.append({"t": t_ms, "org": "servidor", "u": {"fh": fh, "sd": sd}})
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as out:
            json.dump({"version": 2, "samples": samples}, out, separators=(",", ":"))
        os.replace(tmp, self.path)

    def rows(self, since_ms: Optional[int] = None) -> List[Sample]:
        return self.reader.history("servidor", since_ms)


class UsageService:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.plan_reader = PlanUsageReader(desktop_usage_file(cfg.desktop_file))
        self.scanner = CodeLogScanner(claude_code_roots(cfg.claude_code_dirs), cfg.retention_days)
        self.api = ApiUsageClient(cfg.api_interval_seconds, cfg.api_user_agent or DEFAULT_UA,
                                  cache_path=os.path.join(app_dir(), "last_usage.json"))
        self.api_history = ApiHistory()
        self.codex = CodexLogScanner(codex_session_dirs(), cfg.retention_days)
        self._last_saved_fetch: Optional[float] = None
        self.last_source = "local"

    def apply_config(self, cfg: Config) -> None:
        self.cfg = cfg
        path = desktop_usage_file(cfg.desktop_file)
        if path != self.plan_reader.path:
            self.plan_reader = PlanUsageReader(path)
        self.scanner.retention_s = cfg.retention_days * 86400
        self.scanner.set_roots(claude_code_roots(cfg.claude_code_dirs))
        self.codex.retention_s = cfg.retention_days * 86400
        self.api.interval = max(60, int(cfg.api_interval_seconds))
        self.api.user_agent = cfg.api_user_agent or DEFAULT_UA
        self.api.force()

    def force_refresh(self) -> None:
        self.api.force()

    # ------------------------------------------------------------------
    def snapshot(self, now: Optional[float] = None) -> Snapshot:
        now = now if now is not None else time.time()
        ais = selected_ais(self.cfg)
        codex = None
        if "codex" in ais:
            self.codex.set_roots(codex_session_dirs())
            codex = self.codex.scan(now)
        if "claude" not in ais:
            # Claude não exibido (ex.: quem só usa o ChatGPT): nada de rede nem de leitura
            plan = PlanStatus(error="Claude não exibido", source="local")
            return Snapshot(plan=plan, code=CodeUsage(), taken_at=now, codex=codex, show_claude=False)
        roots = claude_code_roots(self.cfg.claude_code_dirs)
        self.scanner.set_roots(roots)
        path = desktop_usage_file(self.cfg.desktop_file)
        if path != self.plan_reader.path:
            self.plan_reader = PlanUsageReader(path)

        local = self.plan_reader.read(self.cfg.org, now_ms=int(now * 1000))
        plan = local
        if self.cfg.data_source in ("auto", "api"):
            self.api.fetch(roots, now)
            res = self.api.last
            if res is not None and res.ok:
                plan = self._from_api(res, now)
            else:
                err = res.error if res is not None else "sem resposta"
                if self.cfg.data_source == "api":
                    plan = PlanStatus(error=f"Servidor: {err}", source="servidor")
                else:
                    plan.api_error = err
        self.last_source = plan.source
        code = self.scanner.scan(now)
        return Snapshot(plan=plan, code=code, taken_at=now, codex=codex)

    def _from_api(self, res: ApiResult, now: float) -> PlanStatus:
        now_ms = int(now * 1000)
        fetched_ms = int((res.fetched_at or now) * 1000)
        five = res.five_pct or 0.0
        week = res.week_pct or 0.0
        if res.fetched_at is not None and res.fetched_at != self._last_saved_fetch:
            self._last_saved_fetch = res.fetched_at
            try:
                self.api_history.add(fetched_ms, five, week)
            except OSError:
                pass
        hist = self.api_history.rows(now_ms - 2 * 86400 * 1000)
        fh_rows = [(x.t, x.fh) for x in hist]
        sd_rows = [(x.t, x.sd) for x in hist]

        def gauge(value, reset_ms, rows, windows) -> Gauge:
            g = Gauge(value=value, reset_at=reset_ms, reset_exact=reset_ms is not None)
            if reset_ms is not None and reset_ms <= now_ms:
                g.already_reset, g.value, g.reset_at = True, 0.0, None
                return g
            # só considera amostras desta janela (depois do último reset)
            g.project(burn_rate(rows, now_ms, windows[0]) or burn_rate(rows, now_ms, windows[1]),
                      read_at_ms=fetched_ms)
            return g

        st = PlanStatus(ok=True, source="servidor", org="servidor", orgs=["servidor"],
                        updated_at=fetched_ms, samples=len(hist), path="api.anthropic.com/api/oauth/usage")
        st.five_hour = gauge(five, res.five_reset_ms, fh_rows, (HOUR_MS, 3 * HOUR_MS))
        st.weekly = gauge(week, res.week_reset_ms, sd_rows, (6 * HOUR_MS, 24 * HOUR_MS))
        st.five_hour.window_ms, st.weekly.window_ms = 5 * HOUR_MS, WEEK_MS
        w = st.weekly
        if w.reset_at is not None:
            elapsed = 1.0 - (w.reset_at - now_ms) / WEEK_MS
            w.pace = w.value - max(0.0, min(1.0, elapsed)) * 100.0
        st.products = list(res.products)
        st.extra_rows = list(res.extra_rows)
        st.credits = list(res.credits)
        st.api_error = res.error            # erro passageiro mantendo o último valor bom
        return st

    def history(self, since_ms: int) -> List[Sample]:
        if self.last_source == "servidor":
            return self.api_history.rows(since_ms)
        return self.plan_reader.history(self.cfg.org, since_ms)
