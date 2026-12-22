"""Identité de l'application : source unique de la version et des métadonnées."""

from __future__ import annotations

# Essai X.Y.n (n > 0) ou livraison X.Y / X.Y.0 : voir "Construction et publication" dans README.md.
__version__ = "1.3.2"

APP_NAME = "OptixPlus"
# Identifiant d'application Windows (barre des tâches, en-tête des notifications) et éditeur :
# le nom de l'auteur n'apparaît que dans la fenêtre À propos (AUTHOR).
APP_ID = "OptixPlus"
ORGANIZATION = "OptixPlus"
AUTHOR = "Jean Browaeys"
POWERED_BY = "Claude Opus 5.5"
GITHUB_REPO = "jeanbrowaeyspro/OptixPlus"
GITHUB_URL = f"https://github.com/{GITHUB_REPO}"


def is_portable() -> bool:
    """Vrai pour l'exécutable portable (mode découverte), marqué par ``tools/build.py``."""
    try:
        from ._build_info import PORTABLE  # type: ignore[import-not-found]
    except ImportError:
        return False
    return bool(PORTABLE)


def build_date() -> str:
    """Date de build injectée par ``tools/build.py`` ; vide en exécution depuis les sources."""
    try:
        from ._build_info import BUILD_DATE  # type: ignore[import-not-found]
    except ImportError:
        return ""
    return BUILD_DATE
