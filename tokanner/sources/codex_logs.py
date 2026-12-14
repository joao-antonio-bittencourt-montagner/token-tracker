"""Uso do Codex (OpenAI) a partir dos arquivos locais - o "Claude Code" da assinatura do ChatGPT.

O Codex (CLI, extensão de IDE e app) grava cada sessão em
    ~/.codex/sessions/AAAA/MM/DD/rollout-<data>-<id>.jsonl      (ou $CODEX_HOME/sessions)
Depois de cada resposta vem uma linha assim (só números, sem texto):

    {"timestamp": "2026-10-06T21:37:25.191Z", "type": "event_msg",
     "payload": {"type": "token_count",
                 "info": {"total_token_usage": {...}, "last_token_usage":
                          {"input_tokens": 48869, "cached_input_tokens": 41344,
                           "output_tokens": 825, "reasoning_output_tokens": 196, "total_tokens": 49694}},
                 "rate_limits": {"primary": {"used_percent": 10.0, "window_minutes": 300, "resets_at": 1793914525},
                                 "secondary": {"used_percent": 3.0, "window_minutes": 10080, "resets_at": ...},
                                 "plan_type": "plus"}}}

* `rate_limits` são os limites do plano do ChatGPT para o Codex, como o servidor informou na última
  resposta. Plano pago: janela de 5h (primary) + semanal (secondary). Plano grátis: uma janela de 30 dias.
  Só atualizam quando o Codex é usado - não há consulta de rede aqui.
* Tokens: `input_tokens` JÁ INCLUI os de cache (`cached_input_tokens`); `output_tokens` já inclui o
  raciocínio. Guardamos entrada sem cache, cache lido e saída, para somar igual ao Claude Code.
* O TEXTO das mensagens é ignorado - só são lidos os eventos de contagem e o modelo/pasta da sessão.
* O ChatGPT do site/app não grava nada local: só o uso do Codex aparece aqui.
"""

from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Tuple

from .code_logs import CodeLogScanner, CodeUsage, Entry, parse_timestamp


@dataclass
class CodexWindow:
    label: str                       # "5h", "semana", "30 dias"...
    percent: float
    window_minutes: Optional[int]
    resets_at: Optional[float]       # epoch s
    already_reset: bool = False      # a janela acabou depois da última leitura: o uso voltou a zero

    def reset_in_s(self, now: float) -> Optional[float]:
        return None if self.resets_at is None else max(0.0, self.resets_at - now)


@dataclass
class CodexLimits:
    windows: List[CodexWindow] = field(default_factory=list)
    plan: str = ""                   # "free", "plus", "pro", "team"...
    read_at: Optional[float] = None  # quando o Codex recebeu esses números (epoch s)
    reached: str = ""                # tipo do limite atingido, se o servidor avisou

    def age_s(self, now: float) -> Optional[float]:
        return None if self.read_at is None else max(0.0, now - self.read_at)


@dataclass
class CodexUsage(CodeUsage):
    limits: Optional[CodexLimits] = None


def window_label(minutes: Optional[int]) -> str:
    if not minutes:
        return "limite"
    if minutes % 1440 == 0:
        days = minutes // 1440
        return "semana" if days == 7 else ("1 dia" if days == 1 else f"{days} dias")
    if minutes % 60 == 0:
        return f"{minutes // 60}h"
    return f"{minutes} min"


def parse_limits(rl: dict, event_ts: float, now: float) -> Optional[CodexLimits]:
    """`rate_limits` de um evento -> CodexLimits. Aceita `resets_at` (epoch) e o antigo `resets_in_seconds`."""
    if not isinstance(rl, dict):
        return None
    out = CodexLimits(plan=str(rl.get("plan_type") or ""), read_at=event_ts,
                      reached=str(rl.get("rate_limit_reached_type") or ""))
    for key in ("primary", "secondary"):
        w = rl.get(key)
        if not isinstance(w, dict):
            continue
        try:
            pct = float(w.get("used_percent") or 0.0)
        except (TypeError, ValueError):
            continue
        minutes = w.get("window_minutes")
        minutes = int(minutes) if isinstance(minutes, (int, float)) and minutes > 0 else None
        reset = w.get("resets_at")
        if isinstance(reset, (int, float)) and reset > 0:
            reset = float(reset) / (1000.0 if reset > 1e11 else 1.0)
        elif isinstance(w.get("resets_in_seconds"), (int, float)):
            reset = event_ts + float(w["resets_in_seconds"])
        else:
            reset = None
        win = CodexWindow(window_minutes=minutes, label=window_label(minutes),
                          percent=max(0.0, min(100.0, pct)), resets_at=reset)
        if reset is not None and reset <= now:
            win.already_reset, win.percent, win.resets_at = True, 0.0, None
        out.windows.append(win)
    return out if out.windows else None


def _count(d: dict, name: str) -> int:
    try:
        return max(0, int(d.get(name) or 0))
    except (TypeError, ValueError):
        return 0


def _project(cwd) -> str:
    return re.split(r"[\\/]", str(cwd).rstrip("\\/"))[-1] if cwd else ""


class CodexLogScanner(CodeLogScanner):
    """Varre ~/.codex/sessions de forma incremental (mesma mecânica do Claude Code)."""

    def __init__(self, session_dirs: List[str], retention_days: int = 31):
        super().__init__(session_dirs, retention_days)
        self._ctx: Dict[str, dict] = {}                     # por arquivo: id da sessão, modelo, projeto
        self._limits_raw: Optional[Tuple[float, dict]] = None   # (horário, rate_limits) mais recente

    def set_roots(self, roots: List[str]) -> None:
        with self._lock:
            changed = roots != self.roots
        super().set_roots(roots)
        if changed:
            self._ctx.clear()
            self._limits_raw = None

    def _iter_files(self) -> Iterable[Tuple[str, str]]:
        for root in self.roots:
            for dirpath, _dirs, names in os.walk(root):
                for name in names:
                    if name.endswith(".jsonl"):
                        yield os.path.join(dirpath, name), ""

    def _parse(self, line: bytes, path: str, hint: str) -> Optional[Tuple[str, Entry]]:
        # filtro barato antes do json.loads: as linhas de texto (mensagens) são a maioria e são ignoradas
        if (b'"token_count"' not in line and b'"session_meta"' not in line
                and b'"turn_context"' not in line):
            return None
        try:
            obj = json.loads(line)
        except (ValueError, UnicodeDecodeError):
            return None
        if not isinstance(obj, dict) or not isinstance(obj.get("payload"), dict):
            return None
        kind, p = obj.get("type"), obj["payload"]
        ctx = self._ctx.setdefault(path, {"sid": path, "model": "desconhecido", "project": ""})
        if kind == "session_meta":
            ctx["sid"] = str(p.get("id") or p.get("session_id") or path)
            ctx["project"] = _project(p.get("cwd")) or ctx["project"]
            return None
        if kind == "turn_context":
            ctx["model"] = str(p.get("model") or ctx["model"])
            ctx["project"] = _project(p.get("cwd")) or ctx["project"]
            return None
        if kind != "event_msg" or p.get("type") != "token_count":
            return None
        ts = parse_timestamp(obj.get("timestamp"))
        if ts is None:
            return None
        rl = p.get("rate_limits")
        if isinstance(rl, dict) and (self._limits_raw is None or ts >= self._limits_raw[0]):
            self._limits_raw = (ts, rl)
        info = p.get("info")
        if not isinstance(info, dict) or not isinstance(info.get("last_token_usage"), dict):
            return None
        last = info["last_token_usage"]
        inp, cached, out = _count(last, "input_tokens"), _count(last, "cached_input_tokens"), _count(last, "output_tokens")
        e = Entry(ts=ts, model=ctx["model"], project=ctx["project"] or "codex",
                  input=max(0, inp - cached), output=out, cache_write=0, cache_read=min(cached, inp))
        if e.total == 0:
            return None
        total = info.get("total_token_usage")
        running = _count(total, "total_tokens") if isinstance(total, dict) else 0
        # o mesmo total acumulado repetido = mesmo evento (o Codex reenvia ao atualizar os limites)
        key = f"codex:{ctx['sid']}:{running}" if running else f"codex:{ctx['sid']}:{ts}"
        return key, e

    def scan(self, now: Optional[float] = None) -> CodexUsage:
        now = now if now is not None else time.time()
        base = super().scan(now)
        error = base.error
        if not self.roots:
            error = "Pasta do Codex não encontrada (~/.codex/sessions)."
        limits = None
        if self._limits_raw is not None:
            limits = parse_limits(self._limits_raw[1], self._limits_raw[0], now)
        self._last = CodexUsage(roots=base.roots, files=base.files, entries=base.entries,
                                scanned_at=base.scanned_at, error=error, limits=limits)
        return self._last
