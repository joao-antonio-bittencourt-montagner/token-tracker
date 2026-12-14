"""Testes do núcleo (sem interface). Rode:  python -m unittest discover -s tests -v"""

import json
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tokanner.core import fmt  # noqa: E402
from tokanner.sources.code_logs import CodeLogScanner, parse_line, short_model  # noqa: E402
from tokanner.core.config import Config  # noqa: E402
from tokanner.sources.desktop import FIVE_HOURS_MS, Gauge, PlanUsageReader, WEEK_MS, window_start  # noqa: E402

MIN = 60_000


def write_plan(path, samples):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"version": 2, "samples": [
            {"t": t, "org": org, "u": {"fh": fh_, "sd": sd}} for t, org, fh_, sd in samples]}, fh)


def assistant_line(ts_iso, model, mid, rid, i=10, o=100, cw=0, cr=0, cwd="C:\\dev\\meu-projeto"):
    return json.dumps({"type": "assistant", "timestamp": ts_iso, "requestId": rid, "cwd": cwd,
                       "message": {"id": mid, "role": "assistant", "model": model,
                                   "content": [{"type": "text", "text": "SEGREDO"}],
                                   "usage": {"input_tokens": i, "output_tokens": o,
                                             "cache_creation_input_tokens": cw,
                                             "cache_read_input_tokens": cr}}})


def iso(epoch_s):
    return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(epoch_s))


class PlanUsageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "plan-usage-history.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_missing_file(self):
        from unittest import mock

        with mock.patch.object(sys, "executable", r"C:\Python\python.exe"):
            st = PlanUsageReader(self.path).read()
        self.assertFalse(st.ok)
        self.assertIn("não encontrado", st.error)

    def test_missing_file_with_store_python_explains_why(self):
        from unittest import mock

        store = r"C:\Users\x\AppData\Local\Microsoft\WindowsApps\python.exe"
        with mock.patch.object(sys, "executable", store):
            st = PlanUsageReader(self.path).read()
        self.assertFalse(st.ok)
        self.assertIn("Microsoft Store", st.error)

    def test_window_from_zero_gives_exact_reset(self):
        now = 1_800_000_000_000
        start = now - 60 * MIN
        samples = [(start - 10 * MIN, "org1", 0, 10)]
        samples += [(start + k * 5 * MIN, "org1", 2 + k * 2, 10 + k * 0.2) for k in range(13)]
        write_plan(self.path, samples)
        st = PlanUsageReader(self.path).read(now_ms=now)
        self.assertTrue(st.ok)
        g = st.five_hour
        self.assertAlmostEqual(g.value, 26)
        self.assertTrue(g.reset_exact)
        self.assertEqual(g.reset_at, start + FIVE_HOURS_MS)
        self.assertEqual(g.reset_in_ms(now), FIVE_HOURS_MS - 60 * MIN)
        # subiu 24 pontos em 60 min -> 24%/h
        self.assertAlmostEqual(g.burn_per_hour, 24, delta=0.5)
        self.assertIsNotNone(g.eta_ms)

    def test_drop_marks_new_window(self):
        now = 1_800_000_000_000
        rows = [(now - 30 * MIN, 80.0), (now - 20 * MIN, 90.0), (now - 10 * MIN, 3.0), (now, 6.0)]
        start, exact = window_start(rows, FIVE_HOURS_MS)
        self.assertEqual(start, now - 10 * MIN)
        self.assertTrue(exact)

    def test_long_gap_from_zero_is_not_exact(self):
        now = 1_800_000_000_000
        rows = [(now - 4 * 3600_000, 0.0), (now - 10 * MIN, 20.0), (now, 22.0)]
        start, exact = window_start(rows, FIVE_HOURS_MS)
        self.assertEqual(start, now - 10 * MIN)
        self.assertFalse(exact)

    def test_expired_window_is_reported_as_reset(self):
        now = 1_800_000_000_000
        old = now - 6 * 3600 * 1000
        write_plan(self.path, [(old - MIN, "o", 0, 5), (old, "o", 40, 5)])
        st = PlanUsageReader(self.path).read(now_ms=now)
        self.assertTrue(st.five_hour.already_reset)
        self.assertEqual(st.five_hour.value, 0)
        self.assertTrue(st.is_stale(now))

    def test_weekly_pace(self):
        now = 1_800_000_000_000
        wstart = now - 2 * 86400 * 1000          # 2 de 7 dias passados -> ideal ~28,6%
        write_plan(self.path, [(wstart - MIN, "o", 0, 0), (wstart, "o", 1, 1), (now, "o", 1, 40)])
        st = PlanUsageReader(self.path).read(now_ms=now)
        self.assertEqual(st.weekly.reset_at, wstart + WEEK_MS)
        self.assertAlmostEqual(st.weekly.pace, 40 - 200 / 7, delta=0.1)

    def test_picks_most_recent_org_and_filters(self):
        now = 1_800_000_000_000
        write_plan(self.path, [(now - 5 * MIN, "a", 10, 1), (now - 4 * MIN, "b", 50, 2), (now - MIN, "a", 12, 1)])
        r = PlanUsageReader(self.path)
        self.assertEqual(r.read(now_ms=now).org, "a")
        self.assertEqual(r.read("b", now_ms=now).five_hour.value, 50)

    def test_corrupt_file_keeps_last_good_state(self):
        now = 1_800_000_000_000
        write_plan(self.path, [(now - MIN, "o", 0, 0), (now, "o", 10, 1)])
        r = PlanUsageReader(self.path)
        self.assertTrue(r.read(now_ms=now).ok)
        with open(self.path, "w") as fh:
            fh.write('{"version": 2, "samples": [')  # gravação pela metade
        os.utime(self.path, (time.time() + 5, time.time() + 5))
        self.assertTrue(r.read(now_ms=now).ok)


class CodeLogTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.proj = os.path.join(self.root, "projects", "C--dev-meu-projeto")
        os.makedirs(self.proj)
        self.file = os.path.join(self.proj, "sessao.jsonl")

    def tearDown(self):
        self.tmp.cleanup()

    def test_short_model(self):
        self.assertEqual(short_model("claude-opus-5-5-20261101"), "opus-5-5")
        self.assertEqual(short_model("claude-sonnet-5-5"), "sonnet-5-5")
        self.assertEqual(short_model(""), "desconhecido")

    def test_parse_ignores_user_lines_and_content(self):
        user = json.dumps({"type": "user", "timestamp": iso(time.time()),
                           "message": {"role": "user", "content": "oi"}}).encode()
        self.assertIsNone(parse_line(user, "x"))
        key, e = parse_line(assistant_line(iso(1_800_000_000), "claude-opus-5-5", "m1", "r1").encode(), "x")
        self.assertEqual(key, "m1:r1")
        self.assertEqual((e.input, e.output, e.project), (10, 100, "meu-projeto"))
        self.assertFalse(hasattr(e, "content"))

    def test_scan_dedup_incremental_and_aggregates(self):
        now = time.time()
        lines = [
            assistant_line(iso(now - 3600), "claude-opus-5-5", "m1", "r1", i=10, o=100, cw=1000, cr=5000),
            assistant_line(iso(now - 3600), "claude-opus-5-5", "m1", "r1", i=10, o=100, cw=1000, cr=5000),  # duplicada
            assistant_line(iso(now - 2 * 86400), "claude-sonnet-5-5", "m2", "r2", i=5, o=50),
            assistant_line(iso(now - 40 * 86400), "claude-sonnet-5-5", "m3", "r3"),  # fora da retenção
            "lixo que não é json",
        ]
        with open(self.file, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
            fh.write(assistant_line(iso(now - 60), "claude-haiku-5-5", "m4", "r4")[:40])  # linha incompleta
        sc = CodeLogScanner([self.root], retention_days=31)
        u = sc.scan(now)
        self.assertEqual(len(u.entries), 2)
        t5 = u.totals(now - 5 * 3600)
        self.assertEqual((t5.input, t5.output, t5.cache_write, t5.cache_read, t5.messages), (10, 100, 1000, 5000, 1))
        self.assertEqual(t5.fresh, 1110)
        self.assertEqual([m for m, _ in u.by_model(now - 7 * 86400)], ["opus-5-5", "sonnet-5-5"])

        # completa a linha que estava pela metade + nova linha -> leitura incremental
        with open(self.file, "a", encoding="utf-8") as fh:
            fh.write(assistant_line(iso(now - 60), "claude-haiku-5-5", "m4", "r4")[40:] + "\n")
        u2 = sc.scan(now)
        self.assertEqual(len(u2.entries), 3)
        days = u2.by_day(7, now)
        self.assertEqual(len(days), 7)
        self.assertEqual(sum(t.messages for _, t in days), 3)

    def test_no_roots(self):
        u = CodeLogScanner([]).scan()
        self.assertIn("não encontrada", u.error)


class ForecastTests(unittest.TestCase):
    def test_eta_counts_down_from_reading_time(self):
        g = Gauge(value=47.0)
        read_at = 1_000_000_000
        g.project(burn_per_hour=19.6, read_at_ms=read_at)      # 53% restantes / 19,6 %/h ~= 2h42
        self.assertAlmostEqual(g.eta_ms / 60000, 162, delta=1)
        self.assertEqual(g.eta_in_ms(read_at), g.eta_ms)
        # 16 min depois, sem leitura nova: a previsão anda junto com o relógio
        self.assertEqual(g.eta_in_ms(read_at + 16 * MIN), g.eta_ms - 16 * MIN)
        # nunca fica negativa
        self.assertEqual(g.eta_in_ms(read_at + 10 * 3600 * 1000), 0)

    def test_no_forecast_when_idle_or_full(self):
        g = Gauge(value=40.0)
        g.project(burn_per_hour=0.0, read_at_ms=0)
        self.assertIsNone(g.eta_in_ms(0))
        g = Gauge(value=100.0)
        g.project(burn_per_hour=30.0, read_at_ms=0)
        self.assertIsNone(g.eta_in_ms(0))


class LaunchCommandTests(unittest.TestCase):
    def test_from_source_uses_pyw(self):
        from tokanner.core.paths import launch_command

        self.assertTrue(launch_command().endswith('Tokanner.pyw"'))

    def test_frozen_exe_runs_itself(self):
        from unittest import mock

        from tokanner.core import paths

        with mock.patch.object(sys, "frozen", True, create=True), \
                mock.patch.object(sys, "executable", r"C:\Programas\Tokanner.exe"):
            self.assertTrue(paths.is_frozen())
            self.assertEqual(paths.launch_command(), r'"C:\Programas\Tokanner.exe"')


class LegacyMigrationTests(unittest.TestCase):
    """Pasta de dados do nome antigo (TokenController) -> Tokanner, na 1ª abertura."""

    def setUp(self):
        from unittest import mock

        from tokanner.core import paths

        self.paths = paths
        self.tmp = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(os.environ, {"APPDATA": self.tmp.name, "XDG_CONFIG_HOME": self.tmp.name})
        self.env.start()
        paths._migrated = False
        paths.migration_note = None
        self.old = os.path.join(self.tmp.name, "TokenController")
        self.new = os.path.join(self.tmp.name, "Tokanner")

    def tearDown(self):
        self.env.stop()
        self.paths._migrated = False
        self.paths.migration_note = None
        self.paths._pending_legacy_cleanup.clear()
        self.tmp.cleanup()

    def test_moves_old_folder_and_renames_log(self):
        os.makedirs(self.old)
        for name, text in (("config.json", '{"x": 10}'), ("history.json", "{}"), ("tokencontroller.log", "linha")):
            with open(os.path.join(self.old, name), "w", encoding="utf-8") as fh:
                fh.write(text)
        self.assertEqual(self.paths.app_dir(), self.new)
        self.assertFalse(os.path.exists(self.old))
        self.assertTrue(os.path.exists(os.path.join(self.new, "config.json")))
        self.assertTrue(os.path.exists(os.path.join(self.new, "tokanner.log")))
        self.assertIn("movida", self.paths.migration_note)

    def test_nothing_to_migrate(self):
        self.assertEqual(self.paths.app_dir(), self.new)
        self.assertIsNone(self.paths.migration_note)

    def test_never_overwrites_existing_new_folder(self):
        os.makedirs(self.old)
        os.makedirs(self.new)
        with open(os.path.join(self.new, "config.json"), "w", encoding="utf-8") as fh:
            fh.write('{"novo": true}')
        self.paths.app_dir()
        self.assertTrue(os.path.exists(self.old))                  # não mexe: o Tokanner já tem dados
        with open(os.path.join(self.new, "config.json"), encoding="utf-8") as fh:
            self.assertIn("novo", fh.read())

    def test_finish_brings_final_config_and_removes_old(self):
        os.makedirs(self.old)
        os.makedirs(self.new)
        with open(os.path.join(self.old, "config.json"), "w", encoding="utf-8") as fh:
            fh.write('{"x": 99}')                                   # posição salva pela cópia antiga ao sair
        self.paths._pending_legacy_cleanup.append(self.old)
        note = self.paths.finish_legacy_migration()
        self.assertIn("removida", note)
        self.assertFalse(os.path.exists(self.old))
        with open(os.path.join(self.new, "config.json"), encoding="utf-8") as fh:
            self.assertIn("99", fh.read())


class MiscTests(unittest.TestCase):
    def test_fmt(self):
        self.assertEqual(fmt.tokens(950), "950")
        self.assertEqual(fmt.tokens(1500), "1,5 mil")
        self.assertEqual(fmt.tokens(3_400_000), "3,40 mi")
        self.assertEqual(fmt.duration(2 * 3600_000 + 5 * 60_000), "2h 05min")
        self.assertEqual(fmt.duration(3 * 86400_000 + 3600_000), "3d 1h")

    def test_config_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            os.environ["APPDATA"] = d
            os.environ["XDG_CONFIG_HOME"] = d
            c = Config.load()
            c.warn_percent, c.crit_percent, c.opacity = 80, 60, 5  # crítico < aviso e opacidade inválida
            c.save()
            c2 = Config.load()
            self.assertEqual(c2.crit_percent, 80)
            self.assertEqual(c2.opacity, 1.0)



class WindowNowTest(unittest.TestCase):
    def test_elapsed_and_text(self):
        now = 1_000_000_000_000
        g = Gauge(value=8, reset_at=now + (3 * 60 + 54) * MIN, window_ms=FIVE_HOURS_MS)
        self.assertEqual(g.elapsed_ms(now), 66 * MIN)
        self.assertAlmostEqual(g.elapsed_pct(now), 22.0)
        self.assertEqual(fmt.window_now(g.elapsed_ms(now), g.window_ms), "agora: 1h 06min de 5h")
        w = Gauge(value=53, reset_at=now + 60 * MIN, window_ms=WEEK_MS)
        self.assertEqual(fmt.window_now(w.elapsed_ms(now), w.window_ms), "agora: dia 7 de 7")
        w2 = Gauge(value=1, reset_at=now + WEEK_MS - 1, window_ms=WEEK_MS)
        self.assertEqual(fmt.window_now(w2.elapsed_ms(now), w2.window_ms), "agora: dia 1 de 7")

    def test_unknown_window(self):
        self.assertIsNone(Gauge(value=1, reset_at=None, window_ms=WEEK_MS).elapsed_ms(0))
        self.assertIsNone(Gauge(value=1, reset_at=5).elapsed_pct(0))
        self.assertEqual(fmt.window_now(None, WEEK_MS), "")

    def test_money(self):
        self.assertEqual((fmt.money(23.58), fmt.money(500), fmt.money(5, "EUR")), ("$23.58", "$500", "EUR 5"))


if __name__ == "__main__":
    unittest.main()
