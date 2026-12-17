import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from tokanner.core.config import Config
from tokanner.core.paths import antigravity_cli_path, antigravity_conversation_dirs
from tokanner.service import UsageService, plan_from_secondary
from tokanner.sources.antigravity import (
    AntigravityLogScanner,
    parse_agy_usage,
    parse_gen_metadata,
)


def _varint(n: int) -> bytes:
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            break
    return bytes(out)


def _pb_field_varint(num: int, val: int) -> bytes:
    return _varint((num << 3) | 0) + _varint(val)


def _pb_field_bytes(num: int, data: bytes) -> bytes:
    return _varint((num << 3) | 2) + _varint(len(data)) + data


def _build_gen_metadata(model: str, ts: int, inp: int, out: int, cache: int, thought: int) -> bytes:
    usage = (
        _pb_field_varint(1, cache)
        + _pb_field_varint(2, inp)
        + _pb_field_varint(3, out)
        + _pb_field_varint(9, thought)
    )
    ts_msg = _pb_field_varint(1, ts)
    gen_msg = _pb_field_bytes(4, ts_msg)
    inner = (
        _pb_field_bytes(4, usage)
        + _pb_field_bytes(9, gen_msg)
        + _pb_field_bytes(21, model.encode("utf-8"))
    )
    return _pb_field_bytes(1, inner)


class AntigravityTests(unittest.TestCase):
    def test_parse_agy_usage_tsv(self):
        sample = (
            "Gemini Models\tWeekly Limit Remaining\t30%\t2026-12-21T11:46:50Z\n"
            "Gemini Models\tFive Hour Limit Remaining\t84%\t2026-12-17T17:02:11Z\n"
            "Claude and GPT models\tWeekly Limit Remaining\t100%\t\n"
            "Claude and GPT models\tFive Hour Limit Remaining\t100%\t\n"
        )
        lim = parse_agy_usage(sample, now=1_797_500_000.0)
        self.assertIsNotNone(lim)
        self.assertEqual([w.label for w in lim.windows], ["5h", "semana"])
        self.assertAlmostEqual(lim.windows[0].percent, 16.0)
        self.assertAlmostEqual(lim.windows[1].percent, 70.0)
        self.assertIsNotNone(lim.windows[0].resets_at)
        self.assertIsNotNone(lim.windows[1].resets_at)

    def test_parse_agy_usage_empty_returns_none(self):
        self.assertIsNone(parse_agy_usage(""))

    def test_parse_gen_metadata_and_scanner(self):
        ts = 1_797_500_000
        blob = _build_gen_metadata("Gemini 4 Hydrogen (Medium)", ts, inp=120, out=30, cache=50, thought=10)
        entry = parse_gen_metadata(blob)
        self.assertIsNotNone(entry)
        self.assertEqual(entry.model, "Gemini 4 Hydrogen (Medium)")
        self.assertEqual(entry.input, 120)
        self.assertEqual(entry.output, 40)
        self.assertEqual(entry.cache_read, 50)
        self.assertEqual(entry.ts, float(ts))

        with tempfile.TemporaryDirectory() as tmp:
            conv_dir = os.path.join(tmp, "conversations")
            os.makedirs(conv_dir)
            db_path = os.path.join(conv_dir, "conv-1.db")
            conn = sqlite3.connect(db_path)
            conn.execute("CREATE TABLE gen_metadata (data BLOB)")
            conn.execute("INSERT INTO gen_metadata (data) VALUES (?)", (blob,))
            conn.commit()
            conn.close()

            scanner = AntigravityLogScanner([conv_dir], retention_days=30)
            usage = scanner.scan(now=float(ts + 60))
            self.assertEqual(usage.files, 1)
            self.assertEqual(len(usage.entries), 1)
            self.assertEqual(usage.totals(ts - 10).total, 210)

    def test_dynamic_paths_with_custom_home(self):
        with tempfile.TemporaryDirectory() as tmp:
            conv = os.path.join(tmp, ".gemini", "antigravity", "conversations")
            bin_dir = os.path.join(tmp, ".gemini", "antigravity-cli", "bin")
            os.makedirs(conv)
            os.makedirs(bin_dir)
            exe_name = "agy.exe" if os.name == "nt" else "agy"
            exe_path = os.path.join(bin_dir, exe_name)
            with open(exe_path, "w", encoding="utf-8") as fh:
                fh.write("")

            with patch("os.path.expanduser", return_value=tmp), \
                 patch("shutil.which", return_value=None):
                dirs = antigravity_conversation_dirs()
                self.assertEqual(dirs, [conv])
                found_exe = antigravity_cli_path()
                self.assertEqual(found_exe, exe_path)

    def test_service_antigravity_ai_with_fake_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            conv = os.path.join(tmp, "conversations")
            os.makedirs(conv)
            cfg = Config(ais=["antigravity"], antigravity_cli="agy", antigravity_dirs=[conv])
            with patch("tokanner.service.app_dir", return_value=tmp), \
                 patch("tokanner.service.antigravity_cli_path", return_value="agy"), \
                 patch("tokanner.service.antigravity_conversation_dirs", return_value=[conv]):
                svc = UsageService(cfg)

                class FakeProc:
                    returncode = 0
                    stdout = (
                        "Gemini Models\tWeekly Limit Remaining\t30%\t2026-12-21T11:46:50Z\n"
                        "Gemini Models\tFive Hour Limit Remaining\t84%\t2026-12-17T17:02:11Z\n"
                    )
                    stderr = ""

                with patch("tokanner.sources.antigravity.subprocess.run", return_value=FakeProc()):
                    snap = svc.snapshot(now=1_797_500_000.0)
                self.assertFalse(snap.show_claude)
                self.assertIsNotNone(snap.antigravity)
                self.assertIsNotNone(snap.antigravity.limits)
                self.assertEqual([w.label for w in snap.antigravity.limits.windows], ["5h", "semana"])
                self.assertAlmostEqual(snap.antigravity.limits.windows[0].percent, 16.0)
                self.assertAlmostEqual(snap.antigravity.limits.windows[1].percent, 70.0)
                self.assertEqual(len(svc.history(0, ai="antigravity")), 1)
                plan = plan_from_secondary(
                    snap.antigravity, source="antigravity", path="agy usage",
                    now=1_797_500_000.0, missing_msg="missing",
                )
                self.assertTrue(plan.ok)
                self.assertAlmostEqual(plan.five_hour.value, 16.0)
                self.assertAlmostEqual(plan.weekly.value, 70.0)


if __name__ == "__main__":
    unittest.main()
