"""Tableau des contrôles du projet (onglet « Project checks » de Link Checker)."""

from __future__ import annotations

import os

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt
from PySide6.QtGui import QColor

from ....common import theme
from ....common.i18n import tr
from ..core.checks import CATEGORIES, ERROR, Issue, issue_label, severity_label

COLUMN_WIDTHS = [110, 260, 430, 70, 500]


def column_titles() -> list[str]:
    return [tr("Severity"), tr("Check"), tr("Location"), tr("Line"), tr("Description")]


def category_filter() -> list[tuple[str | None, str]]:
    """(catégorie ou None pour tout, libellé traduit) dans l'ordre du filtre."""
    return [(None, tr("All checks"))] + [(code, tr(label)) for code, label in CATEGORIES.items()]


class IssuesModel(QAbstractTableModel):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.rows: list[Issue] = []
        self.folder = ""
        self._titles = column_titles()

    def set_rows(self, rows: list[Issue], folder: str) -> None:
        self.beginResetModel()
        self.rows = rows
        self.folder = folder
        self.endResetModel()

    def location(self, issue: Issue) -> str:
        if issue.path:
            return issue.path
        return os.path.relpath(issue.file, self.folder) if issue.file and self.folder else issue.file

    def rowCount(self, parent=QModelIndex()) -> int:  # noqa: N802 (API Qt)
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()) -> int:  # noqa: N802 (API Qt)
        return len(self._titles)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):  # noqa: N802 (API Qt)
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal:
            return self._titles[section]
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        issue = self.rows[index.row()]
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            return [
                severity_label(issue.severity),
                tr(CATEGORIES[issue.category]),
                self.location(issue),
                str(issue.line) if issue.line else "",
                issue_label(issue),
            ][index.column()]
        if role == Qt.ItemDataRole.ForegroundRole and index.column() == 0:
            palette = theme.current()
            return QColor(palette.error if issue.severity == ERROR else palette.warning)
        return None
