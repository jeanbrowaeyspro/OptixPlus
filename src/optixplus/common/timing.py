"""Mesure de phase : début, fin et durée en millisecondes dans le journal (sans Qt)."""

from __future__ import annotations

import logging
import time
from collections.abc import Iterator
from contextlib import contextmanager


@contextmanager
def timed(phase: str, logger: logging.Logger | None = None, level: int = logging.INFO) -> Iterator[None]:
    """Journalise le début et la fin de ``phase`` avec sa durée, y compris sur exception.

    L'exception n'est pas absorbée : elle est signalée dans la ligne de fin puis relancée,
    et c'est à celui qui l'attrape de la journaliser en détail.
    """
    log = logger or logging.getLogger("optixplus.timing")
    log.log(level, "Début : %s", phase)
    start = time.perf_counter()
    try:
        yield
    except BaseException as exc:
        log.log(
            max(level, logging.WARNING), "Échec : %s après %.0f ms (%s)", phase, _elapsed_ms(start), type(exc).__name__
        )
        raise
    log.log(level, "Fin : %s en %.0f ms", phase, _elapsed_ms(start))


def _elapsed_ms(start: float) -> float:
    return (time.perf_counter() - start) * 1000.0
