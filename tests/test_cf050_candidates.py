"""B4 CF-050: direct component checks for save_candidates, using synthetic notices."""
import hashlib
import json
from datetime import datetime, timezone

import pytest

from src.deadline_extraction import save_candidates
from src.product_db import db

A = "https://example.invalid/admissions/a/"
B = "https://example.invalid/admissions/b/"
OLD = "Nộp hồ sơ phương thức 1a chậm nhất 17 giờ ngày 20/6/2027."
NEW = "Nộp hồ sơ phương thức 1a chậm nhất 17 giờ ngày 25/6/2027."
NO_YEAR = "Nộp hồ sơ phương thức 1a chậm nhất 17 giờ ngày 25/6."
# 17:00 ICT is 10:00 UTC. Expectations do not use the extraction code.
D20 = datetime(2027, 6, 20, 10, tzinfo=timezone.utc).timestamp()
D25 = datetime(2027, 6, 25, 10, tzinfo=timezone.utc).timestamp()


def events(c):
    return [tuple(r) for r in c.execute("SELECT * FROM events ORDER BY id")]


def records(c):
    return [dict(r) for r in c.execute(
        """SELECT id, snapshot_id, state, year, method, starts, ends, evidence
           FROM deadline_candidates ORDER BY id"""
    )]


@pytest.fixture
def store(tmp_path, monkeypatch):
    path = tmp_path / "cf050.sqlite3"
    monkeypatch.setenv("HCMUS_PRODUCT_DB_PATH", str(path))
    monkeypatch.setenv("HCMUS_DB_PATH", str(tmp_path / "admissions.sqlite3"))
    with db(True) as c:
        assert c.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        c.executemany("INSERT INTO monitor_sources(url,label) VALUES(?,?)",
                      [(A, "Fixture A"), (B, "Fixture B")])
        assert records(c) == []
        initial = events(c)
        assert initial, "Expected official calendar seed data"
    yield initial
    with db() as c:
        assert events(c) == initial, "Candidate storage changed the calendar"
        assert c.execute("PRAGMA foreign_key_check").fetchall() == []


def save(url, text, snapshot=None):
    with db(True) as c:
        if snapshot is None:
            digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
            snapshot = c.execute(
                "INSERT INTO snapshots(url,digest,content,fetched_at) VALUES(?,?,?,?)",
                (url, digest, text, 1767225600 + c.execute(
                    "SELECT COUNT(*) FROM snapshots").fetchone()[0]),
            ).lastrowid
        save_candidates(c, snapshot, url, text)
    return snapshot


def observe(tag):
    with db() as c:
        rows = records(c)
        print(json.dumps({"step": tag, "rows": rows, "events": len(events(c))},
                         ensure_ascii=False))
        return rows


def test_ut26_candidate_pending_not_published(store):
    sid = save(A, OLD)
    row, = observe("UT26 / first snapshot")
    assert row["snapshot_id"] == sid
    assert (row["state"], row["year"], row["method"]) == ("pending", 2027, "1a")
    assert row["starts"] is None
    assert row["ends"] == D20
    assert row["evidence"] == OLD
    with db() as c:
        assert events(c) == store


def test_ut27_replay_same_snapshot(store):
    sid = save(A, OLD)
    before = observe("UT27 / first write")
    assert len(before) == 1 and before[0]["state"] == "pending"
    save(A, OLD, snapshot=sid)
    assert observe("UT27 / replay") == before


def test_ut28_changed_deadline_supersedes_old(store):
    first = save(A, OLD)
    initial, = observe("UT28 / before")
    assert initial["state"] == "pending" and initial["ends"] == D20
    second = save(A, NEW)
    old, new = observe("UT28 / after")
    assert first != second
    assert old == {**initial, "state": "superseded"}
    assert (new["snapshot_id"], new["ends"], new["state"]) == (second, D25, "pending")
    assert new["evidence"] == NEW and new["method"] == "1a"


def test_ut29_other_source_and_review_decision_preserved(store):
    save(A, OLD)
    with db(True) as c:
        assert c.execute(
            "UPDATE deadline_candidates SET state='rejected' WHERE state='pending'"
        ).rowcount == 1
    save(B, OLD)
    rejected, other = observe("UT29 / before")
    assert rejected["state"] == "rejected" and other["state"] == "pending"
    sid = save(A, NEW)
    previous, unaffected, fresh = observe("UT29 / after")
    assert previous == rejected
    assert unaffected == other
    assert (fresh["snapshot_id"], fresh["state"], fresh["ends"]) == (sid, "pending", D25)


def test_ut30_missing_year_no_candidate(store):
    save(A, NO_YEAR)
    assert observe("UT30 / no year") == []
    with db() as c:
        assert c.execute("SELECT content FROM snapshots WHERE url=?", (A,)).fetchone()[0] == NO_YEAR
