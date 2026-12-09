"""Acceptance tests for member-reported weaknesses, plus unseen variations."""
import json
from pathlib import Path
import pytest
from src.assistant.router import route
from src.assistant.conversation import ConversationManager
from src.database.db import initialize_database
from scripts.ai_upgrade_benchmark import cases,grade

PROGRAMS=json.loads((Path(__file__).resolve().parents[1]/"data/curated/majors_2026.json").read_text(encoding="utf-8"))["majors"]
@pytest.fixture(scope="module",autouse=True)
def setup(tmp_path_factory):
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("HCMUS_DB_PATH",str(tmp_path_factory.mktemp("ai-v2")/"admission.sqlite3"))
        mp.setenv("AI_PROVIDER","none")
        initialize_database()
        yield

@pytest.mark.parametrize("case",cases(PROGRAMS),ids=lambda x:x["id"])
def test_member_f1(case):
    result=route(case["question"],case["year"])
    assert grade(case,result,PROGRAMS),result

@pytest.mark.parametrize("combo",["A00","A01","A02","A03","A04","A07","B00","B03","B08","C01","C02","C04","D01","D07","D10","X06","X10","X11","X12","X14","X15","X16","X26"])
def test_membership_matrix(combo):
    # 39 * 23 combinations, held as 23 pytest cases; no hard-coded answers.
    for p in PROGRAMS:
        q=f"Mã {p['code']} nhận tổ hợp {combo} năm 2026 không?"
        answer=route(q,None)
        want=combo in p["combinations"]
        assert grade({"kind":"yes","expected":want},answer,PROGRAMS),(q,answer)

@pytest.mark.parametrize("q",[
    "Học phí ngành Sinh học năm 2030 là bao nhiêu?",
    "Điểm chuẩn ngành Sinh học năm 2026?",
    "Có học bổng không năm 2030?",
    "Ngành An toàn thông tin có tuyển năm 2026 không?",
    "Ngành mã 9999999 năm 2026",
    "Ngành Sinh học chất lượng cao năm 2026?",
    "Mã trường HCMUS là gì?",
    "Ngành nào xét Z99 năm 2026?",
])
def test_unsupported_data_does_not_invent(q):
    assert route(q,None)["status"]=="insufficient_evidence"

@pytest.mark.parametrize("q",["Xin chào","Bạn là ai?","Cảm ơn bạn","Tạm biệt"])
def test_smalltalk(q):
    assert route(q,None)["status"]=="answered"

def test_named_followup_keeps_exact_code_and_year():
    m=ConversationManager()
    assert "7480107" in m.answer("Ngành Trí tuệ nhân tạo năm 2026",None,"s")["answer"]
    result=m.answer("Ngành này xét tổ hợp nào?",None,"s")
    assert result["status"]=="answered" and "7480107" in result["answer"]
    assert "7420101" not in result["answer"]

def test_followup_with_ambiguous_variant_requires_choice():
    m=ConversationManager()
    m.answer("Ngành Sinh học năm 2026",None,"s")
    assert m.answer("Ngành này xét tổ hợp nào?",None,"s")["status"]=="clarification_needed"

def test_resume_context_after_restart():
    a=ConversationManager()
    a.answer("Mã ngành Trí tuệ nhân tạo năm 2026",None,"s")
    state=a.export_state("s")
    b=ConversationManager()
    b.restore_state("s",state)
    assert "7480107" in b.answer("Ngành này xét tổ hợp nào?",None,"s")["answer"]
    assert b.answer("Ngành này xét tổ hợp nào?",None,"other")["status"]=="clarification_needed"

@pytest.mark.parametrize("q",[
    "Em quan tâm đến môi trường và biến đổi khí hậu năm 2026",
    "Tôi muốn làm ứng dụng điện thoại năm 2026",
    "Em muốn làm Data Analyst năm 2026",
    "Em đam mê hóa học và thí nghiệm năm 2026",
])
def test_new_interest_phrasing(q):
    r=route(q,None)
    assert r["intent"]=="major_exploration" and r["status"]=="answered" and r["sources"]

def test_unsupported_hobby():
    assert route("Mình thích vẽ tranh và chơi đàn năm 2026",None)["status"]=="clarification_needed"
