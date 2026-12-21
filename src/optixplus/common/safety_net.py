"""Filet global : aucune erreur ne passe sans trace dans le journal.

Sans console, une exception non gérée serait invisible. Sont journalisées, sans quitter :
- les exceptions du fil de l'interface (``sys.excepthook``), avec une boîte d'erreur ;
- celles des autres fils (``threading.excepthook``) et les exceptions « non levables »
  (``sys.unraisablehook`` : destructeur, rappel) ;
- les messages de Qt (``qInstallMessageHandler``), sous le logger ``optixplus.qt``.
La boîte d'erreur n'est affichée que depuis le fil de l'interface : Qt interdit de créer un
widget ailleurs.
"""

from __future__ import annotations

import logging
import sys
import threading
import traceback

from PySide6.QtCore import QMessageLogContext, QThread, QtMsgType, qInstallMessageHandler
from PySide6.QtWidgets import QApplication, QMessageBox

from ..version import APP_NAME
from .i18n import tr

log = logging.getLogger("optixplus.safety_net")
qt_log = logging.getLogger("optixplus.qt")

_QT_LEVELS = {
    QtMsgType.QtDebugMsg: logging.DEBUG,
    QtMsgType.QtInfoMsg: logging.INFO,
    QtMsgType.QtWarningMsg: logging.WARNING,
    QtMsgType.QtCriticalMsg: logging.ERROR,
    QtMsgType.QtFatalMsg: logging.CRITICAL,
}
_showing = False


def _in_gui_thread() -> bool:
    app = QApplication.instance()
    return app is not None and QThread.currentThread() is app.thread()


def _show_error(error: object) -> None:
    """Boîte d'erreur, depuis le fil de l'interface seulement, une à la fois."""
    global _showing
    if _showing or not _in_gui_thread():
        return
    _showing = True
    try:
        QMessageBox.critical(
            None, APP_NAME, tr("An unexpected error occurred:\n{error}\n\nDetails are in the log.").format(error=error)
        )
    finally:
        _showing = False


def _excepthook(exc_type, exc, tb) -> None:
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc, tb)
        return
    log.error("Exception non gérée :\n%s", "".join(traceback.format_exception(exc_type, exc, tb)))
    _show_error(exc)


def _thread_hook(args: threading.ExceptHookArgs) -> None:
    if args.exc_type is SystemExit:
        return
    name = args.thread.name if args.thread is not None else "?"
    text = "".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback))
    log.error("Exception non gérée dans le fil %s :\n%s", name, text)


def _unraisable_hook(args) -> None:
    text = "".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback))
    log.error("Exception non levable (%s) :\n%s", args.err_msg or "destructeur ou rappel", text)


def _qt_handler(msg_type: QtMsgType, context: QMessageLogContext, message: str) -> None:
    where = f" ({context.file}:{context.line})" if context.file else ""
    qt_log.log(_QT_LEVELS.get(msg_type, logging.WARNING), "%s%s", message, where)


def install() -> None:
    """Pose les crochets ; à appeler le plus tôt possible, journal déjà configuré."""
    sys.excepthook = _excepthook
    threading.excepthook = _thread_hook
    sys.unraisablehook = _unraisable_hook
    qInstallMessageHandler(_qt_handler)


def uninstall() -> None:
    """Rétablit les crochets d'origine (tests)."""
    sys.excepthook = sys.__excepthook__
    threading.excepthook = threading.__excepthook__
    sys.unraisablehook = sys.__unraisablehook__
    qInstallMessageHandler(None)
