"""Modèle commun d'un projet FT Optix : arbre des nœuds chargé depuis les YAML.

Un projet Optix est un dossier contenant ``<Nom>.optix`` et un sous-dossier ``Nodes/`` dont
les YAML décrivent l'arbre des nœuds. Chaque nœud a un ``Name``, un ``Type`` (ou
``Supertype`` pour un type du projet), des ``Children`` et parfois une ``Value``. Les
liens dynamiques sont des enfants de type ``DynamicLink`` dont la ``Value`` est un chemin
absolu (``/Objects/<Projet>/…``) ou relatif (``../..``).

Ce module ne dépend d'aucun outil : il sert au Contrôle de liens, aux statistiques, etc.

Particularités du chargement (repris de Link Checker) :
- construction de l'arbre **itérative** (pas de dépassement de la pile de récursion sur
  les projets très profonds) ;
- progression calculée sur les fichiers **réellement inclus** (``File:``), découverts au
  fil du chargement, et non sur tous les ``.yaml`` du dossier ;
- chargement annulable ;
- nom du projet lu dans le bloc ``Project:`` du ``.optix`` ;
- lecture directe par ``common.optix.tree`` ; repli sur PyYAML pour un fichier hors du
  format généré par FT Optix ;
- un fichier inclus absent, illisible ou invalide n'arrête pas le chargement : il est relevé
  dans ``anomalies`` avec les autres défauts de structure (fichier sans retour à la ligne final,
  ``Id`` en double, nom de type en double). Seul le YAML racine illisible lève ``ProjectError``.

Résolution des chemins (``resolve``) : un pointeur (``NodePointer``, ``Alias``…) dont la valeur
est un chemin absolu fixe est suivi ; un alias ``{Nom}`` est cherché parmi les ancêtres de
l'origine (nœud ``Nom``, sinon nœud unique de ce nom dans le projet), ``{Window}`` est la
fenêtre qui contient l'origine, sinon la seule fenêtre du projet. Ce qui reste inconnu sans
exécution (``{Session}``, ``{Item}``, pointeur sans valeur fixe…) est « non vérifiable », de
même qu'un chemin qui échoue **après** un pointeur ou un alias suivi (sa valeur peut changer à
l'exécution).
"""

from __future__ import annotations

import logging
import os
import re
from collections import deque
from dataclasses import dataclass

import yaml

from ..i18n import tr
from ..progress import CancelCheck, ProgressCallback, check_cancel, report
from .project import ProjectError, project_folder, read_project_meta  # noqa: F401
from .text import split_lines
from .tree import RawNode, Unsupported, read_nodes

Loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
log = logging.getLogger("optixplus.optix.model")

POINTER_DATATYPES = ("NodeId", "NodePointer", "VariablePointer")
POINTER_TYPES = ("NodePointer", "Alias")

# Codes de résolution d'un chemin (``OptixProject.resolve``).
REASON_MISSING = "missing"  # segment introuvable
REASON_ABOVE_ROOT = "above_root"  # remonte au-dessus de la racine
REASON_INDEX = "index"  # indice absent d'un tableau de structures (enfants nommés par l'indice)
# Chemins non vérifiables, comptés à part.
SKIP_ALIAS = "alias"
SKIP_BUILTIN = "builtin"
SKIP_POINTER = "pointer"

# Anomalies de structure relevées au chargement (``OptixProject.anomalies``).
ANOMALY_MISSING_FILE = "missing_file"  # fichier inclus (``- File:``) absent
ANOMALY_UNREADABLE = "unreadable"  # fichier illisible (droits, encodage)
ANOMALY_INVALID_YAML = "invalid_yaml"  # YAML invalide
ANOMALY_NO_FINAL_EOL = "no_final_eol"  # pas de retour à la ligne final : Studio n'ouvre plus le projet
ANOMALY_DUPLICATE_ID = "duplicate_id"  # même ``Id`` sur plusieurs nœuds
ANOMALY_DUPLICATE_TYPE = "duplicate_type"  # même nom pour plusieurs types du projet

_NS_PREFIX = re.compile(r"^ns=\d+;")
_INDEX_PREFIX = re.compile(r"^\d+:")
_ARRAY = re.compile(r"^(.*?)\[(\d+)\]$")
_ALIAS = re.compile(r"^\{([A-Za-z_][A-Za-z0-9_]*)\}$")
_MAX_POINTER_DEPTH = 8  # pointeurs suivis en chaîne au plus (garde contre les boucles)


@dataclass(frozen=True)
class Anomaly:
    """Défaut de structure d'un projet : ``code`` (ANOMALY_*), fichier (absolu), ligne (1-based, 0 si sans objet)."""

    code: str
    file: str
    line: int = 0
    detail: str = ""  # Id, nom de type, message d'erreur…
    other: str = ""  # autre emplacement (fichier:ligne) du doublon, ou fichier qui inclut le fichier absent


class Node:
    __slots__ = (
        "name", "type", "supertype", "datatype", "value", "children", "parent",
        "file", "line", "end_line", "value_line", "id", "modelling_rule", "_path",
    )

    def __init__(self, name: str, parent: Node | None, file: str | None) -> None:
        self.name = name
        self.type: str | None = None
        self.supertype: str | None = None
        self.datatype: str | None = None
        self.id: str | None = None
        self.modelling_rule: str | None = None
        self.value = None
        self.children: dict[str, Node] = {}
        self.parent = parent
        self.file = file  # YAML qui déclare ce nœud
        self.line = 0  # ligne (1-based) du « - Name: »
        self.end_line = 0  # ligne exclusive de fin du bloc
        self.value_line = 0  # ligne (1-based) de la clé Value
        self._path: str | None = None

    def path(self) -> str:
        """Chemin absolu, calculé une fois (utilisé intensivement par les suggestions)."""
        if self._path is None:
            parts = []
            node: Node | None = self
            while node is not None:
                parts.append(node.name)
                node = node.parent
            self._path = "/" + "/".join(reversed(parts))
        return self._path

    def studio_path(self, project_name: str) -> str:
        """Chemin tel qu'on le parcourt dans l'arborescence de Studio (sans /Objects/<Projet>)."""
        p = self.path()
        prefix = "/Objects/" + project_name + "/"
        return p[len(prefix):] if p.startswith(prefix) else p


class _FileProblem(Exception):
    """Fichier inclus inutilisable : ``code`` (ANOMALY_*), message, ligne (0 si sans objet)."""

    def __init__(self, code: str, detail: str, line: int = 0) -> None:
        super().__init__(detail)
        self.code, self.detail, self.line = code, detail, line


def _is_structure_array(node: Node) -> bool:
    """Tableau de structures : ses éléments sont des enfants nommés par leur indice (``0``, ``1``…)."""
    return any(name.isdigit() for name in node.children)


class OptixProject:
    """Arbre des nœuds d'un projet ; construit par ``load()``."""

    def __init__(self, folder: str) -> None:
        self.folder = project_folder(folder)
        self.name, root = read_project_meta(self.folder)
        self.nodes_dir = os.path.join(self.folder, "Nodes")
        self._root_hint = root
        self.objects = Node("Objects", None, None)
        self.all_nodes: list[Node] = []
        self.types_by_name: dict[str, Node] = {}
        self.by_name: dict[str, list[Node]] = {}
        self.files_loaded = 0
        self.pyyaml_files = 0  # fichiers relus par PyYAML (format inhabituel)
        self.anomalies: list[Anomaly] = []

    # ---- chargement ------------------------------------------------------------
    def _root_file(self) -> str:
        if self._root_hint:
            candidate = os.path.normpath(os.path.join(self.folder, self._root_hint))
            if os.path.isfile(candidate):
                return candidate
        candidate = os.path.join(self.nodes_dir, self.name + ".yaml")
        if os.path.isfile(candidate):
            return candidate
        yamls = sorted(f for f in os.listdir(self.nodes_dir) if f.lower().endswith(".yaml"))
        if not yamls:
            raise ProjectError(tr("No root YAML file in {folder}").format(folder=self.nodes_dir))
        return os.path.join(self.nodes_dir, yamls[0])

    def load(self, progress: ProgressCallback | None = None, cancel: CancelCheck | None = None) -> Self:
        """Charge tous les fichiers inclus. Les inclusions (``File:``) sont mises en file et
        chargées ensuite : le total affiché est « chargés + en attente », donc exact.

        Un fichier inclus absent ou illisible est relevé dans ``anomalies`` et le chargement
        continue ; le YAML racine illisible lève ``ProjectError``."""
        root = self._root_file()
        # (fichier, nœud parent, fichier qui l'inclut, ligne de l'inclusion)
        pending: deque[tuple[str, Node, str, int]] = deque([(root, self.objects, "", 0)])
        phase = tr("Loading project files")
        while pending:
            check_cancel(cancel)
            path, parent, origin, origin_line = pending.popleft()
            self.files_loaded += 1
            rel = os.path.relpath(path, self.nodes_dir)
            report(progress, phase, rel, self.files_loaded, self.files_loaded + len(pending))
            try:
                node = self._load_file(path, parent, pending)
            except _FileProblem as problem:
                if path == root:
                    raise ProjectError(
                        tr("Cannot read {file}: {error}").format(file=path, error=problem.detail)
                    ) from problem
                self.anomalies.append(
                    Anomaly(problem.code, path, problem.line, problem.detail, f"{origin}:{origin_line}" if origin else "")
                )
                continue
            if node is not None:
                parent.children[node.name] = node
        self._find_duplicates()
        return self

    def _load_file(self, path: str, parent: Node, pending: deque) -> Node | None:
        try:
            with open(path, "rb") as fh:
                data = fh.read()
        except FileNotFoundError as exc:
            raise _FileProblem(ANOMALY_MISSING_FILE, str(exc)) from exc
        except OSError as exc:
            raise _FileProblem(ANOMALY_UNREADABLE, str(exc)) from exc
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise _FileProblem(ANOMALY_UNREADABLE, str(exc)) from exc
        # Même texte qu'une lecture en mode texte (fins de ligne universelles).
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        if data and not split_lines(data).final_eol:
            # Fichier lisible, mais FT Optix Studio ne l'ouvre pas : relevé, chargement poursuivi.
            self.anomalies.append(Anomaly(ANOMALY_NO_FINAL_EOL, path, text.count("\n") + 1))
        try:
            raw = read_nodes(text)
        except Unsupported as exc:
            # Construction YAML hors du format généré par FT Optix : lecture complète par PyYAML.
            log.info("Lecture de %s par PyYAML (%s)", path, exc)
            self.pyyaml_files += 1
            try:
                return self._load_with_pyyaml(text, parent, path, pending)
            except yaml.YAMLError as yaml_exc:
                mark = getattr(yaml_exc, "problem_mark", None)
                line = mark.line + 1 if mark is not None else 0
                raise _FileProblem(ANOMALY_INVALID_YAML, str(yaml_exc).splitlines()[0], line) from yaml_exc
        return self._build_from_raw(raw, parent, path, pending)

    def _find_duplicates(self) -> None:
        """``Id`` et noms de types présents plusieurs fois (relevés dans ``anomalies``)."""
        ids: dict[str, Node] = {}
        for node in self.all_nodes:
            if not node.id:
                continue
            first = ids.setdefault(node.id, node)
            if first is not node:
                self.anomalies.append(
                    Anomaly(ANOMALY_DUPLICATE_ID, node.file or "", node.line, node.id, f"{first.file}:{first.line}")
                )
        for name, nodes in self.by_name.items():
            types = [n for n in nodes if n.supertype is not None]
            for node in types[1:]:
                self.anomalies.append(
                    Anomaly(ANOMALY_DUPLICATE_TYPE, node.file or "", node.line, name, f"{types[0].file}:{types[0].line}")
                )

    def _register(self, node: Node) -> None:
        self.all_nodes.append(node)
        self.by_name.setdefault(node.name, []).append(node)
        if node.supertype is not None:
            self.types_by_name.setdefault(node.name, node)

    def _build_from_raw(self, raw: list[RawNode], parent: Node, file: str, pending: deque) -> Node | None:
        """Même arbre que ``_build``, à partir de la lecture directe (``common.optix.tree``)."""
        result: Node | None = None
        created: list[Node | None] = []
        for record in raw:
            if record.parent == -1:
                owner, is_root = parent, True
            else:
                owner, is_root = created[record.parent], False
                if owner is None:  # parent inclus d'un autre fichier ou ignoré (Class)
                    created.append(None)
                    continue
            if record.file is not None and record.name is None:
                sub = os.path.normpath(os.path.join(os.path.dirname(file), record.file))
                pending.append((sub, owner, file, record.line))
                created.append(None)
                continue
            if record.klass is not None and record.klass != "Method":
                created.append(None)
                continue
            name = _NS_PREFIX.sub("", record.name if record.name is not None else "?")
            node = Node(name, owner, file)
            node.line = record.line
            node.end_line = record.end_line
            node.type = record.type
            node.supertype = record.supertype
            node.datatype = record.datatype
            node.id = record.id
            node.modelling_rule = record.modelling_rule
            if record.has_value:
                node.value_line = record.value_line
                node.value = record.value
            self._register(node)
            if is_root:
                result = node
            else:
                owner.children[name] = node
            created.append(node)
        return result

    def _load_with_pyyaml(self, text: str, parent: Node, path: str, pending: deque) -> Node | None:
        loader = Loader(text)
        try:
            ynode = loader.get_single_node()
            return self._build(ynode, loader, parent, path, pending)
        finally:
            loader.dispose()

    @staticmethod
    def _items(mapping: yaml.MappingNode) -> dict:
        return {k.value: v for k, v in mapping.value}

    @staticmethod
    def _scalar(loader, ynode):
        try:
            return loader.construct_object(ynode, deep=True)
        except Exception:
            return ynode.value

    def _build(self, root_ynode, loader, parent: Node, file: str, pending: deque) -> Node | None:
        """Construit l'arbre d'un fichier sans récursion (pile explicite)."""
        result: Node | None = None
        stack: list[tuple[object, Node, bool]] = [(root_ynode, parent, True)]
        while stack:
            ynode, owner, is_root = stack.pop()
            if not isinstance(ynode, yaml.MappingNode):
                continue
            items = self._items(ynode)
            if "File" in items and "Name" not in items:
                sub = os.path.normpath(os.path.join(os.path.dirname(file), str(items["File"].value)))
                pending.append((sub, owner, file, ynode.start_mark.line + 1))
                continue
            if "Class" in items and items["Class"].value != "Method":
                continue
            raw_name = str(items["Name"].value) if "Name" in items else "?"
            name = _NS_PREFIX.sub("", raw_name)
            node = Node(name, owner, file)
            node.line = ynode.start_mark.line + 1
            node.end_line = ynode.end_mark.line + 1
            node.type = items["Type"].value if "Type" in items else None
            node.supertype = items["Supertype"].value if "Supertype" in items else None
            node.datatype = items["DataType"].value if "DataType" in items else None
            node.id = items["Id"].value if "Id" in items else None
            node.modelling_rule = items["ModellingRule"].value if "ModellingRule" in items else None
            if "Value" in items:
                vnode = items["Value"]
                node.value_line = vnode.start_mark.line + 1
                node.value = self._scalar(loader, vnode) if isinstance(vnode, yaml.ScalarNode) else None
            self._register(node)
            if is_root:
                result = node
            else:
                owner.children[name] = node
            children = items.get("Children")
            if isinstance(children, yaml.SequenceNode):
                # Ordre inverse sur la pile : les enfants sont insérés dans l'ordre du fichier.
                for child in reversed(children.value):
                    stack.append((child, node, False))
        return result

    # ---- types -----------------------------------------------------------------------
    def type_chain(self, node: Node) -> list[Node]:
        chain = []
        type_name = node.type if node.supertype is None else node.supertype
        seen: set[str] = set()
        while type_name in self.types_by_name and type_name not in seen:
            seen.add(type_name)
            type_node = self.types_by_name[type_name]
            chain.append(type_node)
            type_name = type_node.supertype
        return chain

    def base_type(self, node: Node) -> str:
        """Type natif d'Optix auquel aboutit la chaîne des types du projet (``Window``, ``Label``…)."""
        chain = self.type_chain(node)
        if chain:
            return chain[-1].supertype or ""
        return (node.type if node.supertype is None else node.supertype) or ""

    def child(self, node: Node, segment: str) -> Node | None:
        if segment in node.children:
            return node.children[segment]
        for type_node in self.type_chain(node):
            if segment in type_node.children:
                return type_node.children[segment]
        return None

    # ---- résolution --------------------------------------------------------------
    def _is_builtin(self, path: str) -> bool:
        if "/Commands/" in path or path.startswith(("/Objects/RetainedAlarms", "/Types/", "/Objects/Server", "/Objects/CoreContext")):
            return True
        # /Objects/Users est interne, sauf si le chemin passe par le projet lui-même. La
        # comparaison porte sur des segments entiers (l'outil d'origine cherchait le nom
        # comme sous-chaîne : un projet « IHM » était trouvé dans « IHM_Ligne2 »).
        return path.startswith("/Objects/Users") and self.name not in path.split("/")

    @staticmethod
    def is_pointer(node: Node) -> bool:
        return node.datatype in POINTER_DATATYPES or node.type in POINTER_TYPES

    def pointer_target(self, node: Node, _depth: int = 0) -> Node | None:
        """Nœud visé par un pointeur à valeur fixe (chemin absolu, sans liaison), sinon None."""
        value = node.value
        if not isinstance(value, str) or not value.startswith("/") or "{" in value or _depth >= _MAX_POINTER_DEPTH:
            return None
        if any(c.type == "DynamicLink" for c in node.children.values()):
            return None  # valeur liée : connue à l'exécution seulement
        target, code, _detail = self.resolve(value, self.objects, _depth=_depth + 1)
        return target if code == "ok" else None

    def _alias_base(self, name: str, origin: Node, depth: int) -> Node | None:
        """Nœud désigné par l'alias ``{name}`` vu depuis ``origin``, s'il est connu sans exécution."""
        if name == "Window":
            node: Node | None = origin
            while node is not None:
                if self.base_type(node) == "Window":
                    return node
                node = node.parent
            windows = [n for n in self.types_by_name.values() if self.base_type(n) == "Window"]
            return windows[0] if len(windows) == 1 else None
        found: Node | None = None
        node = origin
        while node is not None and found is None:
            found = self.child(node, name)
            node = node.parent
        if found is None:
            candidates = self.by_name.get(name, [])
            found = candidates[0] if len(candidates) == 1 else None
        if found is not None and self.is_pointer(found):
            return self.pointer_target(found, depth)
        return found

    def resolve(self, path: str, origin: Node, _depth: int = 0) -> tuple[Node | None, str, str]:
        """(nœud ou None, code, détail). Codes : ``ok``, SKIP_*, REASON_MISSING, REASON_ABOVE_ROOT, REASON_INDEX."""
        p = path.strip()
        base: Node | None = None
        if p.startswith("{"):
            head, _sep, rest = p.partition("/")
            match = _ALIAS.match(head.split("@")[0])
            if match is None or "{" in rest:
                return None, SKIP_ALIAS, ""
            base = self._alias_base(match.group(1), origin, _depth)
            if base is None:
                return None, SKIP_ALIAS, ""
            node, code, detail = self._walk(base, rest.split("/"), base, _depth)
            # Après un alias, un échec n'est pas sûr (l'alias peut viser autre chose à l'exécution).
            return (node, code, detail) if code in ("ok", SKIP_BUILTIN) else (None, SKIP_ALIAS, "")
        if "{" in p:
            return None, SKIP_ALIAS, ""
        if self._is_builtin(p):
            return None, SKIP_BUILTIN, ""
        if p.startswith("/"):
            segments = p.strip("/").split("/")
            if segments and segments[0] == "Objects":
                segments = segments[1:]
            return self._walk(self.objects, segments, origin, _depth)
        return self._walk(origin, p.split("/"), origin, _depth)

    def _walk(self, current: Node, segments: list[str], origin: Node, depth: int) -> tuple[Node | None, str, str]:
        followed = False  # un pointeur à valeur fixe a été suivi
        for raw in segments:
            segment = raw.split("@")[0]
            if segment in ("", "."):
                continue
            if current is not origin and self.is_pointer(current) and segment != "..":
                target = self.pointer_target(current, depth)
                if target is None:
                    return None, SKIP_POINTER, ""
                current, followed = target, True
            if segment == "..":
                if current.parent is None:
                    return (None, SKIP_POINTER, "") if followed else (None, REASON_ABOVE_ROOT, "")
                current = current.parent
                continue
            segment = _INDEX_PREFIX.sub("", segment)
            index = None
            match = _ARRAY.match(segment)
            if match:
                segment, index = match.group(1), match.group(2)
            nxt = self.child(current, segment)
            if nxt is None:
                if followed:
                    return None, SKIP_POINTER, ""
                if segment.isdigit() and _is_structure_array(current):
                    return None, REASON_INDEX, segment
                return None, REASON_MISSING, segment
            current = nxt
            if index is not None:
                element = self.child(current, index)
                if element is not None:
                    current = element
                elif _is_structure_array(current):
                    # Tableau de structures : ses éléments sont des enfants nommés par l'indice réel.
                    if followed:
                        return None, SKIP_POINTER, ""
                    return None, REASON_INDEX, f"{segment}[{index}]"
                # Tableau de scalaires (``Var[i]``) : pas d'enfant par indice, rien à vérifier.
        return current, "ok", ""

    # ---- chemins -------------------------------------------------------------------
    @staticmethod
    def relative_path(origin: Node, target: Node) -> str:
        """Chemin relatif Optix de ``origin`` vers ``target`` (``..`` = parent de origin)."""
        o = origin.path().strip("/").split("/")
        t = target.path().strip("/").split("/")
        k = 0
        while k < min(len(o), len(t)) and o[k] == t[k]:
            k += 1
        ups = len(o) - k
        rest = t[k:]
        if ups == 0:
            return "/".join(["."] + rest) if rest else "."
        return "/".join([".."] * ups + rest)

    def screen_of(self, node: Node) -> str:
        segments = node.studio_path(self.name).split("/")
        if len(segments) >= 3 and segments[0] == "UI" and segments[1] in (
            "Screens", "Parents", "Dialogs", "BaseControls", "Menus",
        ):
            return "/".join(segments[:3])
        return "/".join(segments[:2]) if len(segments) >= 2 else node.studio_path(self.name)
