"""Uso EXATO do plano, direto do servidor da Anthropic.

Usa o login que o Claude Code JÁ TEM nesta máquina:
    ~/.claude/.credentials.json  ->  {"claudeAiOauth": {"accessToken": ..., "expiresAt": <ms>}}
e consulta
    GET https://api.anthropic.com/api/oauth/usage
que é o mesmo endpoint que o comando /usage do Claude Code e a tela Configurações > Uso usam.

Regras deste módulo:
  * o token é só LIDO do arquivo do Claude Code; nunca é copiado, salvo, logado ou renovado aqui
    (quando vence, basta abrir o Claude Code que ele mesmo renova);
  * a única conexão de rede do programa inteiro é esta, e só para api.anthropic.com;
  * o endpoint NÃO é documentado: se mudar, o painel cai para o modo local e avisa.
"""

from __future__ import annotations

import json
import os
import ssl
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional, Tuple

from .. import __version__
from ..core import log

_log = log.get(__name__)

USAGE_URL = "https://api.anthropic.com/api/oauth/usage"
DEFAULT_UA = f"TokenController/{__version__} (monitor local; +github)"


@dataclass
class ProductShare:
    key: str
    label: str
    percent: float


@dataclass
class ApiResult:
    ok: bool = False
    error: str = ""
    fetched_at: Optional[float] = None          # epoch s
    five_pct: Optional[float] = None
    five_reset_ms: Optional[int] = None
    week_pct: Optional[float] = None
    week_reset_ms: Optional[int] = None
    extra_rows: List[Tuple[str, float, Optional[int]]] = field(default_factory=list)  # (rótulo, %, reset)
    products: List[ProductShare] = field(default_factory=list)


def credentials_paths(roots: List[str]) -> List[str]:
    paths = [os.path.join(r, ".credentials.json") for r in roots]
    paths.append(os.path.join(os.path.expanduser("~"), ".claude", ".credentials.json"))
    return list(dict.fromkeys(paths))


def read_token(roots: List[str]) -> Tuple[Optional[str], Optional[int], str]:
    """(access_token, expires_at_ms, erro). Lê o arquivo de credenciais do Claude Code."""
    for p in credentials_paths(roots):
        try:
            with open(p, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
        except OSError:
            continue
        except ValueError:
            return None, None, f"Arquivo de credenciais ilegível: {p}"
        oauth = raw.get("claudeAiOauth") if isinstance(raw, dict) else None
        if isinstance(oauth, dict) and oauth.get("accessToken"):
            exp = oauth.get("expiresAt")
            return str(oauth["accessToken"]), int(exp) if isinstance(exp, (int, float)) else None, ""
    return None, None, ("Login do Claude Code não encontrado (~/.claude/.credentials.json). "
                        "Faça login no Claude Code uma vez.")


def _iso_ms(value) -> Optional[int]:
    if isinstance(value, (int, float)):
        return int(value * 1000) if value < 1e11 else int(value)
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return int(datetime.fromisoformat(value.strip().replace("Z", "+00:00")).timestamp() * 1000)
    except ValueError:
        return None


def parse_usage(raw: dict) -> ApiResult:
    """Aceita os dois formatos conhecidos da resposta:
      * novo:   {"limits": [{"kind": "five_hour"|"seven_day"|..., "group": ..., "percent": 57,
                             "resets_at": "...", "scope": {"model": {...}}}, ...]}
      * antigo: {"five_hour": {"utilization": 57, "resets_at": "..."}, "seven_day": {...}, ...}
    """
    r = ApiResult(ok=True)
    limits = raw.get("limits") if isinstance(raw, dict) else None
    if isinstance(limits, list):
        for lim in limits:
            if not isinstance(lim, dict) or not isinstance(lim.get("percent"), (int, float)):
                continue
            kind, group = str(lim.get("kind", "")), str(lim.get("group", ""))
            pct, reset = float(lim["percent"]), _iso_ms(lim.get("resets_at"))
            scope = lim.get("scope") if isinstance(lim.get("scope"), dict) else {}
            model = scope.get("model") if isinstance(scope.get("model"), dict) else None
            surface = scope.get("surface")
            if (kind == "five_hour" or group == "session") and not model and r.five_pct is None:
                r.five_pct, r.five_reset_ms = pct, reset
            elif (kind == "seven_day" or group in ("weekly_all", "weekly")) and not model and not surface \
                    and r.week_pct is None:
                r.week_pct, r.week_reset_ms = pct, reset
            else:
                name = (model or {}).get("display_name") or (surface if isinstance(surface, str) else "") or kind
                r.extra_rows.append((f"{name} ({'5h' if 'five' in kind or group == 'session' else 'semana'})",
                                     pct, reset))
    if isinstance(raw, dict):
        for key, attr in (("five_hour", "five"), ("seven_day", "week")):
            win = raw.get(key)
            if getattr(r, attr + "_pct") is None and isinstance(win, dict) \
                    and isinstance(win.get("utilization"), (int, float)):
                setattr(r, attr + "_pct", float(win["utilization"]))
                setattr(r, attr + "_reset_ms", _iso_ms(win.get("resets_at")))
        for key, label in (("seven_day_opus", "Opus (semana)"), ("seven_day_sonnet", "Sonnet (semana)")):
            win = raw.get(key)
            if isinstance(win, dict) and isinstance(win.get("utilization"), (int, float)) \
                    and not any(x[0] == label for x in r.extra_rows):
                r.extra_rows.append((label, float(win["utilization"]), _iso_ms(win.get("resets_at"))))
        block = raw.get("seven_day_breakdown")
        rows = block.get("rows") if isinstance(block, dict) else None
        for row in rows if isinstance(rows, list) else []:
            if isinstance(row, dict) and isinstance(row.get("percent"), (int, float)):
                r.products.append(ProductShare(str(row.get("key") or ""),
                                               str(row.get("display_name") or row.get("key") or "?"),
                                               float(row["percent"])))
    if r.five_pct is None and r.week_pct is None:
        r.ok = False
        r.error = "Resposta do servidor num formato desconhecido (o endpoint pode ter mudado)."
    return r


class ApiUsageClient:
    """Faz no máximo uma consulta a cada `interval` segundos e respeita o 429 do servidor."""

    CACHE_MAX_AGE = 24 * 3600          # leitura guardada mais velha que isso não é usada

    def __init__(self, interval: int = 120, user_agent: str = DEFAULT_UA, url: str = USAGE_URL,
                 cache_path: Optional[str] = None):
        self.interval = max(60, int(interval))
        self.user_agent = user_agent or DEFAULT_UA
        self.url = url
        self.cache_path = cache_path
        self.last: Optional[ApiResult] = self._load_cache()
        self._next_at = 0.0
        self._backoff = 0.0
        self._logged_error = ""             # último erro já registrado no log
        if self.last is not None:
            # leitura guardada ainda recente (programa reaberto): não consulta antes do intervalo,
            # senão toda reabertura logo depois de uma consulta leva 429
            self._next_at = (self.last.fetched_at or 0) + self.interval

    # Última resposta boa do servidor guardada em disco (só os números de uso, nunca o token).
    # Assim, se o programa abre e o servidor responde 429/erro, o painel mostra a última leitura
    # EXATA (com a idade dela) em vez de cair no arquivo estimado do Claude Desktop.
    def _load_cache(self) -> Optional[ApiResult]:
        if not self.cache_path:
            return None
        try:
            with open(self.cache_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            fetched = float(data["fetched_at"])
            if time.time() - fetched > self.CACHE_MAX_AGE:
                return None
            res = parse_usage(data["raw"])
        except (OSError, ValueError, KeyError, TypeError):
            return None
        if not res.ok:
            return None
        res.fetched_at = fetched
        return res

    def _save_cache(self, raw: dict, now: float) -> None:
        if not self.cache_path:
            return
        try:
            tmp = self.cache_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump({"fetched_at": now, "raw": raw}, fh)
            os.replace(tmp, self.cache_path)
        except OSError:
            pass

    def due(self, now: float) -> bool:
        return now >= self._next_at

    def force(self) -> None:
        # "Atualizar agora" não fura a espera pedida pelo servidor (429) - insistir só prolonga o bloqueio.
        if not self._backoff:
            self._next_at = 0.0

    def _adopt_shared(self) -> bool:
        """Usa a leitura que outro processo (painel, `report`...) gravou no cache, se for mais nova."""
        cached = self._load_cache()
        if cached is None:
            return False
        if self.last is not None and self.last.ok and (self.last.fetched_at or 0) >= (cached.fetched_at or 0):
            return False
        self.last = cached
        _log.debug("Usando leitura de outro processo (de %s)", datetime.fromtimestamp(cached.fetched_at or 0))
        return True

    def fetch(self, roots: List[str], now: Optional[float] = None) -> ApiResult:
        now = now if now is not None else time.time()
        # Todos usam o mesmo login e o servidor só aceita ~1 consulta a cada 2 min: se outro processo
        # acabou de consultar, aproveita a leitura dele em vez de gastar outra (e levar 429).
        if self._adopt_shared() and now - (self.last.fetched_at or 0) < self.interval:
            self._next_at = max(self._next_at, (self.last.fetched_at or now) + self.interval)
        if not self.due(now) and self.last is not None:
            return self.last
        token, exp, err = read_token(roots)
        if token is None:
            res = ApiResult(error=err)
        elif exp is not None and exp < now * 1000:
            res = ApiResult(error="O login do Claude Code venceu. Abra o Claude Code (ele renova sozinho).")
        else:
            res = self._get(token, now)
        if res.ok:
            self._backoff = 0.0
            self._next_at = now + self.interval
        else:
            self._next_at = now + max(self.interval, self._backoff or 0)
        self._log_result(res)
        if res.ok or self.last is None or not self.last.ok:
            self.last = res
        else:
            # erro passageiro: mantém o último valor bom, mas registra o erro
            self.last.error = res.error
        return res

    def _log_result(self, res: ApiResult) -> None:
        """Registra só mudanças (erro novo / servidor voltou), para uma queda longa não encher o log."""
        prev = self._logged_error
        if res.ok:
            if prev:
                _log.info("Servidor voltou a responder (sessão %.0f%%, semana %.0f%%)",
                          res.five_pct or 0, res.week_pct or 0)
            else:
                _log.debug("Leitura ok: sessão %.0f%%, semana %.0f%%", res.five_pct or 0, res.week_pct or 0)
            self._logged_error = ""
        elif res.error != prev:
            _log.warning("Consulta ao servidor falhou: %s", res.error)
            self._logged_error = res.error

    def _get(self, token: str, now: float) -> ApiResult:
        req = urllib.request.Request(self.url, method="GET", headers={
            "Authorization": f"Bearer {token}",
            "anthropic-beta": "oauth-2025-04-20",
            "anthropic-version": "2023-06-01",
            "Accept": "application/json",
            "User-Agent": self.user_agent,
        })
        try:
            with urllib.request.urlopen(req, timeout=15, context=ssl.create_default_context()) as resp:
                raw = json.loads(resp.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")[:300]
            if e.code == 401:
                msg = "Servidor recusou o login (401). Abra o Claude Code para renovar."
            elif e.code == 429:
                try:
                    wait = float(e.headers.get("Retry-After", ""))
                except (TypeError, ValueError):
                    wait = 0.0
                self._backoff = min(900.0, max(wait, (self._backoff or self.interval) * 2))
                msg = f"Servidor pediu para esperar (429). Nova tentativa em {int(self._backoff)}s."
            elif e.code == 403 and ("<html" in body.lower() or "cloudflare" in body.lower()):
                msg = ("Servidor bloqueou a consulta (403, Cloudflare). Pode ser o User-Agent; "
                       "veja 'api_user_agent' no README.")
            else:
                msg = f"Servidor respondeu HTTP {e.code}: {body[:120]}"
            return ApiResult(error=msg)
        except urllib.error.URLError as e:
            return ApiResult(error=f"Sem conexão com api.anthropic.com ({e.reason}).")
        except (ValueError, OSError) as e:
            return ApiResult(error=f"Falha lendo a resposta do servidor: {e}")
        res = parse_usage(raw)
        res.fetched_at = now
        if res.ok:
            self._save_cache(raw, now)
        return res
