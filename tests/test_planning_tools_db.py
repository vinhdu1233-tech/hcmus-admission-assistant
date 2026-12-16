from types import SimpleNamespace

import pytest

from src.assistant import planning_tools
from src.assistant.planning_tools import reminder_action
from src.product_db import db


NOW = 1767225600
DAY = 86400
EVENT_ID = "test-reminder-event"
EVENT_TITLE = "Test Reminder Event"


@pytest.fixture
def reminder_env(tmp_path, monkeypatch):
    # Arrange: isolated database
    monkeypatch.setenv(
        "HCMUS_PRODUCT_DB_PATH",
        str(tmp_path / "product.sqlite3"),
    )

    monkeypatch.setenv(
        "HCMUS_DB_PATH",
        str(tmp_path / "admissions.sqlite3"),
    )

    # Controlled clock
    fake_time = SimpleNamespace(time=lambda: NOW)
    monkeypatch.setattr(planning_tools, "time", fake_time)

    with db(True) as conn:
        conn.executemany(
            """
            INSERT INTO users
            (id, email, username, password_hash, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            [
                (1, "user1@example.test", "user1", "test-hash", NOW),
                (2, "user2@example.test", "user2", "test-hash", NOW),
            ],
        )

        conn.execute(
            """
            INSERT INTO events
            (id, user_id, year, title, starts, ends, revision)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                EVENT_ID,
                1,
                2026,
                EVENT_TITLE,
                NOW + 10 * DAY,
                NOW + 11 * DAY,
                1,
            ),
        )

    return EVENT_ID


def get_reminders():
    with db() as conn:
        rows = conn.execute(
            """
            SELECT user_id, event_id, edge, days_before
            FROM reminders
            ORDER BY id
            """
        ).fetchall()

    return [tuple(row) for row in rows]


def create_proposal():
    result, pending = reminder_action(
        "Nhắc tôi trước 1 ngày khi bắt đầu Test Reminder Event",
        2026,
        1,
        None,
    )

    assert result["status"] == "clarification_needed"
    assert "Chưa lưu" in result["answer"]
    assert pending is not None
    assert pending["id"] == EVENT_ID
    assert get_reminders() == []

    return pending


def test_confirm_start_reminder(reminder_env):
    # Arrange
    pending = create_proposal()

    assert pending["edge"] == "start"
    assert pending["offset"] == 1
    assert pending["due"] == NOW + 9 * DAY

    # Act
    result, next_pending = reminder_action(
        "Xác nhận lời nhắc", 2026, 1, pending
    )

    # Assert
    assert result["status"] == "answered"
    assert "Đã lưu" in result["answer"]
    assert next_pending is None

    assert get_reminders() == [
        (1, EVENT_ID, "start", 1)
    ]


def test_confirm_end_reminder(reminder_env):
    # Arrange
    result, pending = reminder_action(
        "Nhắc tôi đúng hạn Test Reminder Event",
        2026,
        1,
        None,
    )

    assert result["status"] == "clarification_needed"
    assert pending is not None
    assert pending["edge"] == "end"
    assert pending["offset"] == 0
    assert pending["due"] == NOW + 11 * DAY
    assert get_reminders() == []

    # Act
    result, next_pending = reminder_action(
        "Xác nhận lời nhắc", 2026, 1, pending
    )

    # Assert
    assert result["status"] == "answered"
    assert "Đã lưu" in result["answer"]
    assert next_pending is None

    assert get_reminders() == [
        (1, EVENT_ID, "end", 0)
    ]


def test_cancel_does_not_save(reminder_env):
    # Arrange
    pending = create_proposal()

    # Act
    result, next_pending = reminder_action(
        "Hủy lời nhắc", 2026, 1, pending
    )

    # Assert
    assert result["status"] == "answered"
    assert "Đã hủy" in result["answer"]
    assert next_pending is None
    assert get_reminders() == []


def test_wrong_owner_cannot_confirm(reminder_env):
    # Arrange
    pending = create_proposal()

    # Act
    result, next_pending = reminder_action(
        "Xác nhận lời nhắc", 2026, 2, pending
    )

    # Assert
    assert result["status"] == "clarification_needed"
    assert next_pending is None
    assert get_reminders() == []


def test_deleted_event_cannot_confirm(reminder_env):
    # Arrange
    pending = create_proposal()

    with db(True) as conn:
        conn.execute(
            "DELETE FROM events WHERE id = ?",
            (EVENT_ID,),
        )

    # Act
    result, next_pending = reminder_action(
        "Xác nhận lời nhắc", 2026, 1, pending
    )

    # Assert
    assert result["status"] == "clarification_needed"
    assert next_pending is None
    assert get_reminders() == []


def test_stale_revision_cannot_confirm(reminder_env):
    # Arrange
    pending = create_proposal()

    with db(True) as conn:
        conn.execute(
            """
            UPDATE events
            SET revision = revision + 1
            WHERE id = ?
            """,
            (EVENT_ID,),
        )

    # Act
    result, next_pending = reminder_action(
        "Xác nhận lời nhắc", 2026, 1, pending
    )

    # Assert
    assert result["status"] == "clarification_needed"
    assert next_pending is None
    assert get_reminders() == []