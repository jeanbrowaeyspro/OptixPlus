"""Projets FT Optix minimaux écrits à la demande pour les tests des contrôles.

``make_project(tmp_path, {"UI/UI.yaml": "...", ...})`` écrit le ``.optix``, le YAML racine
``Nodes/<nom>.yaml`` qui inclut chaque fichier donné (dans l'ordre), puis les fichiers eux-mêmes
(fins de ligne CRLF, retour à la ligne final ajouté sauf ``final_eol=False``).
"""

from __future__ import annotations

from pathlib import Path


def optix_text(name: str, dependencies: dict[int, str] | None = None, namespace: int | None = None) -> str:
    lines = [
        "Project:",
        f" Name: {name}",
        " GUID: 0123456789abcdef0123456789abcdef",
        " ProductVersion: 1.6",
    ]
    if namespace is not None:
        lines.append(f" ProjectNamespaceIndex: {namespace}")
    if dependencies:
        lines.append(" Dependencies:")
        for index, module in dependencies.items():
            lines += [f"  {index}:", f"   Uri: urn:{module}", f"   Module: {module}", "   Version: 1.6.0.0"]
    lines += [" Nodes:", f" - File: Nodes/{name}.yaml"]
    return "\r\n".join(lines) + "\r\n"


def write(path: Path, text: str, final_eol: bool = True) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = text.replace("\r\n", "\n").rstrip("\n").replace("\n", "\r\n")
    path.write_bytes((text + ("\r\n" if final_eol else "")).encode("utf-8"))


def make_project(
    tmp_path: Path,
    files: dict[str, str],
    name: str = "Mini",
    dependencies: dict[int, str] | None = None,
    namespace: int | None = None,
    no_final_eol: tuple[str, ...] = (),
    extra_includes: tuple[str, ...] = (),
) -> Path:
    """Écrit le projet dans ``tmp_path / name`` et renvoie son dossier.

    ``extra_includes`` : fichiers inclus par la racine sans être écrits (fichier absent)."""
    folder = tmp_path / name
    write(folder / f"{name}.optix", optix_text(name, dependencies, namespace))
    includes = [*files, *extra_includes]
    root = f"Name: {name}\nType: ProjectFolder\nChildren:\n" + "".join(f"- File: {rel}\n" for rel in includes)
    write(folder / "Nodes" / f"{name}.yaml", root)
    for rel, text in files.items():
        write(folder / "Nodes" / rel, text, final_eol=rel not in no_final_eol)
    return folder
