"""IT-002, IT-003, IT-005. Real SQLite and router. Only Ollama transport is simulated."""
import json
import re
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock
from urllib import request

import pytest
from src.assistant.router import route
from src.assistant.retrieval import retrieve_majors
from src.database.db import initialize_database

CASES = json.loads(Path(__file__).with_name("m3_cases.json").read_text(encoding="utf8"))


def codes(text):
    return re.findall(r"(?<!\w)7\d{4}[a-z0-9]\d(?:_[A-Z]+)?(?!\w)", text)


@pytest.fixture(autouse=True)
def fixture(monkeypatch, tmp_path):
    monkeypatch.setenv("HCMUS_DB_PATH", str(tmp_path/"catalog.db"))
    monkeypatch.setenv("AI_PROVIDER", "none")
    monkeypatch.setenv("AI_EMBEDDINGS", "0")
    monkeypatch.setenv("AI_SEMANTIC_ROUTING", "0")
    initialize_database()
    monkeypatch.setattr(request, "build_opener", Mock(side_effect=AssertionError("unexpected call")))


def test_it002_gold_f1_001():
    case = CASES["F1-001"]
    expected = set(codes(case["oracle"]))
    assert len(expected) == 26
    r = route(case["input"], None)
    assert (r["intent"], r["status"]) == ("major_filter", "answered")
    assert sorted(codes(r["answer"])) == sorted(expected)
    assert "2026" in r["answer"] and "A01" in r["answer"]
    assert any(s["admission_year"] == 2026 and
               s["url"] == "https://tuyensinh.hcmus.edu.vn/2026-thong-tin-tuyen-sinh/" for s in r["sources"])


@pytest.mark.parametrize("question,status", [
    ("Những ngành nào xét tuyển tổ hợp A01?", "clarification_needed"),
    ("Những ngành nào xét tuyển tổ hợp A01 năm 2029?", "insufficient_evidence")])
def test_it002_year(question, status):
    r = route(question, None)
    assert (r["intent"], r["status"]) == ("major_filter", status)
    assert not codes(r["answer"]) and not r["sources"]


@pytest.mark.parametrize("fault", ["unknown", "duplicate", "timeout"])
def test_it003_it005_retrieval_fallback_restore(monkeypatch, fault):
    q = CASES["F2-001"]["input"]
    pool = [r["code"] for r in retrieve_majors(q, 2026, 5)]
    assert len(pool) >= 3 and "7999999" not in pool
    item = {"code": pool[1], "reason": "Phù hợp với sở thích phân tích dữ liệu."}

    def stream(items):
        body = {"response": json.dumps({"recommendations": items})}
        s = BytesIO(json.dumps(body).encode())
        s.status = 200
        return s

    bad = {"unknown": stream([dict(item, code="7999999")]),
           "duplicate": stream([item, item]), "timeout": TimeoutError()}[fault]
    opener = Mock()
    opener.open.side_effect = [stream([item]), bad, stream([item])]
    monkeypatch.setattr(request, "build_opener", Mock(return_value=opener))
    monkeypatch.setenv("AI_PROVIDER", "ollama")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    monkeypatch.setenv("OLLAMA_MODEL", "fixture")
    for stage in ("before", "fault", "after"):
        r = route(q, None)
        assert (r["intent"], r["status"]) == ("major_exploration", "answered")
        assert r["sources"] and "7999999" not in r["answer"]
        selected = list(dict.fromkeys(codes(r["answer"])))
        if stage == "fault":
            assert "AI chưa cấu hình" in r["answer"]
            assert selected == pool[:3] and item["reason"] not in r["answer"]
        else:
            assert selected == [item["code"]] and item["reason"] in r["answer"]
    assert opener.open.call_count == 3
