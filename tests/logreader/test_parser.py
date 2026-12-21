"""Lignes hors format : rattachées à l'entrée qui les précède (fichier complet et lecture en direct)."""

from __future__ import annotations

from optixplus.modules.logreader.core.logparser import parse_lines
from optixplus.modules.logreader.core.logreader import LogFollower, read_file

from .conftest import line, write_log


def test_out_of_format_lines_continue_the_previous_message():
    entries = parse_lines(
        ["Banniere hors format", line(1, "ERROR", "Exception"), "   at Foo.Bar()", "   at Main()", line(2)], 0
    )
    assert [e.index for e in entries] == [0, 1, 2]
    assert entries[0].message == "Banniere hors format"  # rien avant elle : ligne à part
    assert entries[1].message_multiline == "Exception 1\n   at Foo.Bar()\n   at Main()"
    assert "at main()" in entries[1].search_text
    assert entries[2].message == "Evenement 2"


def test_read_file_attaches_continuations(tmp_path):
    path = tmp_path / "FTOptixRuntime.0.log"
    write_log(path, [line(1), "suite\r\n", line(2)], "w")
    entries, error = read_file(str(path))
    assert not error and len(entries) == 2 and entries[0].message.endswith("\tsuite")


def test_follower_marks_continuation_at_the_head_of_a_new_batch(tmp_path):
    path = tmp_path / "FTOptixRuntime.0.log"
    write_log(path, [line(1, "ERROR", "Exception")], "w")
    follower = LogFollower(str(path))
    assert len(follower.read_all().entries) == 1
    write_log(path, ["   at Foo.Bar()\r\n", line(2)])
    batch = follower.poll().entries
    assert [e.continues for e in batch] == [True, False]
    assert batch[1].index == 1  # la suite ne prend pas de numéro de ligne
