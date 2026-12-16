"""Independent assertions for admissions, dialogue and schedule boundaries."""
from dataclasses import FrozenInstanceError
import json
import sqlite3
import pytest
from src.assistant import admission_query as a, router as r, dialogue as d, knowledge as k
from src.assistant import planning_tools as plans, conversation as conv, retrieval as retr
from src.assistant import conversation_engine as eng
from src.database import db as cat
from src import product_db as store, product_seed, deadline_extraction as de


@pytest.fixture(autouse=True)
def local(tmp_path,monkeypatch):
    monkeypatch.setenv("HCMUS_PRODUCT_DB_PATH",str(tmp_path/"product.db"))
    monkeypatch.setenv("HCMUS_DB_PATH",str(tmp_path/"catalog.db"))
    monkeypatch.setenv("AI_PROVIDER","none")


def test_cf003_cf004_cf006():
    assert a.combinations("A01 a01 A00 XA02 X11_1") == ["A01","A00"]
    assert a.normalize_aliases("CNTT") == a.normalize_aliases("Công nghệ thông tin")
    assert a.count_request("bao nhieu nganh")
    assert not a.count_request("liet ke cac nganh")


def test_cf005_cf007():
    rows=cat.all_majors(2026)
    exact,explicit=a.resolve_programs("7480107",rows)
    assert explicit and [row["code"] for row in exact]==["7480107"]
    for q in ["7480107 A01", "7480107 B00"]:
        answer,status,sources,codes=a.query_operation(q,rows,r.COMBINATIONS)
        assert status=="answered" and codes==["7480107"] and sources
        assert answer.startswith("• Có" if "A01" in q else "• Không")
    assert a.query_operation("A00 và A01",rows,r.COMBINATIONS)[1]=="clarification_needed"
    assert a.query_operation("Z99",rows,r.COMBINATIONS)[1]=="insufficient_evidence"


def test_cf012_cf013_cf014():
    assert conv.standalone_year("năm 2026")==2026
    assert conv.standalone_year("Năm 2026 có ngành nào?") is None
    assert conv.interest_reply("thuật toán")[0]=="thuật toán"
    assert conv.interest_reply("dữ liệu A01") is None
    assert conv.interest_reply("thuật toán và dữ liệu") is None
    assert conv.has_academic_focus("Khoa học máy tính")
    assert not conv.has_academic_focus("chơi bóng đá")


def test_cl006_cl007_cf015_cf016_cf017_cf018():
    now=[0]
    m=conv.ConversationManager(ttl_seconds=10,max_sessions=2,clock=lambda:now[0])
    data={"year":2026,"preferences":["Thích toán"],"last_codes":["7480107"]}
    m.restore_state("a",data)
    expected=m.export_state("a")
    assert expected["preferences"]==("Thích toán",) and "updated_at" not in expected
    m.restore_state("b",json.loads(json.dumps(expected)))
    m.clear("a")
    assert m.export_state("a")["year"] is None and m.export_state("b")==expected
    now[0]=10
    assert "Thích toán" in m.answer("Tôi thích gì?",None,"b")["answer"]
    now[0]=11
    assert "Thích toán" not in m.answer("Tôi thích gì?",None,"b")["answer"]
    m.restore_state("b",{"question":"mật khẩu"})
    assert m.export_state("b")=={}
    m.restore_state("b",None)
    assert m.export_state("b")["question"]==""
    with pytest.raises(FrozenInstanceError):
        conv.Context().year=2026


def test_cl008_cf024(monkeypatch):
    with pytest.raises(FrozenInstanceError):
        d.Decision().action="other"
    example={"code":"A","official_profile":"thí nghiệm","tags":[],"retrieval_score":1}
    monkeypatch.setattr(d,"retrieve_majors",lambda q,*a,**kw:[example] if q=="sinh học" else [])
    assert d.contextual_major_search("phòng lab","sinh học",2026)==[example]
    assert d.contextual_major_search("ca hát","sinh học",2026)==[]


@pytest.mark.parametrize("year,codes,act,idx,status",[
 (2027,("A",),"detail",(),"insufficient_evidence"),
 (2026,(),"detail",(),"clarification_needed"),
 (2026,("A","B"),"detail",(),"clarification_needed"),
 (2026,("A",),"detail",(2,),"clarification_needed"),
 (2026,("A","B","C"),"compare",(1,),"clarification_needed"),
 (2026,("missing",),"detail",(),"insufficient_evidence"),
 (2026,("A","B"),"compare",(1,),"answered"),
 (2026,("A",),"detail",(),"answered")])
def test_cf025(monkeypatch,year,codes,act,idx,status):
    rows=[dict(code=x,name=x,source_url="https://example.invalid/") for x in ["A","B"]]
    monkeypatch.setattr(d,"all_majors",lambda y:rows)
    result=d.program_response(year,codes,d.Decision(act,indices=idx))
    assert result["status"]==status
    if status=="answered":
        assert "Chưa có mô tả" in result["answer"]
        assert len(result["sources"])==1
        assert ("(B)" in result["answer"])==("B" in codes)


@pytest.mark.parametrize("msg,y,expected",[
 ("Học phí",None,"clarification_needed"),("học phí mỗi tháng",2026,"insufficient_evidence"),
 ("điểm chuẩn phương thức 1a",2026,"insufficient_evidence"),
 ("điểm chuẩn",2026,"answered"),("điểm chuẩn",2028,"insufficient_evidence"),
 ("học phí",2026,"answered"),("học phí ngành",2026,"clarification_needed"),
 ("cơ hội nghề nghiệp",2026,"clarification_needed")])
def test_cf028(msg,y,expected):
    value=k.knowledge_answer(msg,y)
    assert value["status"]==expected
    if expected=="answered":
        assert value["sources"] and all(t["admission_year"]==2026 for t in value["sources"])


def test_cf026_cf027():
    assert k.facet("Học phí")=="tuition" and k.facet("điểm chuẩn")=="cutoff"
    assert k.facet("cơ hội nghề nghiệp")=="career" and k.facet("học gì")=="curriculum"
    assert k.facet("xin chào") is None and k.tuition_values("UNLISTED")==[]
    assert k.knowledge_answer("xin chào",2026) is None


@pytest.mark.parametrize("msg,year,status",[
 ("Gợi ý ngành A01",None,"clarification_needed"),
 ("Gợi ý ngành A01",2027,"insufficient_evidence"),
 ("Gợi ý ngành A01 A00",2026,"clarification_needed"),
 ("Gợi ý ngành Z99",2026,"insufficient_evidence"),
 ("Gợi ý ngành dưới 1 triệu",2026,"clarification_needed")])
def test_cf021(msg,year,status):
    assert eng.constrained_recommendation(msg,year)["status"]==status


def test_cf020():
    msg="Học phí và điểm chuẩn 7480107"
    assert eng.compound_answer(msg,None)["status"]=="clarification_needed"
    assert eng.compound_answer(msg,2027)["status"]=="insufficient_evidence"
    assert eng.compound_answer("Học phí và điểm chuẩn",2026)["status"]=="clarification_needed"
    answer=eng.compound_answer(msg,2026)
    assert answer["status"]=="answered" and len(answer["sources"])>=2


@pytest.mark.parametrize("msg,y,status",[
    ("lịch tuyển sinh",None,"clarification_needed"),
    ("lịch tuyển sinh",2029,"insufficient_evidence"),
    ("lịch tuyển sinh năm 2026",2025,"clarification_needed"),
    ("lịch tuyển sinh phương thức 1a và phương thức 2",2026,"clarification_needed"),
    ("lịch tuyển sinh phương thức 2",2026,"answered"),
    ("lịch cá nhân",2026,"answered"),
    ("thông báo chưa đọc",2026,"answered"),
    ("checklist",2026,"clarification_needed")])
def test_cf033(msg,y,status):
    assert plans.planning_answer(msg,y,1)["status"]==status


def test_cf035_cf036_cf037():
    assert retr.tokens("DỮ LIỆU! 2026")==["du","lieu"]
    assert "lap" in retr.query_terms("python")
    assert retr.retrieve_majors("lập trình",2026,allowed_codes=set())==[]
    assert retr.retrieve_majors("chơi bóng đá",2026)==[]


@pytest.mark.parametrize("s,intent",[("lịch cá nhân","planning"),("A01","major_filter"),
                                     ("Tôi thích lập trình","major_exploration")])
def test_cf038(s,intent):
    assert r.detect_intent(s)==intent


@pytest.mark.parametrize("n,needle",[(38,"chưa đầy đủ"),(39,"39/39"),(40,"vượt 39")])
def test_cf039(monkeypatch,n,needle):
    monkeypatch.setattr(r,"count_majors",lambda y:n)
    assert needle in r.coverage_note(2026)


def test_cf040_cf041():
    assert r.extract_year("2026",2026)==(2026,None)
    for text,y in [("2026",2025),("2026 và 2027",None)]:
        assert r.extract_year(text,y)[1]
        assert r.route(text,y)["status"]=="clarification_needed"


@pytest.mark.parametrize("kind",["wrong_year","duplicate","unknown","no_url"])
def test_cf044_validation(tmp_path,monkeypatch,kind):
    profiles=json.loads(cat.PROFILES_SEED.read_text(encoding="utf-8"))
    item=profiles["profiles"][0]
    if kind=="wrong_year": profiles["year"]=2027
    if kind=="duplicate": profiles["profiles"].append(item.copy())
    if kind=="unknown": item["code"]="UNLISTED"
    if kind=="no_url": item["source_url"]=""
    path=tmp_path/"profiles.json"
    path.write_text(json.dumps(profiles),encoding="utf-8")
    monkeypatch.setattr(cat,"PROFILES_SEED",path)
    with pytest.raises(ValueError):
        cat.initialize_database()


def test_cf042_cf043_cf044_cf045_cf046_cf047_cf048():
    assert cat.official_hcmus_url("https://tuyensinh.hcmus.edu.vn/chi-tieu/")
    assert not cat.official_hcmus_url("https://example.invalid/")
    cat.initialize_database()
    cat.initialize_database()
    c=cat.connect()
    try:
        assert c.row_factory==sqlite3.Row and c.execute("PRAGMA foreign_keys").fetchone()[0]==1
    finally:
        c.close()
    assert len(cat.search_majors(2026,"A01",limit=1))==1
    assert len({x["code"] for x in cat.all_majors(2026)})==cat.count_majors(2026)==39
    assert cat.get_methods(2026) and cat.get_methods(2029)==[]
    assert cat.count_majors(2029)==0


def test_cf049_explicit_dates():
    assert de.extract("Nộp hồ sơ phương thức 2 trước ngày 31/02/2027.")==[]
    assert de.extract("Nộp hồ sơ phương thức 2 trước ngày 01/02.")==[]
    assert de.extract("a"*1801+" nộp hồ sơ phương thức 2 trước ngày 01/02/2027.")==[]
    row,=de.extract("Nộp hồ sơ phương thức 2 trước ngày 01/02/2027.")
    assert (row["year"],row["method"],row["starts"])==(2027,"2",None)


def test_cf109_cf110_cf111_cf112():
    path=store.initialize()
    c=store._open(path)
    try:
        assert c.execute("PRAGMA foreign_keys").fetchone()[0]==1
        rows=list(c.execute("SELECT id,year,source_url FROM events ORDER BY id"))
        assert rows and all(r["year"]==2026 and r["source_url"] for r in rows)
    finally:
        c.close()
    with store.db(True) as c:
        product_seed.seed(c)
        c.execute("INSERT INTO monitor_sources(url,label) VALUES('fixture:ok','ok')")
    with pytest.raises(sqlite3.ProgrammingError):
        c.execute("SELECT 1")
    assert store.initialize()==path
    with pytest.raises(RuntimeError):
        with store.db(True) as c:
            c.execute("DELETE FROM monitor_sources WHERE url='fixture:ok'")
            raise RuntimeError("rollback fixture")
    with store.db() as c:
        assert c.execute("SELECT label FROM monitor_sources WHERE url='fixture:ok'").fetchone()[0]=="ok"
        assert list(c.execute("SELECT id,year,source_url FROM events ORDER BY id"))==rows
