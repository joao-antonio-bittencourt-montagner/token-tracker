"""Leitura do histórico de uso do plano gravado pelo Claude Desktop.

O Claude Desktop (Windows/macOS) grava, enquanto está aberto, amostras do uso do plano em
    %APPDATA%\\Claude\\plan-usage-history.json            (Windows)
    ~/Library/Application Support/Claude/plan-usage-history.json   (macOS)

Formato (versão 2):
    {"version": 2,
     "samples": [{"t": <epoch ms>, "org": "<uuid>", "u": {"fh": <0-100>, "sd": <0-100>}}, ...]}

    fh = "five hour"  -> % usado da janela móvel de 5 horas
    sd = "seven day"  -> % usado do limite semanal

O arquivo NÃO traz o horário de reset. Ele é ESTIMADO aqui olhando quando o percentual
voltou a subir a partir de zero (ou caiu bruscamente). Por isso a interface mostra "≈".

Este módulo só lê o arquivo. Nunca escreve nele.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

FIVE_HOURS_MS = 5 * 3600 * 1000
WEEK_MS = 7 * 24 * 3600 * 1000
HOUR_MS = 3600 * 1000


@dataclass
class Sample:
    t: int          # epoch ms
    org: str
    fh: float       # % janela 5h
    sd: float       # % semanal


@dataclass
class Gauge:
    """Estado atual de um limite."""
    value: float = 0.0                  # % usado
    reset_at: Optional[int] = None      # epoch ms (estimado)
    reset_exact: bool = False           # True quando o início da janela foi visto com clareza
    burn_per_hour: float = 0.0          # quantos % por hora está consumindo agora
    eta_ms: Optional[int] = None        # tempo até chegar em 100% nesse ritmo (contado da leitura)
    full_at: Optional[int] = None       # epoch ms em que chega a 100% nesse ritmo (leitura + eta_ms)
    pace: Optional[float] = None        # (semanal) % usado - % "ideal" para este ponto da semana
    already_reset: bool = False         # a janela estimada já passou -> provavelmente zerou
    window_ms: Optional[int] = None     # duração da janela (5h / 7 dias), para a marca "agora"

    @property
    def remaining(self) -> float:
        return max(0.0, 100.0 - self.value)

    def project(self, burn_per_hour: float, read_at_ms: int) -> None:
        """Calcula a previsão de 100% a partir de uma leitura feita em `read_at_ms`."""
        self.burn_per_hour = burn_per_hour
        if burn_per_hour > 0.05 and self.value < 100:
            self.eta_ms = int(self.remaining / burn_per_hour * HOUR_MS)
            self.full_at = read_at_ms + self.eta_ms

    def eta_in_ms(self, now_ms: Optional[int] = None) -> Optional[int]:
        """Quanto falta, a partir de agora, para chegar a 100% nesse ritmo (anda junto com o relógio)."""
        if self.full_at is None:
            return None
        now_ms = now_ms if now_ms is not None else int(time.time() * 1000)
        return max(0, self.full_at - now_ms)

    def elapsed_ms(self, now_ms: Optional[int] = None) -> Optional[int]:
        """Quanto da janela já passou (ex.: 1h 06min de 5h). None se não dá para saber."""
        if self.reset_at is None or not self.window_ms or self.already_reset:
            return None
        now_ms = now_ms if now_ms is not None else int(time.time() * 1000)
        return max(0, min(self.window_ms, self.window_ms - (self.reset_at - now_ms)))

    def elapsed_pct(self, now_ms: Optional[int] = None) -> Optional[float]:
        """Posição de "agora" na janela, em % (onde fica a marca no anel)."""
        e = self.elapsed_ms(now_ms)
        return None if e is None else 100.0 * e / self.window_ms

    def reset_in_ms(self, now_ms: Optional[int] = None) -> Optional[int]:
        if self.reset_at is None:
            return None
        now_ms = now_ms if now_ms is not None else int(time.time() * 1000)
        return max(0, self.reset_at - now_ms)


@dataclass
class PlanStatus:
    ok: bool = False
    error: str = ""
    path: str = ""
    org: str = ""
    orgs: List[str] = field(default_factory=list)
    updated_at: Optional[int] = None    # epoch ms da última amostra
    samples: int = 0
    five_hour: Gauge = field(default_factory=Gauge)
    weekly: Gauge = field(default_factory=Gauge)
    source: str = "local"               # "servidor" (exato) | "local" (arquivo do Desktop)
    api_error: str = ""                 # problema na consulta ao servidor (se houver)
    products: list = field(default_factory=list)     # uso da semana por produto (servidor)
    extra_rows: list = field(default_factory=list)   # outros limites (rótulo, %, reset_ms)
    credits: list = field(default_factory=list)      # créditos em US$ que cobrem uso (servidor)

    def age_seconds(self, now_ms: Optional[int] = None) -> Optional[float]:
        if self.updated_at is None:
            return None
        now_ms = now_ms if now_ms is not None else int(time.time() * 1000)
        return max(0.0, (now_ms - self.updated_at) / 1000.0)

    def is_stale(self, now_ms: Optional[int] = None) -> bool:
        """Sem amostra nova há mais de 15 min (o Desktop provavelmente está fechado)."""
        age = self.age_seconds(now_ms)
        return age is None or age > 15 * 60


class PlanUsageReader:
    """Lê o arquivo do Claude Desktop. Só reprocessa quando o arquivo muda."""

    def __init__(self, path: str):
        self.path = path
        self._stamp: Optional[Tuple[float, int]] = None
        self._samples: List[Sample] = []
        self._orgs: List[str] = []
        self._error = ""

    # ------------------------------------------------------------------ leitura
    def _load(self) -> None:
        try:
            st = os.stat(self.path)
        except OSError:
            import sys

            self._samples, self._orgs, self._stamp = [], [], None
            if "\\WindowsApps\\" in sys.executable:
                self._error = ("Você está usando o Python da Microsoft Store, que não enxerga a pasta "
                               "do Claude Desktop. Instale o Python do python.org e recrie o atalho.")
                return
            self._error = ("Arquivo do Claude Desktop não encontrado. Deixe o Claude Desktop aberto "
                           "por alguns minutos (ou aponte o arquivo em Configurações).")
            return
        stamp = (st.st_mtime, st.st_size)
        if stamp == self._stamp:
            return
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
        except (OSError, ValueError):
            # pode estar no meio de uma gravação: mantém o último estado bom
            if not self._samples:
                self._error = "Não foi possível ler o arquivo do Claude Desktop (tentando de novo)."
            return

        samples: List[Sample] = []
        for item in (raw.get("samples") or []) if isinstance(raw, dict) else []:
            try:
                u = item.get("u") or {}
                samples.append(Sample(t=int(item["t"]), org=str(item.get("org") or ""),
                                      fh=float(u.get("fh") or 0), sd=float(u.get("sd") or 0)))
            except (KeyError, TypeError, ValueError, AttributeError):
                continue
        samples.sort(key=lambda s: s.t)

        last_seen: Dict[str, int] = {}
        for s in samples:
            last_seen[s.org] = s.t
        self._orgs = [o for o, _ in sorted(last_seen.items(), key=lambda kv: -kv[1]) if o]
        self._samples = samples
        self._stamp = stamp
        self._error = "" if samples else "O arquivo do Claude Desktop ainda não tem amostras."

    def _rows(self, org: str) -> Tuple[str, List[Sample]]:
        org = org if org in self._orgs else (self._orgs[0] if self._orgs else "")
        return org, [s for s in self._samples if not org or s.org == org]

    # ------------------------------------------------------------------ API
    def history(self, org: str = "", since_ms: Optional[int] = None) -> List[Sample]:
        self._load()
        _, rows = self._rows(org)
        if since_ms is not None:
            rows = [s for s in rows if s.t >= since_ms]
        return rows

    def read(self, org: str = "", now_ms: Optional[int] = None) -> PlanStatus:
        self._load()
        now_ms = now_ms if now_ms is not None else int(time.time() * 1000)
        st = PlanStatus(path=self.path, orgs=list(self._orgs))
        if not self._samples:
            st.error = self._error
            return st
        org, rows = self._rows(org)
        if not rows:
            st.error = "Nenhuma amostra para essa organização."
            return st

        last = rows[-1]
        st.ok, st.org, st.updated_at, st.samples = True, org, last.t, len(rows)

        fh = [(s.t, s.fh) for s in rows]
        sd = [(s.t, s.sd) for s in rows]
        st.five_hour = _gauge(fh, FIVE_HOURS_MS, now_ms, burn_windows=(HOUR_MS, 3 * HOUR_MS))
        st.weekly = _gauge(sd, WEEK_MS, now_ms, burn_windows=(6 * HOUR_MS, 24 * HOUR_MS))
        st.five_hour.window_ms, st.weekly.window_ms = FIVE_HOURS_MS, WEEK_MS

        w = st.weekly
        if w.reset_at is not None and not w.already_reset:
            elapsed = 1.0 - (w.reset_at - now_ms) / WEEK_MS
            w.pace = w.value - max(0.0, min(1.0, elapsed)) * 100.0
        return st


# ---------------------------------------------------------------------- cálculos
def window_start(rows: List[Tuple[int, float]], span_ms: int) -> Tuple[Optional[int], bool]:
    """Acha o início da janela atual. Retorna (início_ms, exato?).

    Volta no tempo a partir da última amostra até achar:
      * um ponto em que o valor saiu de 0         -> início exato
      * uma queda maior que 5 pontos (reset)      -> início exato
      * um buraco maior que a própria janela      -> início incerto
    """
    if not rows or rows[-1][1] <= 0:
        return None, False
    i = len(rows) - 1
    while i > 0:
        t_cur, v_cur = rows[i]
        t_prev, v_prev = rows[i - 1]
        if t_cur - t_prev > span_ms:
            return t_cur, False
        if v_prev <= 0 < v_cur:
            # só é exato se as duas amostras estão próximas (Desktop não ficou fechado no meio)
            return t_cur, (t_cur - t_prev) <= 30 * 60 * 1000
        if v_prev - v_cur > 5:
            return t_cur, True
        i -= 1
    return rows[0][0], False


def burn_rate(rows: List[Tuple[int, float]], now_ms: int, window_ms: int) -> float:
    """Consumo em %/hora dentro de `window_ms` (ignora quedas, que são resets)."""
    pts = [r for r in rows if r[0] >= now_ms - window_ms]
    if len(pts) < 2:
        return 0.0
    rise = sum(max(0.0, b[1] - a[1]) for a, b in zip(pts, pts[1:]))
    hours = (pts[-1][0] - pts[0][0]) / HOUR_MS
    return rise / hours if hours > 0 else 0.0


def _gauge(rows: List[Tuple[int, float]], span_ms: int, now_ms: int,
           burn_windows: Tuple[int, int]) -> Gauge:
    g = Gauge(value=rows[-1][1])
    start, exact = window_start(rows, span_ms)
    if start is not None:
        g.reset_at = start + span_ms
        g.reset_exact = exact
        if g.reset_at <= now_ms:
            # a janela estimada já terminou e não chegou amostra nova: muito provavelmente zerou
            g.already_reset = True
            g.value = 0.0
            g.reset_at = None
            return g
    g.project(burn_rate(rows, now_ms, burn_windows[0]) or burn_rate(rows, now_ms, burn_windows[1]),
              read_at_ms=rows[-1][0])
    return g
