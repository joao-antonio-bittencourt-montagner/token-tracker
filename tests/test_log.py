"""Testes do log em arquivo."""

import os
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tokencontroller.core import log  # noqa: E402
from tokencontroller.sources.api import ApiResult, ApiUsageClient  # noqa: E402


class LogTests(unittest.TestCase):
    def setUp(self):
        log.shutdown()
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "tc.log")
        self.assertEqual(log.setup(path=self.path), self.path)

    def tearDown(self):
        log.shutdown()
        self.tmp.cleanup()

    def read(self):
        for h in log.get("tokencontroller").handlers:
            h.flush()
        with open(self.path, encoding="utf-8") as fh:
            return fh.read()

    def test_writes_messages_with_level_and_module(self):
        log.get("tokencontroller.teste").warning("algo estranho: %s", 42)
        text = self.read()
        self.assertIn("WARNING", text)
        self.assertIn("tokencontroller.teste: algo estranho: 42", text)

    def test_setup_twice_keeps_one_handler(self):
        log.setup(path=self.path)
        self.assertEqual(len(log.get("tokencontroller").handlers), 1)

    def test_uncaught_exception_goes_to_log(self):
        try:
            raise RuntimeError("falha de teste")
        except RuntimeError:
            sys.excepthook(*sys.exc_info())
        text = self.read()
        self.assertIn("Erro não tratado", text)
        self.assertIn("RuntimeError: falha de teste", text)

    def test_thread_exception_goes_to_log(self):
        def boom():
            raise ValueError("erro na thread")

        t = threading.Thread(target=boom, name="leitura")
        t.start()
        t.join()
        text = self.read()
        self.assertIn("thread leitura", text)
        self.assertIn("ValueError: erro na thread", text)

    def test_api_logs_only_changes(self):
        c = ApiUsageClient()
        err = ApiResult(error="Servidor pediu para esperar (429). Nova tentativa em 240s.")
        for _ in range(5):                                   # mesma falha repetida: registra uma vez
            c._log_result(err)
        ok = ApiResult(ok=True, five_pct=40, week_pct=10)
        c._log_result(ok)
        text = self.read()
        self.assertEqual(text.count("Consulta ao servidor falhou"), 1)
        self.assertIn("Servidor voltou a responder (sessão 40%, semana 10%)", text)


if __name__ == "__main__":
    unittest.main()
