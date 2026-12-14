"""Leitura do Codex (OpenAI): tokens, deduplicação e limites do plano do ChatGPT."""

import json
import os
import tempfile
import time
import unittest

from tokanner.sources.codex_logs import CodexLogScanner, parse_limits, window_label

NOW = time.time()              # agora: arquivos com data antiga demais seriam pulados pela retenção


def _iso(ts: float) -> str:
    from datetime import datetime, timezone
    return datetime.fromtimestamp(ts, timezone.utc).isoformat().replace("+00:00", "Z")


def _token_event(ts, last, total, rate_limits=None):
    return {"timestamp": _iso(ts), "type": "event_msg",
            "payload": {"type": "token_count",
                        "info": None if last is None else {
                            "last_token_usage": last, "total_token_usage": {"total_tokens": total}},
                        "rate_limits": rate_limits}}


class CodexScannerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.sessions = os.path.join(self.tmp.name, "sessions", "2026", "12", "01")
        os.makedirs(self.sessions)

    def tearDown(self):
        self.tmp.cleanup()

    def _write(self, name, lines):
        path = os.path.join(self.sessions, name)
        with open(path, "a", encoding="utf-8") as fh:
            for obj in lines:
                fh.write(json.dumps(obj) + "\n")
        return path

    def _scanner(self):
        return CodexLogScanner([os.path.join(self.tmp.name, "sessions")], retention_days=7)

    def test_tokens_modelo_projeto_e_dedup(self):
        last = {"input_tokens": 1000, "cached_input_tokens": 800, "output_tokens": 50,
                "reasoning_output_tokens": 20, "total_tokens": 1050}
        self._write("rollout-a.jsonl", [
            {"timestamp": _iso(NOW - 100), "type": "session_meta",
             "payload": {"id": "s1", "cwd": "C:\\dev\\meu-projeto"}},
            {"timestamp": _iso(NOW - 99), "type": "turn_context", "payload": {"model": "gpt-5.5", "cwd": "C:\\dev\\meu-projeto"}},
            {"timestamp": _iso(NOW - 98), "type": "response_item",
             "payload": {"type": "message", "content": [{"text": "segredo"}]}},   # texto: ignorado
            _token_event(NOW - 90, None, 0),                                        # sem info: ignorado
            _token_event(NOW - 80, last, 1050),
            _token_event(NOW - 79, last, 1050),          # mesmo total acumulado = repetição
        ])
        usage = self._scanner().scan(NOW)
        self.assertEqual(len(usage.entries), 1)
        e = usage.entries[0]
        self.assertEqual((e.input, e.cache_read, e.output, e.cache_write), (200, 800, 50, 0))
        self.assertEqual(e.total, 1050)
        self.assertEqual(e.model, "gpt-5.5")
        self.assertEqual(e.project, "meu-projeto")
        self.assertIsNone(usage.limits)

    def test_leitura_incremental(self):
        last = {"input_tokens": 10, "cached_input_tokens": 0, "output_tokens": 5}
        path = self._write("rollout-b.jsonl", [_token_event(NOW - 50, last, 15)])
        sc = self._scanner()
        self.assertEqual(len(sc.scan(NOW).entries), 1)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(_token_event(NOW - 40, last, 30)) + "\n")
        self.assertEqual(len(sc.scan(NOW).entries), 2)

    def test_limites_mais_recentes_vencem(self):
        old = {"primary": {"used_percent": 90.0, "window_minutes": 300, "resets_at": NOW + 600}, "plan_type": "plus"}
        new = {"primary": {"used_percent": 12.0, "window_minutes": 300, "resets_at": NOW + 3600},
               "secondary": {"used_percent": 40.0, "window_minutes": 10080, "resets_at": NOW + 86400},
               "plan_type": "plus"}
        self._write("rollout-c.jsonl", [_token_event(NOW - 30, None, 0, new)])
        self._write("rollout-d.jsonl", [_token_event(NOW - 300, None, 0, old)])
        lim = self._scanner().scan(NOW).limits
        self.assertEqual(lim.plan, "plus")
        self.assertEqual([(w.label, w.percent) for w in lim.windows], [("5h", 12.0), ("semana", 40.0)])
        self.assertAlmostEqual(lim.age_s(NOW), 30, delta=1)

    def test_sem_pasta(self):
        usage = CodexLogScanner([], 7).scan(NOW)
        self.assertIn("Codex", usage.error)


class CodexLimitsTest(unittest.TestCase):
    def test_janela_que_ja_renovou_zera(self):
        lim = parse_limits({"primary": {"used_percent": 77, "window_minutes": 43200, "resets_at": NOW - 5}},
                           NOW - 1000, NOW)
        w = lim.windows[0]
        self.assertTrue(w.already_reset)
        self.assertEqual(w.percent, 0.0)
        self.assertEqual(w.label, "30 dias")

    def test_formato_antigo_resets_in_seconds(self):
        lim = parse_limits({"primary": {"used_percent": 5, "window_minutes": 300, "resets_in_seconds": 1200}},
                           NOW - 200, NOW)
        self.assertAlmostEqual(lim.windows[0].reset_in_s(NOW), 1000, delta=1)

    def test_sem_janelas(self):
        self.assertIsNone(parse_limits({"primary": None, "secondary": None}, NOW, NOW))
        self.assertIsNone(parse_limits("lixo", NOW, NOW))

    def test_rotulos(self):
        self.assertEqual(window_label(300), "5h")
        self.assertEqual(window_label(10080), "semana")
        self.assertEqual(window_label(1440), "1 dia")
        self.assertEqual(window_label(90), "90 min")
        self.assertEqual(window_label(None), "limite")


class ServiceTogglesTest(unittest.TestCase):
    def test_claude_desligado_nao_consulta_servidor(self):
        from unittest import mock
        from tokanner.core.config import Config
        from tokanner import service

        cfg = Config(ais=["codex"])
        with mock.patch.object(service, "app_dir", return_value=tempfile.mkdtemp()), \
                mock.patch.object(service, "codex_session_dirs", return_value=[]):
            svc = service.UsageService(cfg)
            with mock.patch.object(svc.api, "fetch") as fetch:
                snap = svc.snapshot(NOW)
        fetch.assert_not_called()
        self.assertFalse(snap.show_claude)
        self.assertIsNotNone(snap.codex)
        self.assertFalse(snap.plan.ok)

    def test_escolha_das_ias(self):
        from unittest import mock
        from tokanner.core.config import Config
        from tokanner import service

        # escolha salva: respeita a ordem fixa (Claude, Codex) e ignora nomes desconhecidos
        cfg = Config(ais=["codex", "claude", "xyz"])
        cfg._sanitize()
        self.assertEqual(service.selected_ais(cfg), ["claude", "codex"])
        # sem escolha: a primeira IA instalada
        with mock.patch.object(service, "claude_present", return_value=False), \
                mock.patch.object(service, "codex_session_dirs", return_value=["x"]):
            self.assertEqual(service.selected_ais(Config()), ["codex"])
        with mock.patch.object(service, "claude_present", return_value=True):
            self.assertEqual(service.selected_ais(Config()), ["claude"])


if __name__ == "__main__":
    unittest.main()
