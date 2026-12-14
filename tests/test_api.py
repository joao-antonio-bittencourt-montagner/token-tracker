"""Testes do modo servidor com um servidor HTTP falso em localhost (nada sai da máquina)."""

import json
import os
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tokanner.sources.api import ApiUsageClient, new_fields, parse_usage, read_token  # noqa: E402

NEW_FORMAT = {
    "limits": [
        {"kind": "five_hour", "group": "session", "percent": 57, "resets_at": "2026-11-30T17:00:00Z"},
        {"kind": "seven_day", "group": "weekly_all", "percent": 80, "resets_at": "2026-11-30T19:00:00Z"},
        {"kind": "seven_day", "group": "weekly_model", "percent": 12,
         "resets_at": "2026-12-03T10:00:00Z", "scope": {"model": {"display_name": "Opus"}}},
    ],
    "seven_day_breakdown": {"rows": [{"key": "claude_code", "display_name": "Claude Code", "percent": 35},
                                     {"key": "chat", "display_name": "Chats", "percent": 0}]},
}
OLD_FORMAT = {"five_hour": {"utilization": 21.0, "resets_at": "2026-11-30T17:00:00+00:00"},
              "seven_day": {"utilization": 44.0, "resets_at": None},
              "seven_day_opus": {"utilization": 5.0, "resets_at": None}}


class Fake(BaseHTTPRequestHandler):
    mode = "ok"
    seen = []

    def do_GET(self):  # noqa: N802
        Fake.seen.append(dict(self.headers))
        if Fake.mode == "ok":
            body, code = json.dumps(NEW_FORMAT).encode(), 200
        elif Fake.mode == "401":
            body, code = b'{"error":"unauthorized"}', 401
        elif Fake.mode == "429":
            body, code = b"{}", 429
        else:
            body, code = b"<html>cloudflare</html>", 403
        self.send_response(code)
        if code == 429:
            self.send_header("Retry-After", "300")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = HTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.srv.server_port}/api/oauth/usage"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.creds = os.path.join(self.root, ".credentials.json")
        self.write_creds(int((time.time() + 3600) * 1000))
        Fake.mode, Fake.seen = "ok", []

    def tearDown(self):
        self.tmp.cleanup()

    def write_creds(self, exp_ms):
        with open(self.creds, "w") as fh:
            json.dump({"claudeAiOauth": {"accessToken": "tok-123", "refreshToken": "r", "expiresAt": exp_ms}}, fh)

    def test_parse_new_format(self):
        r = parse_usage(NEW_FORMAT)
        self.assertTrue(r.ok)
        self.assertEqual((r.five_pct, r.week_pct), (57, 80))
        self.assertIsNotNone(r.five_reset_ms)
        self.assertEqual(r.extra_rows[0][0], "Opus (semana)")
        self.assertEqual([p.label for p in r.products], ["Claude Code", "Chats"])

    def test_parse_old_format(self):
        r = parse_usage(OLD_FORMAT)
        self.assertEqual((r.five_pct, r.week_pct), (21.0, 44.0))
        self.assertIsNone(r.week_reset_ms)
        self.assertEqual(r.extra_rows[0][0], "Opus (semana)")

    def test_parse_credits(self):
        raw = dict(NEW_FORMAT, promo_credits={
            "display_name": "Claude Duet credit", "resets_at": "2026-12-14T19:00:00Z",
            "used": {"amount_minor": 2358, "exponent": 2, "currency": "USD"},
            "limit": {"amount_minor": 50000, "exponent": 2, "currency": "USD"}})
        r = parse_usage(raw)
        self.assertEqual(len(r.credits), 1)
        c = r.credits[0]
        self.assertEqual((c.label, c.used, c.limit, c.currency), ("Claude Duet credit", 23.58, 500.0, "USD"))
        self.assertAlmostEqual(c.percent, 4.716)
        self.assertIsNotNone(c.reset_ms)
        # lista em dólares soltos e uso extra pago com casas decimais
        r = parse_usage(dict(NEW_FORMAT, promo_credits=[{"name": "X", "used_dollars": 1.5, "limit_dollars": 10}],
                             extra_usage={"is_enabled": True, "used_credits": 1234, "monthly_limit": 5000,
                                          "decimal_places": 2, "currency": "USD"}))
        self.assertEqual([(c.label, c.used, c.limit) for c in r.credits],
                         [("X", 1.5, 10.0), ("Uso extra (créditos pagos)", 12.34, 50.0)])

    def test_parse_credits_absent_or_weird(self):
        self.assertEqual(parse_usage(dict(NEW_FORMAT, promo_credits=None, extra_usage={"is_enabled": False})).credits,
                         [])
        r = parse_usage(dict(NEW_FORMAT, promo_credits={"foo": "bar", "used": "muito"}))
        self.assertTrue(r.ok)
        self.assertEqual(r.credits, [])

    def test_new_fields_only_names(self):
        self.assertEqual(new_fields({"five_hour": {}, "pace": None, "nova_coisa": {"x": 1}, "flag": False}),
                         ["nova_coisa"])

    def test_parse_unknown_format(self):
        self.assertFalse(parse_usage({"x": 1}).ok)

    def test_read_token(self):
        tok, exp, err = read_token([self.root])
        self.assertEqual(tok, "tok-123")
        self.assertEqual(err, "")

    def test_fetch_ok_sends_bearer_and_honest_ua(self):
        c = ApiUsageClient(url=self.url)
        r = c.fetch([self.root])
        self.assertTrue(r.ok, r.error)
        self.assertEqual(r.five_pct, 57)
        h = Fake.seen[-1]
        self.assertEqual(h["Authorization"], "Bearer tok-123")
        self.assertTrue(h["User-Agent"].startswith("Tokanner"))
        # dentro do intervalo não consulta de novo
        c.fetch([self.root])
        self.assertEqual(len(Fake.seen), 1)

    def test_expired_token_does_not_call_server(self):
        self.write_creds(int((time.time() - 60) * 1000))
        r = ApiUsageClient(url=self.url).fetch([self.root])
        self.assertFalse(r.ok)
        self.assertIn("venceu", r.error)
        self.assertEqual(Fake.seen, [])

    def test_errors_keep_last_good_value(self):
        c = ApiUsageClient(url=self.url)
        self.assertTrue(c.fetch([self.root]).ok)
        for mode, word in (("429", "429"), ("401", "401"), ("403", "Cloudflare")):
            Fake.mode = mode
            c._backoff = 0.0                           # simula a espera do 429 já cumprida
            c.force()
            r = c.fetch([self.root])
            self.assertFalse(r.ok)
            self.assertIn(word, r.error)
            self.assertTrue(c.last.ok)                 # mantém o último valor bom
            self.assertIn(word, c.last.error)          # mas mostra o problema

    def test_429_backoff(self):
        c = ApiUsageClient(url=self.url)
        Fake.mode = "429"
        now = time.time()
        c.fetch([self.root], now)
        self.assertFalse(c.due(now + 200))
        self.assertTrue(c.due(now + 301))

    def test_force_respects_429_wait(self):
        c = ApiUsageClient(url=self.url)
        Fake.mode = "429"
        now = time.time()
        c.fetch([self.root], now)
        c.force()                                      # botão "Atualizar agora" durante o 429
        self.assertFalse(c.due(now + 10))

    def test_cache_survives_restart(self):
        cache = os.path.join(self.root, "last_usage.json")
        c = ApiUsageClient(url=self.url, cache_path=cache)
        self.assertTrue(c.fetch([self.root]).ok)
        Fake.mode = "429"
        now = time.time()
        c2 = ApiUsageClient(url=self.url, cache_path=cache)   # programa reaberto logo em seguida
        r = c2.fetch([self.root], now)
        self.assertTrue(r.ok)                          # usa a leitura guardada...
        self.assertEqual(len(Fake.seen), 1)            # ...sem consultar de novo (evita o 429)
        r = c2.fetch([self.root], now + c2.interval + 1)   # passado o intervalo, consulta
        self.assertFalse(r.ok)
        self.assertTrue(c2.last.ok)                    # e mantém a última leitura exata guardada
        self.assertEqual(c2.last.five_pct, c.last.five_pct)
        self.assertIn("429", c2.last.error)

    def test_history_ignores_same_reading_twice(self):
        from tokanner.service import ApiHistory

        h = ApiHistory(os.path.join(self.root, "history.json"))
        t = int(time.time() * 1000)
        h.add(t, 50.0, 5.0)
        h.add(t, 50.0, 5.0)                             # outro processo grava a mesma leitura
        h.add(t + 120_000, 52.0, 5.0)
        self.assertEqual(len(h.rows()), 2)

    def test_second_process_reuses_fresh_reading(self):
        cache = os.path.join(self.root, "last_usage.json")
        a = ApiUsageClient(url=self.url, cache_path=cache)
        b = ApiUsageClient(url=self.url, cache_path=cache)   # outro processo (ex.: `report` com o painel aberto)
        self.assertTrue(a.fetch([self.root]).ok)
        r = b.fetch([self.root])
        self.assertTrue(r.ok)
        self.assertEqual(r.five_pct, 57)
        self.assertEqual(len(Fake.seen), 1)              # B não consultou o servidor

    def test_process_in_429_wait_picks_up_newer_reading(self):
        cache = os.path.join(self.root, "last_usage.json")
        a = ApiUsageClient(url=self.url, cache_path=cache)
        b = ApiUsageClient(url=self.url, cache_path=cache)
        Fake.mode = "429"
        now = time.time()
        b.fetch([self.root], now)                       # B leva 429 e fica esperando
        self.assertFalse(b.due(now + 60))
        Fake.mode = "ok"
        self.assertTrue(a.fetch([self.root], now + 60).ok)   # A consegue ler depois
        r = b.fetch([self.root], now + 61)
        self.assertTrue(r.ok)                           # B mostra a leitura nova em vez de ficar "há 19 min"
        self.assertEqual(r.error, "")
        self.assertEqual(len(Fake.seen), 2)             # e não insistiu no servidor durante a espera

    def test_service_uses_server_and_writes_history(self):
        os.environ["APPDATA"] = os.environ["XDG_CONFIG_HOME"] = self.root
        from tokanner.core.config import Config
        from tokanner.service import UsageService

        cfg = Config(claude_code_dirs=[self.root])
        os.makedirs(os.path.join(self.root, "projects"), exist_ok=True)
        svc = UsageService(cfg)
        svc.api.url = self.url
        now = time.mktime((2026, 11, 30, 12, 0, 0, 0, 0, -1))
        snap = svc.snapshot(now)
        p = snap.plan
        self.assertEqual(p.source, "servidor")
        self.assertEqual((p.five_hour.value, p.weekly.value), (57, 80))
        self.assertTrue(p.five_hour.reset_exact)
        self.assertIsNotNone(p.weekly.pace)
        self.assertEqual(len(svc.history(0)), 1)

        # servidor fora -> mantém o último valor bom e marca o aviso
        Fake.mode = "401"
        svc.force_refresh()
        p2 = svc.snapshot(now + 10).plan
        self.assertEqual(p2.source, "servidor")
        self.assertIn("401", p2.api_error)

    def test_service_local_mode_never_calls_server(self):
        os.environ["APPDATA"] = os.environ["XDG_CONFIG_HOME"] = self.root
        from tokanner.core.config import Config
        from tokanner.service import UsageService

        svc = UsageService(Config(data_source="local", claude_code_dirs=[self.root]))
        svc.api.url = self.url
        self.assertEqual(svc.snapshot().plan.source, "local")
        self.assertEqual(Fake.seen, [])


if __name__ == "__main__":
    unittest.main()
