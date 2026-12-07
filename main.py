"""Launcher nella root del progetto (compatibilita' retroattiva)."""

from __future__ import annotations

import sys

from smartcollaudo.app import main

if __name__ == "__main__":
    sys.exit(main())
