"""Page de Link Checker : choix du projet, analyse, tableau des liens cassés, corrections.

Reprend l'interface d'origine. Analyse **et corrections** tournent en arrière-plan
(``TaskWorker``) ; l'analyse est annulable. Les actions sont dans la barre d'actions de
l'outil. Deux onglets : les liens cassés (seuls concernés par les corrections) et les
contrôles du projet (``core.checks``, en lecture seule).
"""

from __future__ import annotations

import logging
import os

from PySide6.QtCore import QByteArray, QItemSelectionModel, Qt, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QKeySequence
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ....common import icons, recent, win32
from ....common.i18n import tr, tr_n
from ....common.progress import Progress
from ....common.widgets import ElidedLabel
from ....common.workers import TaskWorker
from ..core import fixer
from ..core.checks import ERROR, Issue, analyse_with_checks, issue_label, severity_label
from ..core.project import (
    REASON_ABOVE_ROOT,
    REASON_FOREIGN,
    REASON_INDEX,
    REASON_MISSING,
    BrokenLink,
    reason_label,
)
from .issues import IssuesModel, category_filter
from .issues import COLUMN_WIDTHS as ISSUE_WIDTHS
from .table import LinksModel, LinkTable

log = logging.getLogger("optixplus.linkcheck")

STUDIO_PROCESS = "FTOptixStudio.exe"
FILTER_POINTERS = "pointers"  # valeurs fixes de pointeur, quelle que soit la raison
FILTERS = (None, REASON_FOREIGN, REASON_MISSING, REASON_ABOVE_ROOT, REASON_INDEX, FILTER_POINTERS)
TAB_LINKS, TAB_CHECKS = 0, 1


def filter_labels() -> list[str]:
    return [
        tr("All broken links"),
        tr("Pointing to another project"),
        tr("Segment not found"),
        tr("Going above the root"),
        tr("Index out of range"),
        tr("Fixed pointers (block opening in Studio)"),
    ]


class LinkCheckPage(QWidget):
    def __init__(self, context, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._context = context
        self.project = None
        self.broken: list[BrokenLink] = []
        self.issues: list[Issue] = []
        self.stats = None
        self._worker: TaskWorker | None = None
        self._worker_kind = ""

        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 16, 24, 16)
        outer.setSpacing(10)

        # ---- projet ------------------------------------------------------------------
        row = QHBoxLayout()
        row.addWidget(QLabel(tr("FT Optix project")))
        self.path = QComboBox()
        self.path.setEditable(True)
        self.path.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.path.lineEdit().setPlaceholderText(tr("Folder containing the .optix file and the Nodes folder"))
        self.path.lineEdit().returnPressed.connect(self.analyse)
        self._fill_recent()
        if self.path.count():
            self.path.setEditText(self.path.itemText(0))  # dernier projet, comme l'outil d'origine
        row.addWidget(self.path, 1)
        browse = QPushButton(tr("Browse…"))
        browse.clicked.connect(self.browse)
        row.addWidget(browse)
        outer.addLayout(row)

        # ---- synthèse --------------------------------------------------------------------
        row = QHBoxLayout()
        self.summary = QLabel(tr("Choose a project, then Analyse. Close FT Optix Studio before any fix."))
        self.summary.setProperty("muted", True)
        self.summary.setWordWrap(True)
        row.addWidget(self.summary, 1)

        # ---- progression : à la place de la synthèse, pour que le tableau ne bouge pas ---------
        self.progress_row = QWidget()
        progress_layout = QHBoxLayout(self.progress_row)
        progress_layout.setContentsMargins(0, 0, 0, 0)
        self.progress = QProgressBar()
        self.progress.setMaximumWidth(240)
        self.progress.setTextVisible(False)
        self.progress_label = ElidedLabel(mode=Qt.TextElideMode.ElideMiddle)
        self.progress_label.setProperty("muted", True)
        self.cancel_button = QPushButton(tr("Cancel"))
        self.cancel_button.clicked.connect(self.cancel)
        progress_layout.addWidget(self.progress)
        progress_layout.addWidget(self.progress_label, 1)
        progress_layout.addWidget(self.cancel_button)
        self.progress_row.hide()
        row.addWidget(self.progress_row, 1)
        outer.addLayout(row)

        # ---- onglets : liens cassés, contrôles du projet --------------------------------------
        self.tabs = QTabWidget()
        outer.addWidget(self.tabs, 1)

        # Liens cassés : filtre, tableau et détail.
        self.filter = QComboBox()
        self.filter.addItems(filter_labels())
        self.filter.currentIndexChanged.connect(self.fill)
        self.model = LinksModel(self)
        self.table = LinkTable()
        self.table.setModel(self.model)
        self.table.selectionModel().selectionChanged.connect(self.show_detail)
        self.table.doubleClicked.connect(lambda _i: self.fix_manual())
        self.detail = self._detail_box()
        self.splitter = self._tab_page(self.filter, self.table, self.detail)

        # Contrôles du projet : filtre par contrôle, tableau et détail.
        self.issue_filter = QComboBox()
        self.issue_filter.addItems([label for _code, label in category_filter()])
        self.issue_filter.currentIndexChanged.connect(self.fill_issues)
        self.issue_model = IssuesModel(self)
        self.issue_table = LinkTable(widths=ISSUE_WIDTHS)
        self.issue_table.setModel(self.issue_model)
        self.issue_table.selectionModel().selectionChanged.connect(self.show_issue_detail)
        self.issue_detail = self._detail_box()
        self.issue_splitter = self._tab_page(self.issue_filter, self.issue_table, self.issue_detail)
        self._update_tab_titles()

        self._build_actions()
        self.tabs.currentChanged.connect(self._on_tab_changed)
        self._update_actions()

    @staticmethod
    def _detail_box() -> QPlainTextEdit:
        detail = QPlainTextEdit()
        detail.setReadOnly(True)
        detail.setMaximumBlockCount(200)
        return detail

    def _tab_page(self, combo: QComboBox, table: LinkTable, detail: QPlainTextEdit) -> QSplitter:
        """Onglet : ligne « Afficher [filtre] », puis tableau et détail séparés par un splitter."""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 8, 0, 0)
        row = QHBoxLayout()
        row.addWidget(QLabel(tr("Show")))
        row.addWidget(combo)
        row.addStretch(1)
        layout.addLayout(row)
        splitter = QSplitter(Qt.Orientation.Vertical)
        # Poignée sans trait visible, un peu d'air entre tableau et détail, toujours déplaçable.
        splitter.setProperty("cards", True)
        splitter.setHandleWidth(6)
        splitter.addWidget(table)
        splitter.addWidget(detail)
        splitter.setSizes([560, 150])
        layout.addWidget(splitter, 1)
        self.tabs.addTab(page, "")
        return splitter

    def _update_tab_titles(self) -> None:
        self.tabs.setTabText(TAB_LINKS, tr("Broken links ({n})").format(n=len(self.broken)))
        self.tabs.setTabText(TAB_CHECKS, tr("Project checks ({n})").format(n=len(self.issues)))

    def _on_tab_changed(self, _index: int) -> None:
        self._update_actions()

    # ---- actions ---------------------------------------------------------------------------
    def _build_actions(self) -> None:
        self.act_analyse = icons.themed_action(QAction(tr("Analyse"), self), "linkcheck")
        self.act_analyse.setShortcut(QKeySequence("F5"))
        self.act_analyse.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.act_analyse.triggered.connect(self.analyse)
        self.addAction(self.act_analyse)
        self.act_prefix = icons.themed_action(QAction(tr("Fix links to another project"), self), "link-fix")
        self.act_prefix.triggered.connect(self.fix_prefix)
        self.act_suggestion = icons.themed_action(QAction(tr("Apply suggestion"), self), "wand")
        self.act_suggestion.triggered.connect(self.fix_suggestion)
        self.act_manual = icons.themed_action(QAction(tr("Replace target…"), self), "edit")
        self.act_manual.triggered.connect(self.fix_manual)
        self.act_remove = icons.themed_action(QAction(tr("Remove link"), self), "trash")
        self.act_remove.triggered.connect(self.fix_remove)
        self.act_folder = icons.themed_action(QAction(tr("Open project folder"), self), "window")
        self.act_folder.triggered.connect(self.open_folder)

        # Infobulles : préciser sur quoi porte chaque action (sélection ou tout le projet).
        self.act_analyse.setToolTip(tr("Analyse the whole project: broken links and project checks (F5)"))
        self.act_prefix.setToolTip(
            tr("Applies to all links pointing to another project, whatever the selection. The target must exist in this project.")
        )
        self.act_suggestion.setToolTip(tr("Applies only to the selected rows: replaces each target with its first suggestion."))
        self.act_manual.setToolTip(tr("Applies only to the selected rows: replaces their target with the one you enter."))
        self.act_remove.setToolTip(
            tr(
                "Applies only to the selected rows of the broken links tab: removes their dynamic link, "
                "the property keeps its static value. Not available for fixed pointers."
            )
        )
        self.act_folder.setToolTip(tr("Opens the analysed project folder in the Explorer."))

    def toolbar_actions(self) -> list[QAction | None]:
        return [
            self.act_analyse,
            None,
            self.act_prefix,
            self.act_suggestion,
            self.act_manual,
            self.act_remove,
            None,
            self.act_folder,
        ]

    def _update_actions(self) -> None:
        busy = self._worker is not None
        has_project = self.project is not None
        selected = bool(self.selected()) and not busy
        self.act_analyse.setEnabled(not busy)
        self.act_prefix.setEnabled(
            has_project and not busy and any(self.project.foreign_project_prefix(b.target) for b in self.broken)
        )
        self.act_suggestion.setEnabled(selected and any(b.suggestions for b in self.selected()))
        self.act_manual.setEnabled(selected)
        self.act_remove.setEnabled(selected and not any(b.pointer for b in self.selected()))
        self.act_folder.setEnabled(has_project)

    # ---- projet -----------------------------------------------------------------------------
    def _fill_recent(self) -> None:
        """Liste déroulante des projets récents, sans toucher au texte saisi."""
        current = self.path.currentText()
        self.path.blockSignals(True)
        self.path.clear()
        self.path.addItems(recent.recent_projects(self._context.settings))
        self.path.setEditText(current)
        self.path.blockSignals(False)

    def browse(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, tr("FT Optix project folder"), self.path.currentText() or "")
        if folder:
            self.path.setEditText(os.path.normpath(folder))
            self.analyse()

    def open_project(self, path: str) -> None:
        self.path.setEditText(path)
        self.analyse()

    def open_folder(self) -> None:
        if self.project is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.project.folder))

    # ---- analyse --------------------------------------------------------------------------------
    def analyse(self) -> None:
        if self._worker is not None:
            return
        path = self.path.currentText().strip().strip('"')
        if not path:
            QMessageBox.warning(self, tr("Link Checker"), tr("Enter the project folder."))
            return
        self._start(lambda progress, cancel: analyse_with_checks(path, progress, cancel), "analyse", self._on_analysed)
        self._analysed_path = path
        self.summary.setText(tr("Analysis in progress…"))

    def _start(self, fn, kind: str, on_success) -> None:
        worker = TaskWorker(fn, self)
        worker.progress.connect(self._on_progress)
        worker.succeeded.connect(on_success)
        worker.failed.connect(self._on_failed)
        worker.cancelled.connect(self._on_cancelled)
        worker.finished.connect(self._on_finished)
        self._worker = worker
        self._worker_kind = kind
        self.progress.setRange(0, 0)
        self.progress_label.setText("")
        self.cancel_button.setVisible(kind == "analyse")  # une écriture ne s'interrompt pas
        self.summary.hide()
        self.progress_row.show()
        self._update_actions()
        worker.start()

    def cancel(self) -> None:
        if self._worker is not None and self._worker_kind == "analyse":
            self._worker.cancel()
            self.progress_label.setText(tr("Cancelling…"))

    def _on_progress(self, step: Progress) -> None:
        if step.total > 0:
            self.progress.setRange(0, step.total)
            self.progress.setValue(step.index)
            text = f"{step.phase} ({step.index}/{step.total})"
        else:
            text = step.phase
        if step.current:
            text += f" — {step.current}"
        self.progress_label.setText(text)
        self.progress_label.setToolTip(text)

    def _on_finished(self) -> None:
        worker, self._worker = self._worker, None
        if worker is not None:
            worker.deleteLater()
        self.progress_row.hide()
        self.summary.show()
        self._update_actions()
        if getattr(self, "_reanalyse", False):
            self._reanalyse = False
            self.analyse()

    def _on_failed(self, message: str) -> None:
        title = tr("Analysis") if self._worker_kind == "analyse" else tr("Fix")
        self.summary.setText(tr("Analysis failed.") if self._worker_kind == "analyse" else tr("Fix failed."))
        QMessageBox.critical(self, title, message)

    def _on_cancelled(self) -> None:
        self.summary.setText(tr("Analysis cancelled."))

    def _on_analysed(self, result) -> None:
        self.project, self.broken, self.stats, self.issues = result
        recent.add_recent_project(self._context.settings, self.project.folder)
        self._fill_recent()
        self.path.setEditText(self.project.folder)
        log.info(
            "Analyse de %s : %d lien(s) cassé(s), %d défaut(s) relevé(s) par les contrôles",
            self.project.name, len(self.broken), len(self.issues),
        )
        self._show_summary()
        self.fill()
        self.fill_issues()

    def _show_summary(self) -> None:
        project, stats = self.project, self.stats
        if project is None or stats is None:
            return
        self.summary.setText(
            tr(
                "Project {name}: {files} files, {nodes} nodes, {resolved} links resolved, "
                "{unverifiable} not verifiable (aliases, pointers), {builtin} to internal objects. "
                "Broken links: {broken}."
            ).format(
                name=project.name,
                files=project.files_loaded,
                nodes=len(project.all_nodes),
                resolved=stats.resolved,
                unverifiable=stats.unverifiable,
                builtin=stats.builtin,
                broken=len(self.broken),
            )
            + " "
            + tr("Project checks: {errors} error(s), {warnings} warning(s).").format(
                errors=sum(1 for i in self.issues if i.severity == ERROR),
                warnings=sum(1 for i in self.issues if i.severity != ERROR),
            )
        )

    def fill(self) -> None:
        reason = FILTERS[self.filter.currentIndex()]
        if reason == FILTER_POINTERS:
            rows = [b for b in self.broken if b.pointer]
        else:
            rows = [b for b in self.broken if reason is None or b.reason == reason]
        self.model.set_rows(rows)
        self.detail.clear()
        self._update_tab_titles()
        self._update_actions()

    def fill_issues(self) -> None:
        category = category_filter()[self.issue_filter.currentIndex()][0]
        rows = [i for i in self.issues if category is None or i.category == category]
        self.issue_model.set_rows(rows, self.project.folder if self.project is not None else "")
        self.issue_detail.clear()
        self._update_tab_titles()

    # ---- sélection et détail -------------------------------------------------------------------
    def selected(self) -> list[BrokenLink]:
        """Liens sélectionnés, seulement quand l'onglet des liens cassés est affiché."""
        if self.tabs.currentIndex() != TAB_LINKS:
            return []
        model = self.table.selectionModel()
        if model is None:
            return []
        return [self.model.rows[i.row()] for i in model.selectedRows() if i.row() < len(self.model.rows)]

    def show_detail(self, *_args) -> None:
        selection = self.selected()
        self.detail.clear()
        self._update_actions()
        if len(selection) == 1 and self.project is not None:
            link = selection[0]
            rel = os.path.relpath(link.file, self.project.folder)
            lines = [
                f"{tr('Object')} : {link.owner_path}",
                f"{tr('Property')} : {link.prop}",
                f"{tr('Target')} : {link.target}",
                f"{tr('Reason')} : {reason_label(link)}",
                tr("File: {file} (line {line})").format(file=rel, line=link.line),
            ]
            if link.suggestions:
                lines.append(tr("Suggestions:"))
                lines += [f"   {s}" for s in link.suggestions]
            else:
                lines.append(tr("No suggestion: no node of the project has this name."))
            self.detail.setPlainText("\n".join(lines))
        elif selection:
            self.detail.setPlainText(tr_n("{n} link selected.", "{n} links selected.", len(selection)).format(n=len(selection)))

    def show_issue_detail(self, *_args) -> None:
        model = self.issue_table.selectionModel()
        rows = [i.row() for i in model.selectedRows()] if model is not None else []
        self.issue_detail.clear()
        if len(rows) != 1 or rows[0] >= len(self.issue_model.rows):
            return
        issue = self.issue_model.rows[rows[0]]
        lines = [f"{severity_label(issue.severity)} : {issue_label(issue)}"]
        if issue.path:
            lines.append(f"{tr('Object')} : {issue.path}")
        if issue.file:
            rel = os.path.relpath(issue.file, self.project.folder) if self.project is not None else issue.file
            lines.append(tr("File: {file} (line {line})").format(file=rel, line=issue.line))
        self.issue_detail.setPlainText("\n".join(lines))

    # ---- corrections -------------------------------------------------------------------------------
    def _confirm_and_apply(self, fixes: list[fixer.Fix], title: str) -> None:
        if not fixes:
            QMessageBox.information(self, title, tr("Nothing to fix."))
            return
        text = tr_n(
            "{n} fix will be written to the project YAML files.",
            "{n} fixes will be written to the project YAML files.",
            len(fixes),
        ).format(n=len(fixes))
        text += "\n" + tr("A backup of the modified files will be made next to the project.")
        default = QMessageBox.StandardButton.Yes
        if win32.process_running(STUDIO_PROCESS):
            text += "\n\n" + tr("FT Optix Studio is open: close it before continuing, or it may overwrite the fixes.")
            default = QMessageBox.StandardButton.No
        text += "\n\n" + tr("Continue?")
        answer = QMessageBox.question(
            self, title, text, QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, default
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        project = self.project
        self._fix_title = title
        self._start(lambda progress, _cancel: fixer.apply_fixes(project, fixes, progress=progress), "fix", self._on_fixed)

    def _on_fixed(self, result: fixer.FixResult) -> None:
        log.info("%d fichier(s) corrigé(s) ; sauvegarde : %s", result.files, result.backup_dir)
        for line in result.journal:
            log.info("  %s", line)
        shown = "\n".join(result.journal[:15]) + ("\n…" if len(result.journal) > 15 else "")
        QMessageBox.information(
            self,
            self._fix_title,
            tr_n("{n} file modified.", "{n} files modified.", result.files).format(n=result.files)
            + "\n"
            + tr("Backup: {folder}").format(folder=result.backup_dir)
            + "\n\n"
            + shown,
        )
        # Nouvelle analyse une fois la tâche de correction terminée (voir _on_finished).
        self._reanalyse = True

    def fix_prefix(self) -> None:
        fixes, skipped = fixer.propose_prefix_fixes(self.project, self.broken)
        title = tr("Links to another project")
        if skipped:
            listed = "\n".join(f"{s[0].owner_path}\n   → {s[1]}" for s in skipped[:10])
            QMessageBox.warning(
                self,
                title,
                tr_n(
                    "{n} link will not be fixed automatically, its target does not exist in this project:",
                    "{n} links will not be fixed automatically, their target does not exist in this project:",
                    len(skipped),
                ).format(n=len(skipped))
                + "\n\n"
                + listed,
            )
        self._confirm_and_apply(fixes, title)

    def fix_suggestion(self) -> None:
        selection = self.selected()
        fixes = [fixer.Fix(b, fixer.ACTION_REPLACE, b.suggestions[0]) for b in selection if b.suggestions]
        title = tr("Apply suggestion")
        if len(fixes) < len(selection):
            missing = len(selection) - len(fixes)
            QMessageBox.warning(
                self,
                title,
                tr_n(
                    "{n} selected link has no suggestion and is skipped.",
                    "{n} selected links have no suggestion and are skipped.",
                    missing,
                ).format(n=missing),
            )
        self._confirm_and_apply(fixes, title)

    def fix_manual(self) -> None:
        selection = self.selected()
        if not selection or self._worker is not None:
            return
        default = selection[0].suggestions[0] if selection[0].suggestions else selection[0].target
        title = tr("New target")
        target, ok = QInputDialog.getText(
            self,
            title,
            tr_n(
                "New target for {n} link (absolute /Objects/… or relative ../…):",
                "New target for {n} links (absolute /Objects/… or relative ../…):",
                len(selection),
            ).format(n=len(selection)),
            QLineEdit.EchoMode.Normal,
            default,
        )
        target = target.strip()
        if not ok or not target:
            return
        if target.startswith("/"):
            node, code, detail = self.project.resolve(target, self.project.objects)
            if node is None and code not in ("pointer", "alias", "builtin"):
                answer = QMessageBox.question(
                    self,
                    tr("Target not found"),
                    tr("The target {target} is not found in the project ({reason}). Apply anyway?").format(
                        target=target, reason=detail or code
                    ),
                )
                if answer != QMessageBox.StandardButton.Yes:
                    return
        self._confirm_and_apply([fixer.Fix(b, fixer.ACTION_REPLACE, target) for b in selection], tr("Replace target"))

    def fix_remove(self) -> None:
        selection = self.selected()
        if not selection:
            return
        title = tr("Remove link")
        answer = QMessageBox.question(
            self,
            title,
            tr_n(
                "Remove the dynamic link of {n} property? It will keep its current static value.",
                "Remove the dynamic link of {n} properties? They will keep their current static value.",
                len(selection),
            ).format(n=len(selection)),
        )
        if answer == QMessageBox.StandardButton.Yes:
            self._confirm_and_apply([fixer.Fix(b, fixer.ACTION_REMOVE) for b in selection], title)

    # ---- cycle de vie ------------------------------------------------------------------------------
    @property
    def busy(self) -> bool:
        return self._worker is not None

    def stop(self) -> None:
        """Arrêt coopératif : l'analyse est annulée et attendue ; une écriture va à son terme."""
        worker = self._worker
        if worker is None:
            return
        if self._worker_kind == "analyse":
            worker.cancel()
        worker.wait()

    def snapshot(self) -> dict | None:
        if self.busy:
            return None
        selection_model = self.table.selectionModel()
        issue_selection = self.issue_table.selectionModel()
        return {
            "path": self.path.currentText(),
            "filter": self.filter.currentIndex(),
            "result": (self.project, self.broken, self.stats, self.issues) if self.project is not None else None,
            "selected": sorted(i.row() for i in selection_model.selectedRows()) if selection_model else [],
            "scroll": self.table.verticalScrollBar().value(),
            "splitter": bytes(self.splitter.saveState().toBase64().data()),
            "tab": self.tabs.currentIndex(),
            "issue_filter": self.issue_filter.currentIndex(),
            "issue_selected": sorted(i.row() for i in issue_selection.selectedRows()) if issue_selection else [],
            "issue_scroll": self.issue_table.verticalScrollBar().value(),
            "issue_splitter": bytes(self.issue_splitter.saveState().toBase64().data()),
        }

    def restore(self, state: dict) -> None:
        self.path.setEditText(state.get("path", ""))
        for combo, key in ((self.filter, "filter"), (self.issue_filter, "issue_filter")):
            combo.blockSignals(True)
            combo.setCurrentIndex(state.get(key, 0))
            combo.blockSignals(False)
        self.tabs.setCurrentIndex(state.get("tab", TAB_LINKS))
        if state.get("result"):
            self.project, self.broken, self.stats, self.issues = state["result"]
            self._show_summary()
            self.fill()
            self.fill_issues()
        flags = QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows
        for table, model, prefix in ((self.table, self.model, ""), (self.issue_table, self.issue_model, "issue_")):
            selection_model = table.selectionModel()
            for row in state.get(prefix + "selected", []):
                if row < model.rowCount():
                    selection_model.select(model.index(row, 0), flags)
            table.verticalScrollBar().setValue(state.get(prefix + "scroll", 0))
        for splitter, key in ((self.splitter, "splitter"), (self.issue_splitter, "issue_splitter")):
            if state.get(key):
                splitter.restoreState(QByteArray.fromBase64(state[key]))
        self._update_actions()
