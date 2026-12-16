from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from src.assistant import planning_tools
from src.assistant.planning_tools import reminder_action


@pytest.mark.parametrize(
    "message, expected_text",
    [
        pytest.param(
            "Nhắc tôi trước 3 ngày khi bắt đầu sự kiện",
            "0, 1, 4 hoặc 7",
            id="invalid-offset-3",
        ),
        pytest.param(
            "Nhắc tôi trước 2 ngày khi kết thúc sự kiện",
            "0, 1, 4 hoặc 7",
            id="invalid-offset-2",
        ),
        pytest.param(
            "Nhắc tôi trước 8 ngày khi bắt đầu sự kiện",
            "0, 1, 4 hoặc 7",
            id="invalid-offset-8",
        ),
        pytest.param(
            "Nhắc tôi nộp hồ sơ",
            "bao nhiêu ngày",
            id="missing-offset",
        ),
        pytest.param(
            "Nhắc tôi trước 4 ngày",
            "bắt đầu hay kết thúc",
            id="missing-event-edge",
        ),
        pytest.param(
            "Xác nhận lời nhắc",
            "Không có đề xuất",
            id="confirm-without-pending",
        ),
    ],
)
def test_reminder_requires_clarification(message, expected_text):
    # Arrange
    request_year = 2026
    uid = 1
    pending = None

    # Act
    result, next_pending = reminder_action(
        message, request_year, uid, pending
    )

    # Assert
    assert result is not None
    assert result["intent"] == "planning"
    assert result["status"] == "clarification_needed"
    assert expected_text in result["answer"]
    assert next_pending is None


@pytest.mark.parametrize(
    "expires",
    [
        pytest.param(999, id="expired-pending"),
        pytest.param(1000, id="exact-expiration-boundary"),
    ],
)
def test_reminder_expired_pending(monkeypatch, expires):
    # Arrange
    fake_time = SimpleNamespace(time=lambda: 1000)
    monkeypatch.setattr(planning_tools, "time", fake_time)

    mock_db = Mock()
    monkeypatch.setattr(planning_tools, "db", mock_db)

    pending = {
        "id": 1,
        "expires": expires,
    }

    # Act
    result, next_pending = reminder_action(
        "Xác nhận lời nhắc", 2026, 1, pending
    )

    # Assert
    assert result is not None
    assert result["intent"] == "planning"
    assert result["status"] == "clarification_needed"
    assert "Không có đề xuất" in result["answer"]
    assert next_pending is None
    mock_db.assert_not_called()


def test_reminder_cancel_pending(monkeypatch):
    # Arrange
    fake_time = SimpleNamespace(time=lambda: 1000)
    monkeypatch.setattr(planning_tools, "time", fake_time)

    mock_db = Mock()
    monkeypatch.setattr(planning_tools, "db", mock_db)

    pending = {
        "id": 1,
        "expires": 2000,
    }

    # Act
    result, next_pending = reminder_action(
        "Hủy lời nhắc", 2026, 1, pending
    )

    # Assert
    assert result is not None
    assert result["intent"] == "planning"
    assert result["status"] == "answered"
    assert "Đã hủy" in result["answer"]
    assert next_pending is None
    mock_db.assert_not_called()