from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest

from src import product_worker as worker
from src.product_db import db


TEST_URL = (
    "https://tuyensinh.hcmus.edu.vn/"
    "2026-thong-bao-test-worker/"
)

NOW = 1767225600

VALID_TEXT = (
    "Official admission information for prospective students. "
    "This announcement contains important application details "
    "and admission requirements."
)


@pytest.fixture(autouse=True)
def isolated_environment(tmp_path, monkeypatch):
    monkeypatch.setenv(
        "HCMUS_PRODUCT_DB_PATH",
        str(tmp_path / "product.sqlite3"),
    )

    monkeypatch.setenv(
        "HCMUS_DB_PATH",
        str(tmp_path / "admissions.sqlite3"),
    )

    monkeypatch.setenv("AI_PROVIDER", "none")
    monkeypatch.setenv("MONITOR_INTERVAL_HOURS", "24")

    monkeypatch.setattr(
        worker,
        "time",
        SimpleNamespace(time=lambda: NOW),
    )

    with db(True) as connection:
        connection.execute(
            "UPDATE monitor_sources SET enabled = 0"
        )


def register_source(enabled=1, removed=0):
    with db(True) as connection:
        connection.execute(
            """
            INSERT INTO monitor_sources
                (url, label, enabled, removed)
            VALUES (?, ?, ?, ?)
            """,
            (
                TEST_URL,
                "Test admission source",
                enabled,
                removed,
            ),
        )


def mock_http_response(monkeypatch, content, status=200):
    def handler(request):
        assert str(request.url) == TEST_URL

        return httpx.Response(
            status_code=status,
            content=content,
        )

    transport = httpx.MockTransport(handler)

    def create_client(**kwargs):
        return httpx.Client(
            transport=transport,
            **kwargs,
        )

    monkeypatch.setattr(
        worker,
        "httpx",
        SimpleNamespace(Client=create_client),
    )


# UT-16
def test_reject_unsupported_page():
    raw = (
        "<html><body>"
        "<div>Unsupported website structure</div>"
        "</body></html>"
    )

    with pytest.raises(
        ValueError,
        match="No supported content container",
    ):
        worker.normalized_page(raw)


# UT-17
def test_reject_short_content():
    raw = "<main><p>Too short</p></main>"

    with pytest.raises(
        ValueError,
        match="Source content unexpectedly short",
    ):
        worker.normalized_page(raw)


# UT-18
def test_reject_unapproved_source(monkeypatch):
    client = Mock()

    monkeypatch.setattr(
        worker,
        "httpx",
        SimpleNamespace(Client=client),
    )

    with pytest.raises(
        ValueError,
        match="Not allowlisted",
    ):
        worker.fetch_source(
            "https://example.com/admission/"
        )

    client.assert_not_called()


# UT-19
def test_reject_unregistered_source(monkeypatch):
    client = Mock()

    monkeypatch.setattr(
        worker,
        "httpx",
        SimpleNamespace(Client=client),
    )

    with pytest.raises(
        ValueError,
        match="Not registered",
    ):
        worker.fetch_source(TEST_URL)

    client.assert_not_called()


# UT-20
def test_reject_paused_source(monkeypatch):
    register_source(enabled=0, removed=0)

    client = Mock()

    monkeypatch.setattr(
        worker,
        "httpx",
        SimpleNamespace(Client=client),
    )

    with pytest.raises(
        ValueError,
        match="Not registered",
    ):
        worker.fetch_source(TEST_URL)

    client.assert_not_called()


# UT-21
def test_reject_removed_source(monkeypatch):
    register_source(enabled=1, removed=1)

    client = Mock()

    monkeypatch.setattr(
        worker,
        "httpx",
        SimpleNamespace(Client=client),
    )

    with pytest.raises(
        ValueError,
        match="Not registered",
    ):
        worker.fetch_source(TEST_URL)

    client.assert_not_called()


# UT-22
def test_accept_exact_size_limit(monkeypatch):
    register_source()

    html = (
        f"<main><p>{VALID_TEXT}</p></main>"
    ).encode("utf-8")

    content = html.ljust(2_000_000, b" ")

    assert len(content) == 2_000_000

    mock_http_response(monkeypatch, content)

    result = worker.fetch_source(TEST_URL)

    assert VALID_TEXT in result


# UT-23
def test_reject_excessive_size(monkeypatch):
    register_source()

    content = b"x" * 2_000_001

    mock_http_response(monkeypatch, content)

    with pytest.raises(
        ValueError,
        match="Source exceeds limit",
    ):
        worker.fetch_source(TEST_URL)


# UT-24
def test_http_failure_preserves_snapshot(monkeypatch):
    register_source()

    previous_time = NOW - 90000

    worker.save_snapshot(
        TEST_URL,
        VALID_TEXT,
        now=previous_time,
    )

    mock_http_response(
        monkeypatch,
        b"Service unavailable",
        status=503,
    )

    worker.poll_sources()

    with db() as connection:
        source = connection.execute(
            """
            SELECT checked_at, successful_at, last_error
            FROM monitor_sources
            WHERE url = ?
            """,
            (TEST_URL,),
        ).fetchone()

        snapshots = connection.execute(
            """
            SELECT content
            FROM snapshots
            WHERE url = ?
            """,
            (TEST_URL,),
        ).fetchall()

    assert source is not None
    assert source["checked_at"] == NOW
    assert source["successful_at"] == previous_time
    assert source["last_error"] == "HTTPStatusError"

    assert len(snapshots) == 1
    assert snapshots[0]["content"] == VALID_TEXT


# UT-25
def test_discover_official_admission_sources():
    official = (
        "https://tuyensinh.hcmus.edu.vn/"
        "2026-thong-bao-test-discovery/"
    )

    unrelated = (
        "https://tuyensinh.hcmus.edu.vn/"
        "2026-hoat-dong-test-discovery/"
    )

    external = (
        "https://example.com/"
        "2026-thong-bao-test-discovery/"
    )

    content = "\n".join(
        [
            official,
            official,
            unrelated,
            external,
        ]
    )

    with db(True) as connection:
        worker.discover_sources(connection, content)
        worker.discover_sources(connection, content)

        rows = connection.execute(
            """
            SELECT url
            FROM monitor_sources
            WHERE url IN (?, ?, ?)
            """,
            (official, unrelated, external),
        ).fetchall()

    assert len(rows) == 1
    assert rows[0]["url"] == official