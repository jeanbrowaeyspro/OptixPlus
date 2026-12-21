"""Texte brut des YAML d'un projet chargé : valeurs que le chargeur ne rend pas (sans Qt).

``common.optix.tree`` ne construit pas les valeurs en flux (``{…}`` / ``[…]``) : un ``LocalizedText``
écrit en JSON sur une ligne, une table de traduction… Ce module relit, à la demande, les lignes du
fichier qui déclare le nœud (``Node.file``, ``Node.value_line``, ``Node.line``).
"""

from __future__ import annotations

import json
import re

from .model import Node

_ROW_SPLIT = re.compile(r"\r\n|\r|\n")
_VALUE_KEY = re.compile(r"^\s*(?:- )?Value:\s*(.*)$")


class RawLines:
    """Lignes des YAML, lues une fois par fichier et à la demande."""

    def __init__(self) -> None:
        self._cache: dict[str, list[str]] = {}

    def lines(self, path: str | None) -> list[str]:
        if not path:
            return []
        if path not in self._cache:
            try:
                with open(path, encoding="utf-8-sig", errors="replace") as fh:
                    self._cache[path] = _ROW_SPLIT.split(fh.read())
            except OSError:
                self._cache[path] = []
        return self._cache[path]

    def value_text(self, node: Node) -> str:
        """Texte brut de la clé ``Value`` d'un nœud (sur sa ligne), vide si introuvable."""
        if isinstance(node.value, str):
            return node.value
        if node.value_line <= 0:
            return ""
        lines = self.lines(node.file)
        if node.value_line > len(lines):
            return ""
        match = _VALUE_KEY.match(lines[node.value_line - 1])
        return match.group(1).strip() if match else ""

    def value_block(self, node: Node) -> str:
        """Texte de la valeur d'un nœud, sur une ou plusieurs lignes (collection en flux), vide sinon."""
        if node.value_line <= 0:
            return ""
        lines = self.lines(node.file)
        if node.value_line > len(lines):
            return ""
        key = node.value_line - 1
        match = _VALUE_KEY.match(lines[key])
        if match is None and key > 0:
            # Valeur commencée à la ligne suivant la clé (``Value:`` seul) : ``value_line`` vise la valeur.
            key -= 1
            match = _VALUE_KEY.match(lines[key])
            if match is not None and match.group(1):
                match = None
        if match is None:
            return ""
        indent = len(lines[key]) - len(lines[key].lstrip())
        parts = [match.group(1)]
        for text in lines[key + 1:]:
            # Suite de la valeur : lignes plus indentées que la clé ``Value``.
            if text.strip() and len(text) - len(text.lstrip()) <= indent:
                break
            parts.append(text)
        return "\n".join(parts).strip()

    def key_text(self, node: Node, key: str) -> str:
        """Texte brut d'une clé du nœud lui-même (``DisplayName``…), vide si absente."""
        lines = self.lines(node.file)
        if node.line <= 0 or node.line > len(lines):
            return ""
        head = re.match(r"^(\s*)(- )?", lines[node.line - 1])
        indent = len(head.group(1)) + (2 if head.group(2) else 0)
        pattern = re.compile(r"^ {%d}%s:\s*(.*)$" % (indent, re.escape(key)))
        for text in lines[node.line:min(node.end_line - 1, len(lines))]:
            if text.startswith(" " * indent + "Children:"):
                break
            match = pattern.match(text)
            if match:
                return match.group(1).strip()
        return ""


def localized_text(raw: str) -> str:
    """Texte (``Text``, sinon ``TextId``) d'un ``LocalizedText`` écrit en JSON sur une ligne."""
    raw = raw.strip()
    if raw.startswith("{"):
        try:
            data = json.loads(raw)
        except ValueError:
            return ""
        return str(data.get("Text") or data.get("TextId") or "") if isinstance(data, dict) else ""
    return raw.strip("\"'")


def localized_parts(raw: str) -> tuple[str, str]:
    """``(Text, TextId)`` d'un ``LocalizedText`` écrit en JSON ; ``(raw, "")`` pour un texte simple."""
    raw = raw.strip()
    if raw.startswith("{"):
        try:
            data = json.loads(raw)
        except ValueError:
            return "", ""
        if isinstance(data, dict):
            return str(data.get("Text") or ""), str(data.get("TextId") or "")
        return "", ""
    return raw.strip("\"'"), ""
