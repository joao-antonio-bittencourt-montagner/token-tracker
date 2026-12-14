"""Contagem REAL de tokens a partir dos logs locais do Claude Code.

O Claude Code grava cada conversa em  <config>/projects/<projeto>/<sessão>.jsonl .
Cada resposta do assistente vem numa linha parecida com:

    {"type": "assistant", "timestamp": "2026-11-30T13:05:00.000Z", "requestId": "req_...",
     "cwd": "C:\\\\dev\\\\meu-projeto",
     "message": {"id": "msg_...", "model": "claude-opus-5-5",
                 "usage": {"input_tokens": 12, "output_tokens": 340,
                           "cache_creation_input_tokens": 2000,
                           "cache_read_input_tokens": 45000}}}

Daqui saem só: horário, modelo, projeto e os 4 contadores de tokens.
O TEXTO das mensagens é ignorado - nunca é guardado nem exibido.

Observações:
  * Uma mesma resposta pode aparecer em mais de uma linha (streaming / sessões retomadas).
    Deduplicamos por message.id + requestId.
  * A leitura é incremental: cada arquivo continua de onde parou na passada anterior.
  * Isto cobre o Claude Code NESTA máquina. Conversas no claude.ai/app não ficam em log local.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, Iterable, List, Optional, Set, Tuple

MAX_LINE = 32 * 1024 * 1024


@dataclass(frozen=True)
class Entry:
    ts: float           # epoch s (UTC)
    model: str
    project: str
    input: int
    output: int
    cache_write: int
    cache_read: int

    @property
    def total(self) -> int:
        return self.input + self.output + self.cache_write + self.cache_read


@dataclass
class Totals:
    input: int = 0
    output: int = 0
    cache_write: int = 0
    cache_read: int = 0
    messages: int = 0

    def add(self, e: Entry) -> None:
        self.input += e.input
        self.output += e.output
        self.cache_write += e.cache_write
        self.cache_read += e.cache_read
        self.messages += 1

    @property
    def total(self) -> int:
        return self.input + self.output + self.cache_write + self.cache_read

    @property
    def fresh(self) -> int:
        """Tokens 'novos' (sem leitura de cache) - costuma ser o que mais pesa no limite."""
        return self.input + self.output + self.cache_write


@dataclass
class _FileState:
    offset: int = 0
    mtime: float = 0.0
    size: int = 0


@dataclass
class CodeUsage:
    roots: List[str] = field(default_factory=list)
    files: int = 0
    entries: List[Entry] = field(default_factory=list)
    scanned_at: Optional[float] = None
    error: str = ""

    # ---- agregações -----------------------------------------------------------
    def since(self, ts: float) -> List[Entry]:
        return [e for e in self.entries if e.ts >= ts]

    def totals(self, since_ts: float) -> Totals:
        t = Totals()
        for e in self.since(since_ts):
            t.add(e)
        return t

    def by_model(self, since_ts: float) -> List[Tuple[str, Totals]]:
        return _group(self.since(since_ts), lambda e: short_model(e.model))

    def by_project(self, since_ts: float) -> List[Tuple[str, Totals]]:
        return _group(self.since(since_ts), lambda e: e.project)

    def by_day(self, days: int, now: Optional[float] = None) -> List[Tuple[str, Totals]]:
        """Últimos `days` dias (fuso local), do mais antigo ao mais novo, incluindo dias zerados."""
        now = now if now is not None else time.time()
        today = datetime.fromtimestamp(now).date()
        keys = [(today.toordinal() - i) for i in range(days - 1, -1, -1)]
        buckets: Dict[int, Totals] = {k: Totals() for k in keys}
        for e in self.entries:
            k = datetime.fromtimestamp(e.ts).date().toordinal()
            if k in buckets:
                buckets[k].add(e)
        return [(datetime.fromordinal(k).strftime("%d/%m"), buckets[k]) for k in keys]


def _group(entries: Iterable[Entry], key) -> List[Tuple[str, Totals]]:
    acc: Dict[str, Totals] = defaultdict(Totals)
    for e in entries:
        acc[key(e)].add(e)
    return sorted(acc.items(), key=lambda kv: -kv[1].total)


def short_model(model: str) -> str:
    """'claude-opus-5-5-20261101' -> 'opus-5-5'."""
    m = (model or "desconhecido").strip()
    if m.startswith("claude-"):
        m = m[len("claude-"):]
    parts = m.split("-")
    if parts and len(parts[-1]) == 8 and parts[-1].isdigit():
        parts = parts[:-1]
    return "-".join(parts) or "desconhecido"


def parse_timestamp(value) -> Optional[float]:
    if isinstance(value, (int, float)):
        return float(value) / (1000.0 if value > 1e11 else 1.0)
    if not isinstance(value, str) or not value:
        return None
    s = value.strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


def parse_line(raw: bytes, project_hint: str) -> Optional[Tuple[str, Entry]]:
    """Converte uma linha do JSONL em (chave_de_dedup, Entry). None se não for uma resposta com uso."""
    if b'"usage"' not in raw:
        return None
    try:
        obj = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        return None
    if not isinstance(obj, dict):
        return None
    msg = obj.get("message")
    if not isinstance(msg, dict):
        return None
    usage = msg.get("usage")
    if not isinstance(usage, dict):
        return None
    if obj.get("type") not in (None, "assistant") and msg.get("role") != "assistant":
        return None
    ts = parse_timestamp(obj.get("timestamp"))
    if ts is None:
        return None

    def n(name: str) -> int:
        v = usage.get(name)
        try:
            return max(0, int(v or 0))
        except (TypeError, ValueError):
            return 0

    model = str(msg.get("model") or "desconhecido")
    if model == "<synthetic>":
        return None
    cwd = obj.get("cwd")
    project = re.split(r"[\\/]", str(cwd).rstrip("\\/"))[-1] if cwd else project_hint
    e = Entry(ts=ts, model=model, project=project or project_hint,
              input=n("input_tokens"), output=n("output_tokens"),
              cache_write=n("cache_creation_input_tokens"), cache_read=n("cache_read_input_tokens"))
    if e.total == 0:
        return None
    mid, rid = msg.get("id") or "", obj.get("requestId") or ""
    key = f"{mid}:{rid}" if (mid or rid) else f"{ts}:{model}:{e.total}"
    return key, e


class CodeLogScanner:
    """Varre os logs de forma incremental e thread-safe."""

    def __init__(self, roots: List[str], retention_days: int = 31):
        self.roots = list(roots)
        self.retention_s = retention_days * 86400
        self._files: Dict[str, _FileState] = {}
        self._entries: Dict[str, Entry] = {}
        self._seen: Set[str] = set()
        self._lock = threading.Lock()
        self._last: Optional[CodeUsage] = None

    def set_roots(self, roots: List[str]) -> None:
        with self._lock:
            if roots != self.roots:
                self.roots = list(roots)
                self._files.clear()
                self._entries.clear()
                self._seen.clear()

    def _iter_files(self) -> Iterable[Tuple[str, str]]:
        for root in self.roots:
            base = os.path.join(root, "projects")
            for dirpath, _dirs, names in os.walk(base):
                hint = os.path.basename(dirpath)
                for name in names:
                    if name.endswith(".jsonl"):
                        yield os.path.join(dirpath, name), hint

    def scan(self, now: Optional[float] = None) -> CodeUsage:
        now = now if now is not None else time.time()
        cutoff = now - self.retention_s
        with self._lock:
            files = 0
            error = ""
            try:
                for path, hint in self._iter_files():
                    files += 1
                    self._read_file(path, hint, cutoff)
            except OSError as exc:  # pasta sumiu no meio da varredura etc.
                error = f"Erro lendo logs do Claude Code: {exc}"
            # descarta o que saiu da janela de retenção
            for k in [k for k, e in self._entries.items() if e.ts < cutoff]:
                del self._entries[k]
            entries = sorted(self._entries.values(), key=lambda e: e.ts)
            if not self.roots:
                error = ("Pasta do Claude Code não encontrada (~/.claude/projects). "
                         "Se você não usa o Claude Code, ignore esta parte.")
            self._last = CodeUsage(roots=list(self.roots), files=files, entries=entries,
                                   scanned_at=now, error=error)
            return self._last

    @property
    def last(self) -> Optional[CodeUsage]:
        return self._last

    def _parse(self, line: bytes, path: str, hint: str) -> Optional[Tuple[str, Entry]]:
        """Uma linha -> (chave de dedup, Entry). Subclasses (ex.: Codex) trocam o formato."""
        return parse_line(line, hint)

    def _read_file(self, path: str, hint: str, cutoff: float) -> None:
        try:
            st = os.stat(path)
        except OSError:
            return
        state = self._files.get(path)
        if state is None or st.st_size < state.offset:
            state = _FileState()                 # arquivo novo ou truncado: lê do zero
            self._files[path] = state
        if st.st_size == state.offset:
            return
        if st.st_mtime < cutoff and state.offset == 0:
            state.offset, state.size, state.mtime = st.st_size, st.st_size, st.st_mtime
            return                               # arquivo antigo demais: pula sem ler
        try:
            with open(path, "rb") as fh:
                fh.seek(state.offset)
                data = fh.read(st.st_size - state.offset)
        except OSError:
            return
        # só processa linhas completas; o resto fica para a próxima passada
        end = data.rfind(b"\n")
        if end < 0:
            if len(data) > MAX_LINE:
                state.offset += len(data)
            return
        chunk = data[: end + 1]
        state.offset += len(chunk)
        state.size, state.mtime = st.st_size, st.st_mtime
        for line in chunk.split(b"\n"):
            if not line.strip() or len(line) > MAX_LINE:
                continue
            parsed = self._parse(line, path, hint)
            if parsed is None:
                continue
            key, entry = parsed
            if key in self._seen or entry.ts < cutoff:
                continue
            self._seen.add(key)
            self._entries[key] = entry
