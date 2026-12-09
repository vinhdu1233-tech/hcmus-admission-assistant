import json,re
import pytest
from src.assistant.router import route
from src.assistant.conversation import ConversationManager
from src.assistant.knowledge import bank,tuition_values
from src.database.db import initialize_database,all_majors

@pytest.fixture(autouse=True)
def setup(monkeypatch,tmp_path):
    monkeypatch.setenv("HCMUS_DB_PATH",str(tmp_path/"admissions.sqlite3"))
    monkeypatch.setenv("AI_PROVIDER","none")
    initialize_database()

def test_knowledge_covers_39_admission_records_without_merging_groups():
    rows=all_majors(2026)
    assert len(rows)==39
    assert all(tuition_values(r["code"]) for r in rows)
    assert tuition_values("7440201_NN")==[32600000,38600000]

@pytest.mark.parametrize("q,expected,url",[
    ("Học phí mã 7480107 năm 2026?","40.500.000","/hoc-phi/"),
    ("Học phí mã 7440201_NN năm 2026?","32.600.000","/hoc-phi/"),
    ("Điểm chuẩn ngành Trí tuệ nhân tạo năm 2026?","28.68/30","diem-chuan-trung-tuyen"),
    ("Điểm chuẩn Khoa học máy tính chương trình tiên tiến năm 2026?","29.32/30","diem-chuan-trung-tuyen"),
    ("Học bổng HCMUS năm 2026?","75%","/hoc-bong/"),
    ("Ngành Trí tuệ nhân tạo học mấy năm năm 2026?","4 năm","/nganh-tri-tue-nhan-tao/"),
    ("Ngành Sinh học ra trường làm gì năm 2026?","nghiên cứu","/nganh-sinh-hoc/"),
])
def test_knowledge_answers(q,expected,url):
    result=route(q,None)
    assert result["status"]=="answered",result
    assert expected in result["answer"],result
    assert any(url in x["url"] for x in result["sources"])

def test_unknown_score_and_future_year_not_guessed():
    assert route("Điểm chuẩn ngành Sinh học năm 2030?",None)["status"]=="insufficient_evidence"
    assert route("Học phí ngành Trí tuệ nhân tạo năm 2027?",None)["status"]=="insufficient_evidence"

def test_compound_exact_source():
    r=route("Ngành Trí tuệ nhân tạo năm 2026 xét A01 không, học phí và điểm chuẩn bao nhiêu?",None)
    assert r["intent"]=="compound" and r["status"]=="answered"
    assert all(x in r["answer"] for x in ("Có","A01","40.500.000","28.68/30"))
    assert len(r["sources"])>=3

def test_partial_compound_never_fabricates_missing_score(monkeypatch):
    import copy
    from src.assistant import knowledge
    incomplete=copy.deepcopy(knowledge.bank())
    for code in ("7420101","7420101_DKD"):
        incomplete["cutoff"]["values"].pop(code)
    monkeypatch.setattr(knowledge,"bank",lambda:incomplete)
    r=route("Học phí và điểm chuẩn ngành Sinh học năm 2026?",None)
    assert "38.600.000" in r["answer"] and "chưa nhập điểm chuẩn" in r["answer"]

def test_constraint_filter():
    result=route("Em thích lập trình và dữ liệu, gợi ý ngành xét A01 học phí dưới 45 triệu năm 2026",None)
    assert result["status"]=="answered",result
    rows={r["code"]:r for r in all_majors(2026)}
    for code in result["_recommended_codes"]:
        assert "A01" in rows[code]["combinations"].split(", ")
        assert max(tuition_values(code))<45000000

def test_memory_preferences_restore_and_forget():
    m=ConversationManager()
    m.answer("Em thích lập trình và toán năm 2026",None,"a")
    state=m.export_state("a")
    assert "Thích lập trình" in state["preferences"]
    other=ConversationManager();other.restore_state("a",state)
    assert "lập trình" in other.answer("Em thích gì?",None,"a")["answer"]
    assert "lập trình" not in other.answer("Em thích gì?",None,"b")["answer"]
    other.answer("Em không thích lập trình",None,"a")
    assert "Không thích lập trình" in other.export_state("a")["preferences"]
    other.answer("Quên sở thích",None,"a")
    assert not other.export_state("a")["preferences"]

def test_followup_knowledge_keeps_subject_through_multiple_turns():
    m=ConversationManager()
    m.answer("Ngành Trí tuệ nhân tạo năm 2026",None,"s")
    assert "40.500.000" in m.answer("Còn học phí?",None,"s")["answer"]
    assert "28.68/30" in m.answer("Điểm chuẩn thì sao?",None,"s")["answer"]
    assert "4 năm" in m.answer("Chương trình đào tạo?",None,"s")["answer"]

def test_natural_generation_is_optional_and_validated(monkeypatch):
    from src.assistant import conversation_engine as e
    monkeypatch.setenv("AI_PROVIDER","ollama")
    monkeypatch.setattr(e,"local_post",lambda *a:{"response":json.dumps({"reply":"Chào bạn, hôm nay bạn muốn trò chuyện về điều gì?"},ensure_ascii=False)})
    assert "hôm nay" in route("Hi",None)["answer"]
    monkeypatch.setattr(e,"local_post",lambda *a:{"response":'{"reply":"Bạn chắc chắn đậu với 28 điểm."}'})
    assert "28" not in route("Hi",None)["answer"]
    monkeypatch.setattr(e,"local_post",lambda *a:None)
    assert "HCMUS Guide" in route("Hi",None)["answer"]
