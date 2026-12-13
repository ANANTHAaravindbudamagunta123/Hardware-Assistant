import pytest

from database import SQLiteHistory


def test_sqlite_history_round_trip(tmp_path):
    history = SQLiteHistory(tmp_path / "history.sqlite3")
    messages = [{"role": "user", "content": "What CPU do I have?"}]

    record_id = history.save(messages)

    assert record_id > 0
    assert history.load_recent() == [messages]


def test_sqlite_history_is_opt_in(monkeypatch):
    monkeypatch.delenv("HARDWAREMIND_HISTORY_DB", raising=False)

    with pytest.raises(ValueError, match="opt in"):
        SQLiteHistory()
