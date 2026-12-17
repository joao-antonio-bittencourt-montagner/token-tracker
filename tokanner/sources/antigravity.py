"""Leitura de cotas e tokens locais do Antigravity / Gemini.

Fontes usadas (somente leitura, descobertas dinamicamente na máquina):
  * Cota do plano (5h / 7d): executa `agy usage` (Antigravity CLI), que retorna
    o percentual restante e o horário exato de reset de cada grupo de modelos.
  * Tokens locais: lê a tabela `gen_metadata` dos bancos SQLite de conversas
    (`~/.gemini/antigravity/conversations/*.db` e
    `~/.gemini/antigravity-cli/conversations/*.db`), extraindo apenas modelo,
    horário e contadores numéricos de tokens (nunca o texto das mensagens).
"""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

from .api import _iso_ms
from .code_logs import Entry
from .codex_logs import CodexLimits, CodexUsage, CodexWindow

_TOKEN_SANITY_MAX = 5_000_000
_GEN_QUERY = "SELECT rowid, data FROM gen_metadata WHERE length(data) < 100000 ORDER BY rowid"


def parse_agy_usage(stdout: str, now: Optional[float] = None) -> Optional[CodexLimits]:
    """Converte a saída TSV de `agy usage` em `CodexLimits` (% usado = 100 - restante)."""
    if not stdout or not stdout.strip():
        return None
    now = now if now is not None else time.time()

    five_win: Optional[CodexWindow] = None
    week_win: Optional[CodexWindow] = None
    for raw_line in stdout.splitlines():
        parts = [p.strip() for p in raw_line.split("\t")]
        if len(parts) < 3 or not parts[2].endswith("%"):
            continue
        group_name, window_name, pct_str = parts[0], parts[1], parts[2]
        if "gemini" not in group_name.lower():
            continue
        reset_str = parts[3] if len(parts) > 3 and parts[3] else ""
        try:
            remaining = float(pct_str.rstrip("%").strip())
        except ValueError:
            continue
        used = max(0.0, min(100.0, 100.0 - remaining))
        reset_ms = _iso_ms(reset_str)
        reset_s = (reset_ms / 1000.0) if reset_ms is not None else None
        expired = reset_s is not None and reset_s <= now
        w_low = window_name.lower()
        if ("five hour" in w_low or "5h" in w_low) and five_win is None:
            five_win = CodexWindow(
                label="5h",
                percent=0.0 if expired else used,
                window_minutes=300,
                resets_at=None if expired else reset_s,
                already_reset=expired,
            )
        elif ("weekly" in w_low or "7d" in w_low) and week_win is None:
            week_win = CodexWindow(
                label="semana",
                percent=0.0 if expired else used,
                window_minutes=10080,
                resets_at=None if expired else reset_s,
                already_reset=expired,
            )

    windows = [w for w in (five_win, week_win) if w is not None]
    if not windows:
        return None
    return CodexLimits(windows=windows, plan="gemini", read_at=now)


class AntigravityUsageClient:
    """Consulta periódica ao `agy usage` com cache local em disco."""

    def __init__(self, interval_s: int = 120, cache_path: Optional[str] = None):
        self.interval = max(15, int(interval_s))
        self.cache_path = cache_path
        self._lock = threading.Lock()
        self._last_attempt: float = 0.0
        self.last: Optional[CodexLimits] = self._load_cache()
        self.error: str = ""

    def force(self) -> None:
        with self._lock:
            self._last_attempt = 0.0

    def fetch(self, cli_path: Optional[str], now: Optional[float] = None) -> Optional[CodexLimits]:
        now = now if now is not None else time.time()
        with self._lock:
            if self.last is not None and self.last.read_at is not None:
                if now - self.last.read_at < self.interval:
                    return self.last
            if now - self._last_attempt < 15:
                return self.last
            self._last_attempt = now

        if not cli_path:
            with self._lock:
                self.error = "Antigravity CLI (`agy`) não encontrado nesta máquina."
                return self.last

        try:
            kwargs: Dict[str, Any] = {}
            creation = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            if creation:
                kwargs["creationflags"] = creation
            proc = subprocess.run(
                [cli_path, "usage"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=10,
                **kwargs,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            with self._lock:
                self.error = f"Falha ao executar `agy usage`: {exc}"
                return self.last

        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "").strip().splitlines()
            msg = detail[0] if detail else f"código {proc.returncode}"
            with self._lock:
                self.error = f"`agy usage` falhou: {msg}"
                return self.last

        parsed = parse_agy_usage(proc.stdout, now=now)
        if parsed is None:
            with self._lock:
                self.error = "Formato inesperado na saída de `agy usage`."
                return self.last

        with self._lock:
            self.last = parsed
            self.error = ""
        self._save_cache(parsed)
        return parsed

    def _load_cache(self) -> Optional[CodexLimits]:
        if not self.cache_path:
            return None
        try:
            with open(self.cache_path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
        except (OSError, ValueError):
            return None
        if not isinstance(raw, dict) or not isinstance(raw.get("windows"), list):
            return None
        wins: List[CodexWindow] = []
        for w in raw["windows"]:
            if not isinstance(w, dict):
                continue
            wins.append(CodexWindow(
                label=str(w.get("label") or ""),
                percent=float(w.get("percent") or 0.0),
                window_minutes=w.get("window_minutes"),
                resets_at=w.get("resets_at"),
                already_reset=bool(w.get("already_reset", False)),
            ))
        if not wins:
            return None
        return CodexLimits(windows=wins, plan=str(raw.get("plan") or ""), read_at=raw.get("read_at"))

    def _save_cache(self, lim: CodexLimits) -> None:
        if not self.cache_path:
            return
        payload = {
            "plan": lim.plan,
            "read_at": lim.read_at,
            "windows": [
                {
                    "label": w.label,
                    "percent": w.percent,
                    "window_minutes": w.window_minutes,
                    "resets_at": w.resets_at,
                    "already_reset": w.already_reset,
                }
                for w in lim.windows
            ],
        }
        tmp = self.cache_path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, separators=(",", ":"))
            os.replace(tmp, self.cache_path)
        except OSError:
            pass


# ---------------------------------------------------------------------- decoder protobuf leve
def _pb_varint(blob: bytes, idx: int) -> Tuple[Optional[int], int]:
    val, shift = 0, 0
    while idx < len(blob):
        b = blob[idx]
        idx += 1
        val |= (b & 0x7F) << shift
        if not (b & 0x80):
            return val, idx
        shift += 7
        if shift > 63:
            return None, idx
    return None, idx


def _pb_parse(blob: bytes) -> Dict[int, List[Tuple[int, Any]]]:
    fields: Dict[int, List[Tuple[int, Any]]] = {}
    idx = 0
    while idx < len(blob):
        key, idx = _pb_varint(blob, idx)
        if key is None:
            break
        fnum, wtype = key >> 3, key & 7
        if fnum <= 0:
            break
        if wtype == 0:
            val, idx = _pb_varint(blob, idx)
            if val is None:
                break
        elif wtype == 1:
            if idx + 8 > len(blob):
                break
            val = int.from_bytes(blob[idx:idx + 8], "little")
            idx += 8
        elif wtype == 2:
            length, idx = _pb_varint(blob, idx)
            if length is None or idx + length > len(blob):
                break
            val = blob[idx:idx + length]
            idx += length
        elif wtype == 5:
            if idx + 4 > len(blob):
                break
            val = int.from_bytes(blob[idx:idx + 4], "little")
            idx += 4
        else:
            break
        fields.setdefault(fnum, []).append((wtype, val))
    return fields


def _pb_sub(fields: Dict[int, List[Tuple[int, Any]]], num: int) -> Optional[Dict[int, List[Tuple[int, Any]]]]:
    for wtype, val in fields.get(num, []):
        if wtype == 2 and isinstance(val, (bytes, bytearray)):
            return _pb_parse(bytes(val))
    return None


def _pb_uint(fields: Dict[int, List[Tuple[int, Any]]], num: int) -> Optional[int]:
    for wtype, val in fields.get(num, []):
        if wtype == 0 and isinstance(val, int):
            return val
    return None


def _pb_str(fields: Dict[int, List[Tuple[int, Any]]], num: int) -> Optional[str]:
    for wtype, val in fields.get(num, []):
        if wtype == 2 and isinstance(val, (bytes, bytearray)):
            try:
                return bytes(val).decode("utf-8")
            except UnicodeDecodeError:
                return None
    return None


def parse_gen_metadata(blob: bytes, fallback_ts: float = 0.0) -> Optional[Entry]:
    """Extrai (ts, model, input, output, cache_read, thought) de um blob `gen_metadata`."""
    if not blob:
        return None
    msg = _pb_sub(_pb_parse(blob), 1)
    usage = _pb_sub(msg, 4) if msg else None
    if not usage:
        return None
    cache = _pb_uint(usage, 1) or 0
    inp = _pb_uint(usage, 2) or 0
    out = _pb_uint(usage, 3) or 0
    thought = _pb_uint(usage, 9) or 0
    if any(v < 0 or v >= _TOKEN_SANITY_MAX for v in (cache, inp, out, thought)):
        return None
    if inp == 0 and out == 0:
        return None

    model = _pb_str(msg, 21) or _pb_str(msg, 19) or "Antigravity"
    ts = fallback_ts
    gen = _pb_sub(msg, 9)
    ts_msg = _pb_sub(gen, 4) if gen else None
    ts_val = _pb_uint(ts_msg, 1) if ts_msg else None
    if isinstance(ts_val, int) and 1_600_000_000 < ts_val < 4_000_000_000:
        ts = float(ts_val)
    if ts <= 0:
        return None

    return Entry(
        ts=ts,
        model=model,
        project="Antigravity",
        input=inp,
        output=out + thought,
        cache_write=0,
        cache_read=cache,
    )


class AntigravityLogScanner:
    """Varredura incremental dos bancos SQLite de conversas do Antigravity/Gemini."""

    def __init__(self, roots: List[str], retention_days: int = 31):
        self.roots = list(roots)
        self.retention_s = max(1, retention_days) * 86400
        self._lock = threading.Lock()
        self._db_state: Dict[str, Tuple[int, int, int, int]] = {}
        self._by_conv: Dict[str, List[Entry]] = {}

    def set_roots(self, roots: List[str]) -> None:
        with self._lock:
            self.roots = list(roots)

    def scan(self, now: Optional[float] = None, limits: Optional[CodexLimits] = None) -> CodexUsage:
        now = now if now is not None else time.time()
        cutoff = now - self.retention_s
        with self._lock:
            roots = list(self.roots)
            if not roots:
                return CodexUsage(
                    roots=[],
                    scanned_at=now,
                    error="Nenhuma pasta do Antigravity encontrada (~/.gemini/antigravity/conversations).",
                    limits=limits,
                )

            db_files: Dict[str, str] = {}
            for r in roots:
                try:
                    names = os.listdir(r)
                except OSError:
                    continue
                for name in names:
                    if not name.endswith(".db"):
                        continue
                    conv_id = name[:-3]
                    full = os.path.join(r, name)
                    if conv_id not in db_files:
                        db_files[conv_id] = full
                    else:
                        try:
                            if os.path.getmtime(full) > os.path.getmtime(db_files[conv_id]):
                                db_files[conv_id] = full
                        except OSError:
                            pass

            for conv_id, path in db_files.items():
                sig = self._stat_sig(path)
                if sig is None:
                    continue
                if self._db_state.get(path) == sig and conv_id in self._by_conv:
                    continue
                entries = self._read_db(path, cutoff, sig[1] / 1e9)
                if entries is not None:
                    self._db_state[path] = sig
                    self._by_conv[conv_id] = entries

            for old_id in list(self._by_conv):
                if old_id not in db_files:
                    del self._by_conv[old_id]

            all_entries = [e for lst in self._by_conv.values() for e in lst if e.ts >= cutoff]
            all_entries.sort(key=lambda e: e.ts)
            return CodexUsage(roots=roots, files=len(db_files), entries=all_entries,
                              scanned_at=now, limits=limits)

    @staticmethod
    def _stat_sig(path: str) -> Optional[Tuple[int, int, int, int]]:
        try:
            st = os.stat(path)
        except OSError:
            return None
        wal = path + "-wal"
        try:
            wst = os.stat(wal)
            wsize, wmtime = wst.st_size, wst.st_mtime_ns
        except OSError:
            wsize, wmtime = 0, 0
        return (st.st_size, st.st_mtime_ns, wsize, wmtime)

    @staticmethod
    def _read_db(path: str, cutoff: float, fallback_ts: float) -> Optional[List[Entry]]:
        uri = f"file:{path}?mode=ro"
        try:
            conn = sqlite3.connect(uri, uri=True, timeout=0.5)
        except sqlite3.Error:
            return None
        out: List[Entry] = []
        try:
            rows = conn.execute(_GEN_QUERY).fetchall()
        except sqlite3.Error:
            return None
        finally:
            conn.close()
        for _rowid, data in rows:
            if isinstance(data, memoryview):
                data = bytes(data)
            if not isinstance(data, (bytes, bytearray)):
                continue
            entry = parse_gen_metadata(bytes(data), fallback_ts=fallback_ts)
            if entry is not None and entry.ts >= cutoff:
                out.append(entry)
        return out
