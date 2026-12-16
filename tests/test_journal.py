import pytest

from execution import monitor
from research.registry import trial, get
from scripts.journal import copy


def test_restore_is_stopped_and_does_not_overwrite(tmp_path, monkeypatch):
    source = tmp_path / "source"
    backup = tmp_path / "backup"
    restored = tmp_path / "restore"
    monkeypatch.setenv("QF_HOME", str(source))
    record = trial("test", {}, "trial", lambda: {"value": 42})
    assert not monitor(source / "paper.sqlite")["halted"]
    copy(source, backup, False)
    copy(backup, restored, True)
    assert monitor(restored / "paper.sqlite")["halted"]
    assert not monitor(source / "paper.sqlite")["halted"]
    monkeypatch.setenv("QF_HOME", str(restored))
    assert get(record["id"])["value"] == 42
    with pytest.raises(FileExistsError):
        copy(backup, source, True)
