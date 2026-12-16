"""B9.5 tests: general subject relevance and provider boundary."""
import json
import pytest
from src.assistant import retrieval, ai
from src.assistant.router import route
from src.database.db import initialize_database

@pytest.fixture(autouse=True)
def isolated(monkeypatch,tmp_path):
    monkeypatch.setenv("HCMUS_DB_PATH",str(tmp_path/"admissions.sqlite3"))
    monkeypatch.setenv("AI_PROVIDER","none")
    monkeypatch.setenv("AI_EMBEDDINGS","0")
    initialize_database()

@pytest.mark.parametrize("question,expected",[
    ("Em thích nghiên cứu di truyền và vi sinh","biology"),
    ("Em muốn phát triển mobile app","software"),
    ("Em quan tâm xử lý nước thải","environment"),
    ("Em thích mineralogy và địa tầng","geology"),
    ("Em thích thiết kế IC design","chips"),
    ("Em thích chứng minh toán và đại số trừu tượng","pure_math"),
    ("Em muốn tìm hiểu cơ học lượng tử và quang phổ","physics"),
    ("Em thích sinh học; không thích coding","biology"),
    ("Em muốn làm về công nghệ giáo dục và thiết kế bài giảng","education"),
])
def test_subject_relevance(question,expected):
    from src.assistant.relevance import program_topics
    got=retrieval.retrieve_majors(question,2026)
    assert got
    assert all(expected in program_topics(retrieval.fold(r["name"])) for r in got)

def test_semantic_cannot_promote_unrelated_program(monkeypatch):
    monkeypatch.setattr(retrieval,"semantic_rank",lambda q,rows:[("7480107",0.99),("7420201",0.70)])
    got=retrieval.retrieve_majors("Em thích nghiên cứu sinh vật",2026)
    assert got and "7480107" not in {r["code"] for r in got}
    assert all("sinh hoc" in retrieval.fold(r["name"]) for r in got)

def test_do_not_pad_weak_results():
    got=retrieval.retrieve_majors("Em thích toán thuần túy",2026,limit=5)
    assert len(got)==1
    assert "Toán học" in got[0]["name"]

def test_allowed_codes_are_hard_boundary():
    assert not retrieval.retrieve_majors("Em thích sinh học",2026,allowed_codes={"7480107"})
    got=retrieval.retrieve_majors("Em thích lập trình",2026,allowed_codes={"7480107"})
    assert [r["code"] for r in got]==["7480107"]

@pytest.mark.parametrize("code,reason",[
    ([], "Lý do phù hợp với sở thích."),
    ({}, "Lý do phù hợp với sở thích."),
    ("7480107", "Xem thêm tại https://example.org"),
    ("7480107", "Cam kết trúng tuyển với điểm thấp."),
    ("7480107", "Lựa chọn khác là ngành 7420101."),
    ("7480107", "Lý do phù hợp.\n• Mã ngành mới"),
])
def test_invalid_provider_output(code,reason):
    assert ai._validate({"recommendations":[{"code":code,"reason":reason}]},[{"code":"7480107"}]) is None

def test_admission_guarantee_rejected():
    result=route("Em muốn chắc chắn đậu ngành AI năm 2026",None)
    assert result["status"]=="insufficient_evidence"

def test_hobby_only_clarifies():
    assert route("Em chỉ thích đá bóng và nấu ăn, năm 2026 chọn ngành nào?",None)["status"]=="clarification_needed"


@pytest.mark.parametrize("question",[
    "Em thích sinh học",
    "Em không thích lập trình; em thích sinh học",
    "Em thích sinh học, làm thí nghiệm trong phòng lab",
    "Em thích sinh học, không muốn học code",
])
def test_multiword_topic_survives_stopwords(question):
    got=retrieval.retrieve_majors(question,2026)
    assert got
    assert all("sinh hoc" in retrieval.fold(r["name"]) for r in got)


def test_biology_combination_constraints():
    from src.database.db import all_majors
    result=route("Em thích sinh học, chỉ xét B00. Nên chọn ngành nào năm 2026?",None)
    assert result["status"]=="answered"
    selected=result["_recommended_codes"]
    rows={r["code"]:r for r in all_majors(2026)}
    assert selected
    assert all("B00" in rows[c]["combinations"].split(", ") for c in selected)
    assert all("sinh hoc" in retrieval.fold(rows[c]["name"]) for c in selected)


def test_negative_only_does_not_become_recommendation():
    assert retrieval.retrieve_majors("Em không thích coding",2026)==[]
