"""Code C# des NetLogic d'un projet (``ProjectFiles/NetSolution``), lu sans Qt.

- ``read_sources`` : texte des ``.cs`` (sous-dossiers compris, hors ``bin`` / ``obj``) ;
- ``class_names`` : classes déclarées (un NetLogic est associé à la classe **de même nom**) ;
- ``tag_paths`` : chemins de tags écrits dans les chaînes du code, ramenés à la forme
  ``/Objects/<projet>/CommDrivers/…`` ; une partie calculée (``{index}``, ``" + i + "``) devient
  ``{*}``, un indice de tableau (``[…]``) et un suffixe ``@…`` sont retirés.
"""

from __future__ import annotations

import os
import re

NETSOLUTION = os.path.join("ProjectFiles", "NetSolution")
WILDCARD = "{*}"

_CLASS = re.compile(r"\bclass\s+([A-Za-z_]\w*)")
# Chaîne C# ordinaire, interpolée ($"…") ou verbatim (@"…") ; les guillemets échappés sont gardés.
_STRING = re.compile(r'\$?@?"((?:[^"\\\n]|\\.)*)"')
_HOLE = re.compile(r"\{[^{}/]*\}")
_INDEX = re.compile(r"\[[^\]]*\]")


def read_sources(project_folder: str) -> dict[str, str] | None:
    """``{chemin: texte}`` des ``.cs`` du projet ; None si le dossier ``NetSolution`` n'a aucun ``.cs``."""
    folder = os.path.join(project_folder, NETSOLUTION)
    if not os.path.isdir(folder):
        return None
    sources: dict[str, str] = {}
    for root, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if d.lower() not in ("bin", "obj", ".vs"))
        for name in sorted(files):
            if not name.lower().endswith(".cs"):
                continue
            path = os.path.join(root, name)
            try:
                with open(path, encoding="utf-8-sig", errors="replace") as fh:
                    sources[path] = fh.read()
            except OSError:
                continue
    return sources or None


def class_names(sources: dict[str, str]) -> set[str]:
    return {name for text in sources.values() for name in _CLASS.findall(text)}


def tag_paths(sources: dict[str, str], project_name: str) -> set[str]:
    """Chemins de tags (``CommDrivers``) cités dans les chaînes du code."""
    found: set[str] = set()
    for text in sources.values():
        for literal in _STRING.findall(text):
            start = literal.find("CommDrivers/")
            if start < 0:
                continue
            path = literal[start:].split("@", 1)[0]
            path = _INDEX.sub("", _HOLE.sub(WILDCARD, path)).rstrip("/")
            if path.count("/") >= 3:  # au moins CommDrivers/<pilote>/<station>/Tags
                found.add(f"/Objects/{project_name}/{path}")
    return found
