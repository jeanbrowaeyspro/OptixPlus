"""Construit OptixPlus : application installée (installateur Inno Setup) et exécutable portable.

Usage :
    .venv\\Scripts\\python tools\\build.py                  # installateur + portable
    .venv\\Scripts\\python tools\\build.py --no-installer   # application (onedir) seule
    .venv\\Scripts\\python tools\\build.py --no-portable    # sans l'exécutable portable
    .venv\\Scripts\\python tools\\build.py --notes 1.0.0    # notes de version (section du CHANGELOG)
    .venv\\Scripts\\python tools\\build.py --no-startup-test  # sans l'essai de démarrage du paquet

Résultats dans ``dist/`` : ``OptixPlus/`` (l'application), ``OptixPlus-Setup-X.Y.Z.exe``,
``OptixPlus-Portable-X.Y.Z.exe`` (mode découverte, un seul fichier) et un ``.sha256`` pour
chacun. Le même script sert à ``publier.cmd`` (publication depuis le poste de développement) et
au workflow de secours ``release.yml``.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
PACKAGE = SRC / "optixplus"
BUILD = ROOT / "build"
DIST = ROOT / "dist"
BUILD_INFO = PACKAGE / "_build_info.py"
EMBEDDED_CHANGELOG = PACKAGE / "resources" / "CHANGELOG.md"

sys.path.insert(0, str(SRC))
from optixplus.update import changelog  # noqa: E402
from optixplus.version import APP_NAME, ORGANIZATION, __version__  # noqa: E402

ISCC_CANDIDATES = [
    Path(os.environ.get("ISCC", "")),
    Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe",
    Path(os.environ.get("ProgramFiles(x86)", "")) / "Inno Setup 6" / "ISCC.exe",
    Path(os.environ.get("ProgramFiles", "")) / "Inno Setup 6" / "ISCC.exe",
]


def log(message: str) -> None:
    print(f"[build] {message}", flush=True)


def version_tuple(version: str) -> tuple[int, int, int, int]:
    core = version.split("-")[0].split("+")[0]
    major, minor, patch = (int(p) for p in core.split("."))
    return major, minor, patch, 0


def write_version_info() -> Path:
    """Informations de version Windows (propriétés du fichier .exe)."""
    numbers = version_tuple(__version__)
    text = f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers}, mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040C04B0', [
      StringStruct('CompanyName', {ORGANIZATION!r}),
      StringStruct('FileDescription', {APP_NAME + ' - Boîte à outils FactoryTalk Optix'!r}),
      StringStruct('FileVersion', {__version__!r}),
      StringStruct('InternalName', {APP_NAME!r}),
      StringStruct('LegalCopyright', {'© ' + str(datetime.date.today().year) + ' ' + ORGANIZATION!r}),
      StringStruct('OriginalFilename', {APP_NAME + '.exe'!r}),
      StringStruct('ProductName', {APP_NAME!r}),
      StringStruct('ProductVersion', {__version__!r})])]),
    VarFileInfo([VarStruct('Translation', [0x040C, 1200])])
  ]
)
"""
    BUILD.mkdir(exist_ok=True)
    path = BUILD / "version_info.txt"
    path.write_text(text, encoding="utf-8")
    return path


def prepare_sources(portable: bool = False) -> None:
    """Date de build, marque « portable » et CHANGELOG embarqués (retirés après la construction)."""
    BUILD_INFO.write_text(
        f'BUILD_DATE = "{datetime.date.today().isoformat()}"\nPORTABLE = {portable}\n', encoding="utf-8"
    )
    shutil.copyfile(ROOT / "CHANGELOG.md", EMBEDDED_CHANGELOG)


def clean_sources() -> None:
    BUILD_INFO.unlink(missing_ok=True)
    EMBEDDED_CHANGELOG.unlink(missing_ok=True)


def run_pyinstaller(portable_name: str = "") -> Path:
    log(f"PyInstaller {portable_name or APP_NAME} {__version__}")
    env = {**os.environ, "OPTIXPLUS_PORTABLE": portable_name}
    subprocess.run(
        [
            sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
            "--distpath", str(DIST), "--workpath", str(BUILD / "pyinstaller"),
            str(ROOT / "installer" / "OptixPlus.spec"),
        ],
        check=True,
        cwd=ROOT,
        env=env,
    )
    if portable_name:
        exe = DIST / f"{portable_name}.exe"
        if not exe.is_file():
            raise SystemExit("exécutable portable absent après PyInstaller")
        return exe
    app_dir = DIST / APP_NAME
    if not (app_dir / f"{APP_NAME}.exe").is_file():
        raise SystemExit("exécutable absent après PyInstaller")
    return app_dir


def find_iscc() -> Path:
    for candidate in ISCC_CANDIDATES:
        if candidate.name == "ISCC.exe" and candidate.is_file():
            return candidate
    raise SystemExit("Inno Setup 6 (ISCC.exe) introuvable : winget install JRSoftware.InnoSetup")


def run_inno_setup(app_dir: Path) -> Path:
    iscc = find_iscc()
    log(f"Inno Setup ({iscc})")
    numeric = ".".join(str(n) for n in version_tuple(__version__))
    subprocess.run(
        [
            str(iscc), "/Q",
            f"/DAppVersion={__version__}",
            f"/DAppVersionNumeric={numeric}",
            f"/DSourceDir={app_dir}",
            f"/DOutputDir={DIST}",
            str(ROOT / "installer" / "OptixPlus.iss"),
        ],
        check=True,
        cwd=ROOT,
    )
    setup = DIST / f"{APP_NAME}-Setup-{__version__}.exe"
    if not setup.is_file():
        raise SystemExit("installateur absent après Inno Setup")
    return setup


STARTUP_MARKER = "Fin : Démarrage jusqu'à la fenêtre prête"
STARTUP_TIMEOUT = 60.0  # le premier lancement d'un exe neuf peut durer 16 s (analyse de Windows Defender)
STARTUP_STAY_ALIVE = 4.0


def kill_tree(process: subprocess.Popen) -> None:
    """Arrête le processus et ses enfants (le portable lance un processus fils)."""
    subprocess.run(
        ["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True, check=False
    )
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()


def startup_test(package: Path) -> None:
    """Essai de démarrage du paquet construit, sans aucune fenêtre visible.

    Le paquet (dossier ou exécutable portable) est copié dans un dossier temporaire propre, puis
    lancé avec la plateforme Qt « offscreen » (« minimal » est élaguée du paquet), des
    ``APPDATA`` / ``LOCALAPPDATA`` temporaires et une clé d'instance unique propre à l'essai.
    Preuve de démarrage : processus vivant après quelques secondes, journal de l'application
    créé et contenant la fin du démarrage, aucune erreur (ni journal de démarrage, ni ligne
    d'erreur, ni sortie d'erreur). Le processus est ensuite arrêté.
    """
    label = "portable" if package.is_file() else "dossier"
    log(f"Essai de démarrage ({label})")
    work = Path(tempfile.mkdtemp(prefix="optixplus-demarrage-"))
    process: subprocess.Popen | None = None
    try:
        if package.is_file():
            exe = work / "app" / package.name
            exe.parent.mkdir()
            shutil.copy2(package, exe)
        else:
            shutil.copytree(package, work / "app")
            exe = work / "app" / f"{APP_NAME}.exe"
        appdata, local = work / "appdata", work / "local"
        appdata.mkdir()
        local.mkdir()
        env = {
            **os.environ,
            "QT_QPA_PLATFORM": "offscreen",
            "APPDATA": str(appdata),
            "LOCALAPPDATA": str(local),
            "OPTIXPLUS_INSTANCE_KEY": f"OptixPlusEssai{os.getpid()}",
        }
        env.pop("QT_PLUGIN_PATH", None)
        env.pop("QT_QPA_PLATFORM_PLUGIN_PATH", None)
        err_path = work / "stderr.txt"
        with err_path.open("wb") as err:
            process = subprocess.Popen(
                [str(exe), "--decouverte"], cwd=exe.parent, env=env, stdout=subprocess.DEVNULL, stderr=err
            )
            logs = local / APP_NAME / "logs"
            deadline = time.monotonic() + STARTUP_TIMEOUT
            started = False
            while time.monotonic() < deadline and process.poll() is None:
                started = any(STARTUP_MARKER in f.read_text(encoding="utf-8", errors="replace") for f in logs.glob("optixplus-*.log"))
                if started:
                    break
                time.sleep(0.5)
            if started:
                time.sleep(STARTUP_STAY_ALIVE)
            alive = process.poll() is None
            kill_tree(process)
        problems: list[str] = []
        if not alive:
            problems.append(f"le processus s'est arrêté (code {process.returncode})")
        if not started:
            problems.append("le démarrage n'a pas été journalisé jusqu'à la fenêtre prête")
        problems += [f"journal de démarrage : {f.name}" for f in logs.glob("demarrage-*.log")]
        for f in logs.glob("optixplus-*.log"):
            problems += [
                line for line in f.read_text(encoding="utf-8", errors="replace").splitlines() if " ERROR " in line or " CRITICAL " in line
            ]
        stderr = err_path.read_text(encoding="utf-8", errors="replace").strip()
        if stderr:
            problems.append(f"sortie d'erreur : {stderr[:500]}")
        if problems:
            raise SystemExit(f"essai de démarrage ({label}) en échec :\n  " + "\n  ".join(problems))
        log(f"Essai de démarrage ({label}) : OK")
    finally:
        if process is not None and process.poll() is None:
            kill_tree(process)
        shutil.rmtree(work, ignore_errors=True)


def write_checksum(path: Path) -> Path:
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    checksum = path.with_name(path.name + ".sha256")
    checksum.write_text(f"{digest}  {path.name}\n", encoding="utf-8")
    log(f"SHA-256 {digest}")
    return checksum


def folder_size(path: Path) -> int:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())


def release_notes(version: str) -> str:
    """Section du CHANGELOG pour ``version`` (notes de la release GitHub)."""
    sections = changelog.parse((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
    for section in sections:
        if section.title == version:
            return section.body.strip() + "\n"
    raise SystemExit(f"aucune section [{version}] dans CHANGELOG.md")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--no-installer", action="store_true", help="construire l'application (onedir) seule")
    parser.add_argument("--no-portable", action="store_true", help="ne pas construire l'exécutable portable")
    parser.add_argument("--no-startup-test", action="store_true", help="sans l'essai de démarrage du paquet")
    parser.add_argument("--notes", metavar="VERSION", help="afficher les notes de version et s'arrêter")
    args = parser.parse_args(argv)

    if args.notes:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stdout.write(release_notes(args.notes))
        return 0

    write_version_info()
    prepare_sources()
    try:
        app_dir = run_pyinstaller()
    finally:
        clean_sources()
    log(f"Application : {app_dir} ({folder_size(app_dir) / 1e6:.1f} Mo)")
    if not args.no_startup_test:
        startup_test(app_dir)
    if args.no_installer:
        return 0
    setup = run_inno_setup(app_dir)
    write_checksum(setup)
    log(f"Installateur : {setup} ({setup.stat().st_size / 1e6:.1f} Mo)")
    if not args.no_portable:
        prepare_sources(portable=True)
        try:
            portable = run_pyinstaller(f"{APP_NAME}-Portable-{__version__}")
        finally:
            clean_sources()
        if not args.no_startup_test:
            startup_test(portable)
        write_checksum(portable)
        log(f"Portable : {portable} ({portable.stat().st_size / 1e6:.1f} Mo)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
