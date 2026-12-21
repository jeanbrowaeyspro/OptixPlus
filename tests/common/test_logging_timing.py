"""Journal par jour, purge des anciens fichiers et mesure de phase."""

from __future__ import annotations

import datetime
import logging

import pytest

from optixplus.common import logging_setup
from optixplus.common.timing import timed


def test_daily_handler_writes_a_file_per_day_with_milliseconds_thread_and_function(tmp_path):
    day = [datetime.date(2026, 1, 1)]
    handler = logging_setup.DailyFileHandler(tmp_path, today=lambda: day[0])
    handler.setFormatter(logging.Formatter(logging_setup.FILE_FORMAT, "%Y-%m-%d %H:%M:%S"))
    logger = logging.getLogger("optixplus.test_daily")
    logger.addHandler(handler)
    try:
        logger.error("ligne-un")
        day[0] = datetime.date(2026, 1, 2)
        try:
            raise ValueError("boum")
        except ValueError:
            logger.exception("ligne-deux")
    finally:
        logger.removeHandler(handler)
        handler.close()
    first = (tmp_path / "optixplus-20260101.log").read_text(encoding="utf-8")
    second = (tmp_path / "optixplus-20260102.log").read_text(encoding="utf-8")
    assert "ligne-un" in first and "ligne-deux" not in first
    assert "ligne-deux" in second and "Traceback" in second and "ValueError: boum" in second
    assert "[MainThread]" in first and "optixplus.test_daily." in first
    assert logging_setup.re_millis.search(first)


def test_purge_removes_files_older_than_14_days_only(tmp_path):
    for name in ("optixplus-20251231.log", "optixplus-20260101.log", "optixplus-20260120.log", "autovalidate.log"):
        (tmp_path / name).write_text("x")
    logging_setup.purge_old_files(tmp_path, today=datetime.date(2026, 1, 15))
    assert sorted(f.name for f in tmp_path.iterdir()) == ["autovalidate.log", "optixplus-20260101.log", "optixplus-20260120.log"]


def test_timed_logs_start_end_and_duration(caplog):
    log = logging.getLogger("optixplus.test_timing")
    with caplog.at_level(logging.INFO, logger="optixplus.test_timing"):
        with timed("Phase A", log):
            pass
    assert [r.getMessage().split(" en ")[0] for r in caplog.records] == ["Début : Phase A", "Fin : Phase A"]
    assert " ms" in caplog.records[-1].getMessage()


def test_timed_logs_failure_and_reraises(caplog):
    log = logging.getLogger("optixplus.test_timing")
    with caplog.at_level(logging.INFO, logger="optixplus.test_timing"):
        with pytest.raises(RuntimeError):
            with timed("Phase B", log):
                raise RuntimeError("x")
    last = caplog.records[-1]
    assert last.levelno == logging.WARNING and "Échec : Phase B" in last.getMessage() and "RuntimeError" in last.getMessage()


def test_message_boxes_fixture_replaces_critical_and_about(message_boxes):
    from PySide6.QtWidgets import QMessageBox

    assert QMessageBox.critical(None, "t", "grave") == QMessageBox.StandardButton.Ok
    QMessageBox.about(None, "t", "propos")
    assert message_boxes.of("critical") == ["grave"] and message_boxes.of("about") == ["propos"]


def test_guard_fails_on_real_dialog_exec(qapp):
    from PySide6.QtWidgets import QDialog, QMessageBox

    with pytest.raises(pytest.fail.Exception):
        QDialog().exec()
    with pytest.raises(pytest.fail.Exception):
        QMessageBox().exec()
