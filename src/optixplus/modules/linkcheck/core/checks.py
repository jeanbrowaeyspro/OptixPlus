"""Contrôles du projet (onglet « Project checks » de Link Checker), sans Qt.

Défauts que FT Optix ne signale pas, ou mal (rubriques des pièges Optix connus) :

- structure (relevée au chargement, ``OptixProject.anomalies``) : fichier inclus absent,
  illisible ou invalide, fichier sans retour à la ligne final (Studio n'ouvre plus le projet),
  ``Id`` en double, nom de type en double ;
- propriété liée (DynamicLink, convertisseur) qui garde une ``ModellingRule`` : valeur figée
  à l'exécution ;
- format de StringFormatter personnalisé (``{0:00}``, ``{0:dd/MM}``…) : seuls les formats
  standard (lettre et précision : ``n1``, ``X8``, ``T``…) sont acceptés par Optix ;
- constante décimale dans une ExpressionEvaluator : la propriété n'est jamais mise à jour ;
- division par une source liée à un tag automate sans protection : division par zéro tant que
  le tag n'est pas lu (avertissement) ;
- tag de type ``Duration`` affiché avec un format numérique (``n0``, ``n1``, ``n2``) ;
- table de traduction dont ``Dimensions`` ne correspond pas au ``Body``, ``TextId`` du projet
  absents de la table (avertissement) ;
- NetLogic sans classe C# de même nom dans ``ProjectFiles/NetSolution`` ;
- module déclaré dans les ``Dependencies`` du ``.optix`` dont aucun objet n'est utilisé
  (avertissement, liste limitée aux modules dont l'objet est reconnaissable sans ambiguïté).

Le contrôle d'expansion des instances de types (recopie de l'arbre du type) n'est pas fait :
un projet enregistré par Studio n'écrit dans une instance que ce qui diffère de son type.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass

from ....common.i18n import tr, tr_noop
from ....common.optix import model
from ....common.optix.model import Node, OptixProject
from ....common.optix.project import read_optix_meta
from ....common.optix.raw import RawLines, localized_parts
from ....common.progress import CancelCheck, ProgressCallback, check_cancel, report
from .project import BrokenLink, LinkStats, analyse

ERROR = "error"
WARNING = "warning"

# Codes des contrôles (en plus des ``model.ANOMALY_*``).
LINKED_MODELLING_RULE = "linked_modelling_rule"
CUSTOM_FORMAT = "custom_format"
DECIMAL_EXPRESSION = "decimal_expression"
DIVISION_BY_TAG = "division_by_tag"
DURATION_FORMAT = "duration_format"
TRANSLATION_DIMENSIONS = "translation_dimensions"
MISSING_TEXT_ID = "missing_text_id"
NETLOGIC_CLASS = "netlogic_class"
UNUSED_MODULE = "unused_module"

#: Catégories proposées dans le filtre de l'onglet (code → libellé à traduire).
CATEGORIES = {
    "structure": tr_noop("Project structure"),
    LINKED_MODELLING_RULE: tr_noop("Linked property with a ModellingRule"),
    CUSTOM_FORMAT: tr_noop("Unsupported StringFormatter format"),
    DECIMAL_EXPRESSION: tr_noop("Decimal constant in an expression"),
    DIVISION_BY_TAG: tr_noop("Division by a PLC tag"),
    DURATION_FORMAT: tr_noop("Duration tag with a numeric format"),
    "translations": tr_noop("Translations"),
    NETLOGIC_CLASS: tr_noop("NetLogic without C# class"),
    UNUSED_MODULE: tr_noop("Unused module"),
}

_STRUCTURE = {
    model.ANOMALY_MISSING_FILE, model.ANOMALY_UNREADABLE, model.ANOMALY_INVALID_YAML,
    model.ANOMALY_NO_FINAL_EOL, model.ANOMALY_DUPLICATE_ID, model.ANOMALY_DUPLICATE_TYPE,
}

#: Types qui lient une propriété à une source (DynamicLink et convertisseurs).
LINK_TYPES = frozenset({
    "DynamicLink", "StringFormatter", "ExpressionEvaluator", "ValueMapConverter", "ConditionalConverter",
    "KeyValueConverter", "LinearConverter",
})

#: Module → types d'objets qui prouvent son usage. Seuls les modules dont l'objet est
#: reconnaissable sans ambiguïté sont contrôlés (``FTOptix.WebUI``, par exemple, est déclaré
#: sans objet propre dans les projets enregistrés par Studio).
MODULE_TYPES = {
    "FTOptix.DataLogger": ("DataLogger",),
    "FTOptix.EventLogger": ("EventLogger",),
    "FTOptix.OPCUAServer": ("OPCUAServer",),
    "FTOptix.SQLiteStore": ("SQLiteStore",),
    "FTOptix.Retentivity": ("RetentivityStorage",),
    "FTOptix.CODESYS": ("CODESYSDriver",),
    "FTOptix.NativeUI": ("NativePresentationEngine",),
}

_PLACEHOLDER = re.compile(r"\{(\d+)(?:,\s*-?\d+)?(?::([^{}]*))?\}")
_STANDARD_FORMAT = re.compile(r"^(?:[A-Za-z]\d{0,2}|sql_identifier|sql_literal)$")
_NUMERIC_FORMAT = re.compile(r"^[nN][0-2]$")
_QUOTED = re.compile(r"\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*'")
_DECIMAL = re.compile(r"(?<![\w.])\d+\.\d+(?![\w.])")
_DIVISOR = re.compile(r"/\s*\{(\d+)\}")
_SOURCE = re.compile(r"^Source(\d+)$")
_TEXT_ID = re.compile(r'"NamespaceIndex"\s*:\s*(\d+)\s*,\s*"TextId"\s*:\s*"((?:[^"\\]|\\.)*)"')
_CLASS = re.compile(r"\bclass\s+([A-Za-z_]\w*)")


@dataclass(frozen=True)
class Issue:
    """Défaut relevé par un contrôle : fichier absolu, ligne (1-based, 0 si sans objet)."""

    severity: str  # ERROR ou WARNING
    code: str
    file: str
    line: int
    path: str  # chemin Studio du nœud concerné, vide si sans objet
    detail: str = ""
    other: str = ""

    @property
    def category(self) -> str:
        if self.code in _STRUCTURE:
            return "structure"
        if self.code in (TRANSLATION_DIMENSIONS, MISSING_TEXT_ID):
            return "translations"
        return self.code


def issue_label(issue: Issue) -> str:
    """Description traduite d'un défaut."""
    d, o = issue.detail, issue.other
    labels = {
        model.ANOMALY_MISSING_FILE: lambda: tr("Included file not found (included from {origin})").format(origin=o),
        model.ANOMALY_UNREADABLE: lambda: tr("Unreadable file: {error}").format(error=d),
        model.ANOMALY_INVALID_YAML: lambda: tr("Invalid YAML, file skipped: {error}").format(error=d),
        model.ANOMALY_NO_FINAL_EOL: lambda: tr(
            "No line break at the end of the file: FT Optix Studio cannot open the project"
        ),
        model.ANOMALY_DUPLICATE_ID: lambda: tr("Id {id} already used at {other}").format(id=d, other=o),
        model.ANOMALY_DUPLICATE_TYPE: lambda: tr("Type name {name} already defined at {other}").format(name=d, other=o),
        LINKED_MODELLING_RULE: lambda: tr(
            "Linked property with ModellingRule {rule}: its value stays frozen at runtime"
        ).format(rule=d),
        CUSTOM_FORMAT: lambda: tr("Custom format {format} not supported by FT Optix").format(format=d),
        DECIMAL_EXPRESSION: lambda: tr(
            "Decimal constant {value} in the expression: the property is never updated (write an integer fraction)"
        ).format(value=d),
        DIVISION_BY_TAG: lambda: tr(
            "Division by {source}, linked to a PLC tag: division by zero until the tag is read"
        ).format(source=d),
        DURATION_FORMAT: lambda: tr("Numeric format {format} on a Duration tag: empty text at runtime").format(format=d),
        TRANSLATION_DIMENSIONS: lambda: tr("Translation table unreadable: {detail}").format(detail=d),
        MISSING_TEXT_ID: lambda: tr("Text key not found in the translation table: {key}").format(key=d),
        NETLOGIC_CLASS: lambda: tr("No C# class {name} in ProjectFiles/NetSolution: the NetLogic does not run").format(
            name=d
        ),
        UNUSED_MODULE: lambda: tr(
            "Module {module} declared in the .optix Dependencies but probably unused"
        ).format(module=d),
    }
    return labels[issue.code]() if issue.code in labels else issue.code


def severity_label(severity: str) -> str:
    return tr("Error") if severity == ERROR else tr("Warning")


class _Checker:
    def __init__(self, project: OptixProject) -> None:
        self.project = project
        self.raw = RawLines()
        self.issues: list[Issue] = []

    def add(self, severity: str, code: str, node: Node | None, detail: str = "", other: str = "",
            line: int = 0, file: str = "") -> None:
        self.issues.append(
            Issue(
                severity,
                code,
                file or (node.file if node is not None else "") or "",
                line or (node.line if node is not None else 0),
                node.studio_path(self.project.name) if node is not None else "",
                detail,
                other,
            )
        )

    # ---- structure -------------------------------------------------------------------
    def structure(self) -> None:
        for anomaly in self.project.anomalies:
            self.issues.append(Issue(ERROR, anomaly.code, anomaly.file, anomaly.line, "", anomaly.detail, anomaly.other))

    # ---- liaisons et convertisseurs ------------------------------------------------------
    def nodes(self, cancel: CancelCheck | None) -> None:
        for i, node in enumerate(self.project.all_nodes):
            if i % 5000 == 0:
                check_cancel(cancel)
            if node.modelling_rule not in (None, "None") and any(
                child.type in LINK_TYPES for child in node.children.values()
            ):
                self.add(ERROR, LINKED_MODELLING_RULE, node, node.modelling_rule)
            if node.type == "StringFormatter":
                self.string_formatter(node)
            elif node.type == "ExpressionEvaluator":
                self.expression(node)

    def _source_link(self, converter: Node, index: str) -> Node | None:
        """DynamicLink de la source ``index`` d'un convertisseur (``ns=7;Source<n>``), s'il y en a un."""
        source = converter.children.get("Source" + index)
        if source is None:
            return None
        return next((c for c in source.children.values() if c.type == "DynamicLink"), None)

    def _source_target(self, converter: Node, index: str) -> Node | None:
        link = self._source_link(converter, index)
        if link is None or not isinstance(link.value, str):
            return None
        target, code, _detail = self.project.resolve(link.value, link.parent)
        return target if code == "ok" else None

    def string_formatter(self, node: Node) -> None:
        fmt = node.children.get("Format")
        if fmt is None:
            return
        text, text_id = localized_parts(self.raw.value_text(fmt))
        for value in {text, text_id}:
            for match in _PLACEHOLDER.finditer(value):
                spec = (match.group(2) or "").strip()
                if not spec:
                    continue
                if not _STANDARD_FORMAT.match(spec):
                    self.add(ERROR, CUSTOM_FORMAT, fmt, match.group(0), line=fmt.value_line or fmt.line)
                elif _NUMERIC_FORMAT.match(spec):
                    target = self._source_target(node, match.group(1))
                    if target is not None and target.datatype == "Duration":
                        self.add(ERROR, DURATION_FORMAT, fmt, match.group(0), line=fmt.value_line or fmt.line)

    def expression(self, node: Node) -> None:
        expr = node.children.get("Expression")
        if expr is None:
            return
        text = self.raw.value_text(expr).strip().strip("\"'")
        bare = _QUOTED.sub("", text)
        line = expr.value_line or expr.line
        for match in _DECIMAL.finditer(bare):
            self.add(ERROR, DECIMAL_EXPRESSION, expr, match.group(0), line=line)
            break
        for match in _DIVISOR.finditer(bare):
            link = self._source_link(node, match.group(1))
            if link is not None and isinstance(link.value, str) and _is_tag_path(self.project, link):
                self.add(WARNING, DIVISION_BY_TAG, expr, "{" + match.group(1) + "}", line=line)

    # ---- traductions ----------------------------------------------------------------
    def translations(self) -> None:
        keys: set[str] | None = None
        for node in self.project.all_nodes:
            if node.type != "LocalizationDictionary":
                continue
            block = self.raw.value_block(node)
            if not block:
                continue
            try:
                table = json.loads(block)
            except ValueError:
                continue  # écriture hors JSON (valeurs YAML) : non contrôlée
            dims, body = table.get("Dimensions"), table.get("Body")
            if not (isinstance(dims, list) and len(dims) == 2 and isinstance(body, list)):
                continue
            rows, cols = dims
            line = node.value_line or node.line
            if not isinstance(cols, int) or cols <= 0 or len(body) % cols:
                self.add(ERROR, TRANSLATION_DIMENSIONS, node, tr(
                    "{count} values in Body, not a multiple of the {cols} columns of Dimensions"
                ).format(count=len(body), cols=cols), line=line)
                continue
            if rows * cols != len(body):
                self.add(ERROR, TRANSLATION_DIMENSIONS, node, tr(
                    "Dimensions [{rows},{cols}] but Body has {actual} rows"
                ).format(rows=rows, cols=cols, actual=len(body) // cols), line=line)
            keys = (keys or set()) | {str(v) for v in body[cols::cols]}
        if keys is not None:
            self.text_ids(keys)

    def text_ids(self, keys: set[str]) -> None:
        meta = read_optix_meta(self.project.folder)
        namespace = meta.namespace_index
        if namespace is None:
            return  # index du projet inconnu : impossible de distinguer les textes des modules
        seen: set[str] = set()
        files = sorted({n.file for n in self.project.all_nodes if n.file})
        for path in files:
            for number, text in enumerate(self.raw.lines(path), start=1):
                if '"TextId"' not in text:
                    continue
                for match in _TEXT_ID.finditer(text):
                    if int(match.group(1)) != namespace:
                        continue
                    try:
                        key = json.loads('"' + match.group(2) + '"')
                    except ValueError:
                        continue
                    if key not in keys and key not in seen:
                        seen.add(key)
                        self.add(WARNING, MISSING_TEXT_ID, None, key, line=number, file=path)

    # ---- NetLogic --------------------------------------------------------------------------
    def netlogic(self) -> None:
        folder = os.path.join(self.project.folder, "ProjectFiles", "NetSolution")
        classes = _cs_classes(folder)
        if classes is None:
            return
        for node in self.project.all_nodes:
            is_logic = node.type == "NetLogic" if node.supertype is None else node.supertype == "NetLogic"
            if is_logic and node.name not in classes:
                self.add(ERROR, NETLOGIC_CLASS, node, node.name)

    # ---- dépendances --------------------------------------------------------------------
    def dependencies(self) -> None:
        meta = read_optix_meta(self.project.folder)
        if not meta.dependencies:
            return
        used = {n.type for n in self.project.all_nodes} | {n.supertype for n in self.project.all_nodes}
        optix = _optix_file(self.project.folder)
        for dep in meta.dependencies:
            types = MODULE_TYPES.get(dep.module)
            if types and not any(t in used for t in types):
                self.add(WARNING, UNUSED_MODULE, None, dep.module, line=dep.line, file=optix)


def _is_tag_path(project: OptixProject, link: Node) -> bool:
    """Le lien vise un tag d'un pilote de communication (``CommDrivers``)."""
    if "/CommDrivers/" in link.value:
        return True
    target, code, _detail = project.resolve(link.value, link.parent)
    return code == "ok" and "/CommDrivers/" in target.path()


def _cs_classes(folder: str) -> set[str] | None:
    """Noms des classes C# des ``.cs`` du dossier (sous-dossiers compris, hors bin/obj) ; None sans ``.cs``."""
    if not os.path.isdir(folder):
        return None
    classes: set[str] = set()
    found = False
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if d.lower() not in ("bin", "obj", ".vs")]
        for name in files:
            if not name.lower().endswith(".cs"):
                continue
            found = True
            try:
                with open(os.path.join(root, name), encoding="utf-8-sig", errors="replace") as fh:
                    classes.update(_CLASS.findall(fh.read()))
            except OSError:
                continue
    return classes if found else None


def _optix_file(folder: str) -> str:
    try:
        names = sorted(f for f in os.listdir(folder) if f.lower().endswith(".optix"))
    except OSError:
        return ""
    return os.path.join(folder, names[0]) if names else ""


def run_checks(
    project: OptixProject, progress: ProgressCallback | None = None, cancel: CancelCheck | None = None
) -> list[Issue]:
    """Tous les contrôles du projet chargé, triés par gravité puis fichier et ligne."""
    checker = _Checker(project)
    steps = (checker.structure, lambda: checker.nodes(cancel), checker.translations, checker.netlogic,
             checker.dependencies)
    phase = tr("Checking the project")
    for i, step in enumerate(steps):
        check_cancel(cancel)
        report(progress, phase, "", i, len(steps))
        step()
    report(progress, phase, "", len(steps), len(steps))
    return sorted(checker.issues, key=lambda x: (x.severity != ERROR, x.file, x.line))


def analyse_with_checks(
    folder: str, progress: ProgressCallback | None = None, cancel: CancelCheck | None = None
) -> tuple[OptixProject, list[BrokenLink], LinkStats, list[Issue]]:
    """Analyse complète de Link Checker : liens cassés (``project.analyse``) puis contrôles du projet."""
    project, broken, stats = analyse(folder, progress, cancel)
    return project, broken, stats, run_checks(project, progress, cancel)
