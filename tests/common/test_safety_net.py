"""Filet global : exceptions de tous les fils, exceptions non levables et messages de Qt journalisés."""

from __future__ import annotations

import gc
import logging
import sys
import threading

import pytest
from PySide6.QtCore import qWarning

from optixplus.common import safety_net


@pytest.fixture
def net(caplog):
    caplog.set_level(logging.INFO, logger="optixplus")
    safety_net.install()
    yield caplog
    safety_net.uninstall()


def test_exception_of_a_worker_thread_is_logged_without_dialog(net, message_boxes, monkeypatch):
    shown = []
    monkeypatch.setattr(safety_net.QMessageBox, "critical", lambda *a, **k: shown.append(a))
    thread = threading.Thread(target=lambda: 1 / 0, name="essai-fil")
    thread.start()
    thread.join()
    text = net.text
    assert "essai-fil" in text and "ZeroDivisionError" in text
    assert shown == []  # jamais de boîte hors du fil de l'interface


def test_gui_thread_exception_is_logged_and_shown_once(net, qapp, monkeypatch):
    shown = []
    monkeypatch.setattr(safety_net.QMessageBox, "critical", lambda *a, **k: shown.append(a[2]))
    try:
        raise ValueError("boum")
    except ValueError:
        sys.excepthook(*sys.exc_info())
    assert "ValueError: boum" in net.text
    assert len(shown) == 1 and "boum" in shown[0]


def test_qt_messages_go_to_the_qt_logger(net, qapp):
    qWarning("avertissement de test")
    records = [r for r in net.records if r.name == "optixplus.qt"]
    assert records and records[-1].levelno == logging.WARNING and "avertissement de test" in records[-1].getMessage()


def test_unraisable_exception_is_logged(net):
    class Boom:
        def __del__(self):
            raise RuntimeError("dans le destructeur")

    Boom()
    gc.collect()
    assert "dans le destructeur" in net.text


def test_entry_script_writes_a_startup_log_without_importing_the_package(tmp_path, monkeypatch):
    import importlib.util
    from pathlib import Path

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    spec = importlib.util.spec_from_file_location("entry", Path(__file__).parents[2] / "installer" / "entry.py")
    entry = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(entry)
    try:
        raise ImportError("module manquant")
    except ImportError:
        entry._write_startup_log("Import du paquet optixplus impossible")
    (file,) = (tmp_path / "OptixPlus" / "logs").glob("demarrage-*.log")
    text = file.read_text(encoding="utf-8")
    assert "Import du paquet optixplus impossible" in text and "ImportError: module manquant" in text
