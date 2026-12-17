"""Relatório em texto (terminal) ou JSON - útil para scripts e para conferir os números."""

from __future__ import annotations

import json
import time
from datetime import datetime
from typing import Dict, List

from .core import fmt
from .core.timeutil import start_of_today
from .service import Snapshot


def to_dict(s: Snapshot) -> Dict:
    now = s.taken_at
    p, c = s.plan, s.code

    def gauge(g):
        return {"percent": round(g.value, 1), "reset_in_min": (None if g.reset_at is None else
                round(g.reset_in_ms(int(now * 1000)) / 60000)),
                "reset_exact": g.reset_exact, "burn_per_hour": round(g.burn_per_hour, 2),
                "eta_min": None if g.eta_ms is None else round(g.eta_ms / 60000),
                "pace_points": None if g.pace is None else round(g.pace, 1),
                "already_reset": g.already_reset,
                "window_min": None if not g.window_ms else g.window_ms // 60000,
                "elapsed_min": None if g.elapsed_ms(int(now * 1000)) is None
                else round(g.elapsed_ms(int(now * 1000)) / 60000)}

    def tot(t):
        return {"input": t.input, "output": t.output, "cache_write": t.cache_write,
                "cache_read": t.cache_read, "total": t.total, "messages": t.messages}

    def secondary_dict(ux):
        if ux is None:
            return None
        lim = ux.limits
        return {
            "folders": ux.roots, "files": ux.files, "error": ux.error,
            "plan": lim.plan if lim else None,
            "limits_age_seconds": None if lim is None or lim.read_at is None else round(lim.age_s(now)),
            "limits": [{"window": w.label, "window_minutes": w.window_minutes, "percent": round(w.percent, 1),
                        "reset_in_min": None if w.resets_at is None else round(w.reset_in_s(now) / 60),
                        "already_reset": w.already_reset} for w in (lim.windows if lim else [])],
            "last_5h": tot(ux.totals(now - 5 * 3600)),
            "today": tot(ux.totals(start_of_today(now))),
            "last_7d": tot(ux.totals(now - 7 * 86400)),
            "by_model_7d": {m: tot(t) for m, t in ux.by_model(now - 7 * 86400)},
            "by_project_7d": {m: tot(t) for m, t in ux.by_project(now - 7 * 86400)},
        }

    return {
        "generated_at": datetime.fromtimestamp(now).isoformat(timespec="seconds"),
        "codex": secondary_dict(s.codex),
        "antigravity": secondary_dict(s.antigravity),
        "plan": {"ok": p.ok, "error": p.error, "source": p.source, "api_error": p.api_error,
                 "products": {x.label: x.percent for x in p.products}, "file": p.path, "org": p.org,
                 "credits": [{"label": x.label, "used": round(x.used, 2), "limit": x.limit,
                              "currency": x.currency, "reset_in_min": None if x.reset_ms is None
                              else max(0, round((x.reset_ms - now * 1000) / 60000))} for x in p.credits],
                 "age_seconds": p.age_seconds(int(now * 1000)), "stale": p.is_stale(int(now * 1000)),
                 "five_hour": gauge(p.five_hour) if p.ok else None,
                 "weekly": gauge(p.weekly) if p.ok else None},
        "claude_code": {
            "roots": c.roots, "files": c.files, "error": c.error,
            "last_5h": tot(c.totals(now - 5 * 3600)),
            "today": tot(c.totals(start_of_today(now))),
            "last_7d": tot(c.totals(now - 7 * 86400)),
            "by_model_7d": {m: tot(t) for m, t in c.by_model(now - 7 * 86400)},
            "by_project_7d": {m: tot(t) for m, t in c.by_project(now - 7 * 86400)},
            "by_day": {d: tot(t) for d, t in c.by_day(7, now)},
        },
    }


def to_text(s: Snapshot) -> str:
    now = s.taken_at
    p, c = s.plan, s.code
    out: List[str] = []
    out.append("=" * 60)
    out.append(f" Tokanner  -  {datetime.fromtimestamp(now):%d/%m/%Y %H:%M}")
    out.append("=" * 60)

    if s.show_claude:
        _claude_text(s, out)
    if s.codex is not None:
        _secondary_text(s.taken_at, s.codex, "Codex (ChatGPT) - arquivos locais",
                        "só mudam quando o Codex é usado",
                        "sem uso recente do Codex (aparecem depois de usá-lo)", out)
    if s.antigravity is not None:
        _secondary_text(s.taken_at, s.antigravity, "Antigravity (Gemini) - agy usage + bancos locais",
                        "via `agy usage`",
                        "sem leitura de `agy usage`", out)
    out.append("")
    return "\n".join(out)


def _secondary_text(now: float, ux, header: str, age_note: str, empty_note: str, out: List[str]) -> None:
    lim = ux.limits
    out.append(f"\n[ {header}" + (f", plano {lim.plan}" if lim and lim.plan else "") + " ]")
    if ux.error and not ux.entries:
        out.append(f"  {ux.error}")
        return
    if lim:
        for w in lim.windows:
            reset = "zerou" if w.already_reset else (
                fmt.duration(int(w.reset_in_s(now) * 1000)) if w.resets_at is not None else "?")
            out.append(f"  {w.label:<11} {_bar(w.percent)} {fmt.pct(w.percent):>4}  reseta em {reset}")
        out.append(f"  Limites lidos {fmt.age(lim.age_s(now))} ({age_note})")
    else:
        out.append(f"  Limites: {empty_note}")
    for label, since in (("Últimas 5h", now - 5 * 3600), ("Hoje      ", start_of_today(now)),
                         ("Últimos 7d", now - 7 * 86400)):
        t = ux.totals(since)
        out.append(f"  {label}: {fmt.tokens(t.total):>10} total | entrada {fmt.tokens(t.input)}"
                   f" | saída {fmt.tokens(t.output)} | cache lido {fmt.tokens(t.cache_read)} | {t.messages} respostas")
    models = ux.by_model(now - 7 * 86400)
    if models:
        out.append("  Por modelo (7d):")
        for m, t in models:
            out.append(f"    - {m:<22} {fmt.tokens(t.total):>10}  (saída {fmt.tokens(t.output)})")


def _claude_text(s: Snapshot, out: List[str]) -> None:
    now = s.taken_at
    p, c = s.plan, s.code
    out.append("\n[ Limites do plano - " + ("servidor da Anthropic, exato ]" if p.source == "servidor"
                                            else "arquivo do Claude Desktop, estimado ]"))
    if p.api_error:
        out.append(f"  ⚠ servidor: {p.api_error}")
    if not p.ok:
        out.append(f"  {p.error}")
    else:
        for label, g in (("Sessão (5h)", p.five_hour), ("Semanal    ", p.weekly)):
            bar = _bar(g.value)
            reset = "zerou" if g.already_reset else (
                ("" if g.reset_exact else "≈") + fmt.duration(g.reset_in_ms(int(now * 1000))))
            line = f"  {label} {bar} {fmt.pct(g.value):>4}  reseta em {reset}"
            now_txt = fmt.window_now(g.elapsed_ms(int(now * 1000)), g.window_ms)
            if now_txt:
                line += f"  ({now_txt})"
            if g.eta_ms is not None:
                line += f"  | 100% em ~{fmt.duration(g.eta_ms)} nesse ritmo"
            out.append(line)
        if p.weekly.pace is not None:
            sit = "acima" if p.weekly.pace > 0 else "abaixo"
            out.append(f"  Ritmo semanal: {fmt.signed_pct(p.weekly.pace)} ({sit} de um consumo uniforme)")
        if p.credits:
            out.append("  Uso coberto por créditos (não conta para os limites):")
            for x in p.credits:
                lim = f" / {fmt.money(x.limit, x.currency)}" if x.limit else ""
                out.append(f"    - {x.label}: {fmt.money(x.used, x.currency)}{lim} usados"
                           + (f"  (reseta {fmt.when(x.reset_ms)})" if x.reset_ms else ""))
        out.append(f"  Última amostra: {fmt.age(p.age_seconds(int(now * 1000)))}"
                   + ("  (Claude Desktop fechado?)" if p.is_stale(int(now * 1000)) else ""))

    out.append("\n[ Tokens do Claude Code - logs locais ]")
    if c.error and not c.entries:
        out.append(f"  {c.error}")
    else:
        for label, since in (("Últimas 5h", now - 5 * 3600), ("Hoje      ", start_of_today(now)),
                             ("Últimos 7d", now - 7 * 86400)):
            t = c.totals(since)
            out.append(f"  {label}: {fmt.tokens(t.total):>10} total | entrada {fmt.tokens(t.input)}"
                       f" | saída {fmt.tokens(t.output)} | cache +{fmt.tokens(t.cache_write)}"
                       f" / lido {fmt.tokens(t.cache_read)} | {t.messages} respostas")
        models = c.by_model(now - 7 * 86400)
        if models:
            out.append("  Por modelo (7d):")
            for m, t in models:
                out.append(f"    - {m:<22} {fmt.tokens(t.total):>10}  (saída {fmt.tokens(t.output)})")
        projects = c.by_project(now - 7 * 86400)[:8]
        if projects:
            out.append("  Por projeto (7d):")
            for m, t in projects:
                out.append(f"    - {m[:22]:<22} {fmt.tokens(t.total):>10}")


def _bar(v: float, width: int = 20) -> str:
    filled = int(round(max(0.0, min(100.0, v)) / 100 * width))
    return "[" + "#" * filled + "-" * (width - filled) + "]"


def dumps_json(s: Snapshot) -> str:
    return json.dumps(to_dict(s), indent=2, ensure_ascii=False)
