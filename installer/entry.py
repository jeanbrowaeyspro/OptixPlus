"""Script d'entrée de l'exécutable PyInstaller (le paquet reste importé en absolu).

Un exécutable sans console ne montre aucune erreur : si l'import du paquet ou le lancement
échoue avant que son propre journal soit en place, la trace est écrite ici, sans importer
le paquet, dans ``%LOCALAPPDATA%\\OptixPlus\\logs\\demarrage-AAAAMMJJ.log``.
"""

import datetime
import os
import sys
import threading
import traceback


def _write_startup_log(phase: str) -> None:
    """Ajoute la trace de l'exception en cours au journal de démarrage (ne lève jamais)."""
    try:
        base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
        folder = os.path.join(base, "OptixPlus", "logs")
        os.makedirs(folder, exist_ok=True)
        now = datetime.datetime.now()
        path = os.path.join(folder, f"demarrage-{now:%Y%m%d}.log")
        header = f"{now:%Y-%m-%d %H:%M:%S}.{now.microsecond // 1000:03d}  ERROR    [{threading.current_thread().name}] {phase}"
        with open(path, "a", encoding="utf-8") as file:
            file.write(f"{header}\n{traceback.format_exc()}\n")
    except Exception:
        pass


if __name__ == "__main__":
    try:
        from optixplus.__main__ import main
    except Exception:
        _write_startup_log("Import du paquet optixplus impossible")
        sys.exit(1)
    try:
        code = main()
    except Exception:
        _write_startup_log("Échec du lancement d'OptixPlus")
        sys.exit(1)
    sys.exit(code)
