"""Importa todos os módulos do pacote: pega import quebrado (ex.: depois de mover arquivos).

As interfaces só são testadas se a biblioteca delas estiver instalada (PySide6 / tkinter).
"""

import importlib
import importlib.util
import os
import pkgutil
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import tokencontroller  # noqa: E402

OPTIONAL = {"tokencontroller.ui.qt": "PySide6", "tokencontroller.ui.tk": "tkinter"}


def _available(lib: str) -> bool:
    return importlib.util.find_spec(lib) is not None


class ImportTests(unittest.TestCase):
    def test_every_module_imports(self):
        checked, skipped = [], []
        for m in pkgutil.walk_packages(tokencontroller.__path__, "tokencontroller."):
            needs = next((lib for pre, lib in OPTIONAL.items() if m.name.startswith(pre)), None)
            if needs and not _available(needs):
                skipped.append(m.name)
                continue
            with self.subTest(module=m.name):
                importlib.import_module(m.name)
            checked.append(m.name)
        self.assertIn("tokencontroller.service", checked)
        self.assertGreater(len(checked), 10)

    def test_version_matches_changelog(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "CHANGELOG.md"), encoding="utf-8") as fh:
            self.assertIn(f"## {tokencontroller.__version__}", fh.read(),
                          "a versão em __init__.py precisa de uma seção no CHANGELOG.md")


if __name__ == "__main__":
    unittest.main()
