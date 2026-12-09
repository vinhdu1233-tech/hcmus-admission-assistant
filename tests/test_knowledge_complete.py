"""Independent transcribed 2026 official table and career coverage regression."""
import pytest
from src.assistant.router import route
from src.assistant.knowledge import bank
from src.database.db import initialize_database,all_majors
from src.assistant.conversation import ConversationManager

# Official table order, separately frozen from the JSON loader.
OFFICIAL = [
    ("7140103",23.89,79.63),
    ("7420101",23.50,78.33),
    ("7420101_DKD",22.60,75.33),
    ("7420201",24.75,82.50),
    ("7420201_DKD",24.10,80.33),
    ("7440102_DKD",24.30,81.00),
    ("7440102_NN",25.88,86.27),
    ("7440107_DKD",24.86,82.87),
    ("7440112",26.15,87.17),
    ("7440112_DKD",24.89,82.97),
    ("7440122",25.30,84.33),
    ("7440122_DKD",24.25,80.83),
    ("74401a1",27.34,91.13),
    ("7440201_NN",22.60,75.33),
    ("7440228",23.92,79.73),
    ("7440228_DKD",21.69,72.30),
    ("7440301",23.10,77.00),
    ("7440301_DKD",21.50,71.67),
    ("7460101_NN",26.28,87.60),
    ("7460108_DKD",27.48,91.60),
    ("7460108_NN",27.63,92.10),
    ("7460112_DKD",25.70,85.67),
    ("7460117_DKD",25.52,85.07),
    ("7480101_TT",29.32,97.73),
    ("7480107",28.68,95.60),
    ("7480201_DKD",24.70,82.33),
    ("7480201_NN",26.30,87.67),
    ("7510401_DKD",24.90,83.00),
    ("7510402",25.58,85.27),
    ("7510402_DKD",24.50,81.67),
    ("7510406",23.10,77.00),
    ("7520207",26.55,88.50),
    ("7520207_DKD",25.60,85.33),
    ("75202a1",27.93,93.10),
    ("7520402",26.21,87.37),
    ("7520403",26.00,86.67),
    ("7520403_DKD",24.80,82.67),
    ("7520501",23.85,79.50),
    ("7850101",22.30,74.33),
]
@pytest.fixture(scope="module",autouse=True)
def setup(tmp_path_factory):
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("HCMUS_DB_PATH",str(tmp_path_factory.mktemp("kb-complete")/"db.sqlite3"))
        mp.setenv("AI_PROVIDER","none")
        initialize_database()
        yield

def test_full_coverage_and_aggregate():
    data=bank()
    codes={r["code"] for r in all_majors(2026)}
    assert len(codes)==39
    assert codes==set(data["profiles"])==set(data["cutoff"]["values"])==set(data["cutoff"]["values_100"])
    assert len(set(data["cutoff"]["ministry_codes"].values()))==39
    assert min(data["cutoff"]["values"].values())==21.50
    assert max(data["cutoff"]["values"].values())==29.32
    assert sum(v>=24 for v in data["cutoff"]["values"].values())==28
    r=route("Bảng điểm chuẩn toàn bộ các ngành năm 2026?",None)
    assert r["status"]=="answered" and r["answer"].count("• ")==39

@pytest.mark.parametrize("code,score,score100",OFFICIAL)
def test_exact_cutoff_two_scales(code,score,score100):
    r=route(f"Điểm chuẩn mã {code} năm 2026?",None)
    assert r["status"]=="answered",r
    assert f"{score:.2f}/30" in r["answer"] and f"{score100:.2f}/100" in r["answer"]
    assert "phương thức 2" in r["answer"]
    assert any(s["url"].endswith("/2026-diem-chuan/") for s in r["sources"])

@pytest.mark.parametrize("code,score,score100",OFFICIAL)
def test_career_each_program(code,score,score100):
    r=route(f"Ngành mã {code} ra trường làm gì năm 2026?",None)
    assert r["status"]=="answered",r
    assert code in r["answer"] and bank()["profiles"][code]["career"] in r["answer"]
    assert any(s["url"]==bank()["profiles"][code]["url"] for s in r["sources"])
    assert "không cam kết" in r["answer"]

@pytest.mark.parametrize("code,score,score100",[x for x in OFFICIAL if "_" in x[0]])
def test_ministry_code_alias(code,score,score100):
    alias=code.replace("_DKD","KD").replace("_NN","NN").replace("_TT","TT")
    r=route(f"Điểm chuẩn mã {alias} năm 2026?",None)
    assert r["status"]=="answered" and f"{score:.2f}/30" in r["answer"] and code in r["answer"],r

def test_highest_lowest():
    assert "7480101_TT" in route("Điểm chuẩn cao nhất năm 2026?",None)["answer"]
    assert "7440301_DKD" in route("Điểm chuẩn thấp nhất năm 2026?",None)["answer"]

def test_unknown_year_and_method():
    assert route("Điểm chuẩn mã 7480107 năm 2027?",None)["status"]=="insufficient_evidence"
    assert route("Điểm chuẩn mã 7480107 phương thức 1a năm 2026?",None)["status"]=="insufficient_evidence"

def test_career_followup_with_source():
    m=ConversationManager()
    m.answer("Ngành Trí tuệ nhân tạo năm 2026",None,"a")
    r=m.answer("Ra trường làm gì?",None,"a")
    assert r["status"]=="answered" and "7480107" in r["answer"] and r["sources"]
