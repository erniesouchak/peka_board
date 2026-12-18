"""
fsutil.py – wspólne narzędzia plikowe dla PEKA Board
"""

from __future__ import annotations

import os
import stat
import tempfile
from pathlib import Path


def write_text_atomic(path: Path, text: str, encoding: str = "utf-8") -> None:
    """Zapisz plik atomowo: plik tymczasowy w tym samym katalogu + os.replace.

    Zwykłe write_text() obcina plik przed zapisem — zanik zasilania w trakcie
    zostawia pusty albo ucięty JSON (konfiguracja, układ tablic, cache).
    Tutaj stary plik zostaje nietknięty do momentu podmiany.
    """
    path = Path(path)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding=encoding) as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        # mkstemp tworzy plik 0600 — zachowaj uprawnienia podmienianego pliku
        try:
            os.chmod(tmp, stat.S_IMODE(os.stat(path).st_mode))
        except FileNotFoundError:
            os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
