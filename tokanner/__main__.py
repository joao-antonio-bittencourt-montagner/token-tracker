"""Permite rodar o pacote com:  python -m tokanner [gui|report|config|diagnostico]"""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
