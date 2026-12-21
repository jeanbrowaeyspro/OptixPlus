"""Configuration du journal de l'application.

Tous les loggers sont enfants de ``optixplus``. Deux destinations :
- un fichier par jour (``optixplus-AAAAMMJJ.log``) dans ``%LOCALAPPDATA%\\OptixPlus\\logs``,
  les fichiers de plus de 14 jours étant supprimés au démarrage ;
- un tampon mémoire relayé par signal Qt, que le panneau Journal affiche. Le tampon
  survit à la fermeture de la fenêtre : à sa réouverture, le panneau reprend l'historique.
"""

from __future__ import annotations

import datetime
import logging
import re
from collections import deque
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from . import paths

ROOT_LOGGER = "optixplus"
BUFFER_SIZE = 2000
FORMAT = "%(asctime)s  %(levelname)-8s %(name)s — %(message)s"
FILE_FORMAT = "%(asctime)s.%(msecs)03d  %(levelname)-8s [%(threadName)s] %(name)s.%(funcName)s — %(message)s"
FILE_PREFIX = "optixplus-"
KEEP_DAYS = 14
re_millis = re.compile(r"\d{2}:\d{2}:\d{2}\.\d{3}  ")  # horodatage à la milliseconde (tests)


class DailyFileHandler(logging.FileHandler):
    """Un fichier par jour : ``optixplus-AAAAMMJJ.log``, changé à la première ligne du jour suivant."""

    def __init__(self, folder: Path, today=datetime.date.today) -> None:
        self._folder = folder
        self._today = today
        self._day = today()
        super().__init__(self._path(self._day), encoding="utf-8", delay=True)

    def _path(self, day: datetime.date) -> str:
        return str(self._folder / f"{FILE_PREFIX}{day:%Y%m%d}.log")

    def emit(self, record: logging.LogRecord) -> None:
        day = self._today()
        if day != self._day:
            self.close()
            self._day = day
            self.baseFilename = self._path(day)
        super().emit(record)


def purge_old_files(folder: Path, today: datetime.date | None = None) -> None:
    """Supprime les journaux de plus de ``KEEP_DAYS`` jours (d'après la date du nom)."""
    limit = (today or datetime.date.today()) - datetime.timedelta(days=KEEP_DAYS)
    for file in folder.glob(f"{FILE_PREFIX}*.log"):
        try:
            day = datetime.datetime.strptime(file.stem[len(FILE_PREFIX):], "%Y%m%d").date()
        except ValueError:
            continue
        if day < limit:
            try:
                file.unlink()
            except OSError:
                pass  # fichier ouvert ailleurs : sera supprimé la fois suivante


class _Relay(QObject):
    """Porteur de signal : ``logging.Handler`` ne peut pas en émettre lui-même."""

    record = Signal(str, int)


class MemoryLogHandler(logging.Handler):
    """Garde les derniers enregistrements et les relaie au thread de l'interface."""

    def __init__(self) -> None:
        super().__init__()
        self.relay = _Relay()
        self.buffer: deque[tuple[str, int]] = deque(maxlen=BUFFER_SIZE)
        self.setFormatter(logging.Formatter(FORMAT, "%H:%M:%S"))

    def emit(self, record: logging.LogRecord) -> None:
        try:
            text = self.format(record)
            self.buffer.append((text, record.levelno))
            self.relay.record.emit(text, record.levelno)
        except RuntimeError:
            pass  # relais détruit à la fermeture


_memory_handler: MemoryLogHandler | None = None


def configure(to_file: bool = True) -> MemoryLogHandler:
    """Installe les destinations du journal ; appelable une seule fois par processus."""
    global _memory_handler
    if _memory_handler is not None:
        return _memory_handler
    logger = logging.getLogger(ROOT_LOGGER)
    logger.setLevel(logging.INFO)
    if to_file:
        try:
            folder = paths.log_dir()
            purge_old_files(folder)
            file_handler = DailyFileHandler(folder)
            file_handler.setFormatter(logging.Formatter(FILE_FORMAT, "%Y-%m-%d %H:%M:%S"))
            logger.addHandler(file_handler)
        except OSError as exc:
            logging.getLogger(ROOT_LOGGER).warning("Journal fichier indisponible : %s", exc)
    _memory_handler = MemoryLogHandler()
    logger.addHandler(_memory_handler)
    return _memory_handler


def memory_handler() -> MemoryLogHandler:
    """Tampon mémoire du journal (configuré à la demande, sans fichier, pour les tests)."""
    return _memory_handler or configure(to_file=False)
