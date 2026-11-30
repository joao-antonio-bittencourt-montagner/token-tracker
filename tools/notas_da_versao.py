"""Imprime a seção de uma versão do CHANGELOG.md (usado pelo workflow de release).

    python tools/notas_da_versao.py 1.2.0
    python tools/notas_da_versao.py v1.2.0 --conferir   # falha se a tag não bater com __version__
"""

import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def section(version: str) -> str:
    with open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8") as fh:
        text = fh.read()
    m = re.search(rf"^## {re.escape(version)}\b.*?$(.*?)(?=^## |\Z)", text, re.M | re.S)
    if not m:
        raise SystemExit(f"CHANGELOG.md não tem a seção '## {version}'")
    return m.group(1).strip()


def package_version() -> str:
    with open(os.path.join(ROOT, "tokencontroller", "__init__.py"), encoding="utf-8") as fh:
        return re.search(r'__version__\s*=\s*"([^"]+)"', fh.read()).group(1)


def main(argv) -> int:
    if not argv:
        raise SystemExit(__doc__)
    version = argv[0].lstrip("v")
    if "--conferir" in argv and version != package_version():
        raise SystemExit(f"Tag v{version} não bate com __version__ = {package_version()} em tokencontroller/__init__.py")
    sys.stdout.reconfigure(encoding="utf-8")
    print(section(version))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
