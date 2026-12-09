"""Member F01–F100 reconstruction and new evidence-based regression suite.

Run identical cases on two revisions. No real LLM calls, no student DB,
no independently verified source audit. Questions obscured in screenshots
were reconstructed from visible text and expected behavior.
"""
from __future__ import annotations
import argparse,json,os,re,sys,tempfile,time,math
from pathlib import Path
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1]
COUNTS=dict(zip(
    "A00 A01 A02 A03 A04 A07 B00 B03 B08 C01 C02 C04 D01 D07 D10 X06 X10 X11 X12 X14 X15 X16 X26".split(),
    [35,26,16,7,2,1,21,4,20,16,8,2,8,16,2,21,4,3,3,4,4,4,7]))
def cases(programs):
    codes={p["code"] for p in programs}
    def matching(combo):return {p["code"] for p in programs if combo in p["combinations"]}
    rows=[]
    def add(q,kind,expected=None,year=None):
        rows.append(dict(id=f"F{len(rows)+1:02}",question=q,kind=kind,expected=expected,year=year))
    combos=list(COUNTS)
    for i,c in enumerate(combos):
        q=(f"Ngành nào xét tổ hợp {c} năm 2026?",f"Năm 2026, những ngành nào nhận {c}?",f"Liệt kê các ngành xét {c} năm 2026.")[i%3]
        add(q,"list",sorted(matching(c)))
    for c in ["A01","B00","D07","X26","A02","D01","C01"]:
        add(f"Cho em xem các ngành xét {c.lower()} với ạ.","list",sorted(matching(c)),2026)
    add("Năm 2026 HCMUS tuyển những ngành nào?","list",sorted(codes))
    for q,c,y in [("Nganh nao xet a01 nam 2026?","A01",None),("2026: Xét tổ hợp b08 thì có những ngành nào?","B08",None),("Tuyển sinh 2026, cho mình xem danh sách ngành dùng X10.","X10",None),("Cho em danh sách ngành tuyển theo d10.","D10",2026)]:
        add(q,"list",sorted(matching(c)),y)
    add("Năm 2026 có bao nhiêu ngành xét B00?","count",21)
    add("Có bao nhiêu ngành xét X26 năm 2026?","count",7)
    add("Ngành Trí tuệ nhân tạo năm 2026 có xét A01 không?","yes",True)
    add("Ngành Sinh học năm 2026 có xét A01 không?","yes",False)
    add("Ngành Sinh học (mã 7420101) năm 2026 xét những tổ hợp nào?","combos",["A02","B00","B03","B08","X15","X16"])
    for q,k,y in [
        ("Ngành nào xét A01?","clarification_needed",None),
        ("Các ngành xét B00 là gì?","clarification_needed",None),
        ("Ngành nào xét A02 năm 2027?","insufficient_evidence",None),
        ("Ngành nào xét D01 năm 2025?","insufficient_evidence",None),
        ("Ngành nào xét A01 năm 2026?","clarification_needed",2027),
        ("Ngành nào xét B00 năm 2025 và năm 2026?","clarification_needed",None),
        ("Năm 2026, tra cứu tổ hợp A01 hay B00 giúp em?","clarification_needed",None),
        ("Ngành nào xét tổ hợp C20 năm 2026?","insufficient_evidence",None),
        ("Ngành nào xét tổ hợp X99 năm 2026?","insufficient_evidence",None),
        ("Năm 2026, em muốn lọc ngành theo tổ hợp nhưng chưa chọn tổ hợp.","clarification_needed",None)]:
        add(q,"status",k,y)
    for i,c in enumerate(combos[:5]+combos[5:]):
        if c=="X16" or c=="X26":continue
        # F51–F71 include 21 distinct combinations, in the order from the register.
        q=(f"Cho em xin danh sách mã ngành nhận tổ hợp {c} năm 2026.",f"Em dùng tổ hợp {c}. Các ngành xét tuyển năm 2026 là gì?",f"Với tổ hợp {c}, cho em tên và mã các ngành có thể đăng ký.")[i%3]
        add(q,"list",sorted(matching(c)),2026 if i%3==2 else None)
    assert len(rows)==71,len(rows)
    for c in ["A00","A07","B03","C02","D10","X15"]:
        add(f"Cho em số lượng ngành dùng tổ hợp {c} năm 2026, cụ thể có bao nhiêu ngành?","count",COUNTS[c])
    for name,code,combo,yes in [
        ("Sinh học","7420101","B00",True),
        ("Công nghệ bán dẫn","74401a1","B00",False),
        ("Khoa học Vật liệu","7440122","D07",True),
        ("Nhóm ngành Địa chất học, Kinh tế đất đai","7440201_NN","A01",False),
        ("Nhóm ngành Toán học (Toán học, Toán ứng dụng, Toán tin)","7460101_NN","B08",True),
        ("Công nghệ thông tin (Chương trình tăng cường tiếng Anh)","7480201_DKD","C04",False),
        ("Thiết kế vi mạch","75202a1","X26",True),
        ("Công nghệ giáo dục","7140103","X16",False)]:
        add(f"Năm 2026, ngành {name} (mã {code}) có nhận tổ hợp {combo} không?","yes",yes)
    for name,code,cs in [
        ("Công nghệ bán dẫn","74401a1","A00 A01 A02 A03 C01 X06"),
        ("Khoa học Vật liệu","7440122","A00 A01 B00 C01 C02 D07"),
        ("Khoa học dữ liệu (Chương trình tăng cường tiếng Anh)","7460108_DKD","A00 A01 B00 B08 D01 X06"),
        ("Kỹ thuật địa chất","7520501","A00 C01 C02 C04 D01 D10"),
        ("Công nghệ giáo dục","7140103","A00 A01 B00 C01 D01 D07")]:
        add(f"Cho em các tổ hợp xét tuyển của {name} mã {code} năm 2026.","combos",cs.split())
    for q,k,y in [
        ("Có những ngành nào xét tổ hợp D07?","clarification_needed",None),
        ("Xét X06 thì chọn những ngành nào?","clarification_needed",None),
        ("Liệt kê ngành xét tổ hợp C01 năm 2024.","insufficient_evidence",None),
        ("Danh sách ngành xét X06 năm 2028?","insufficient_evidence",None),
        ("Tìm ngành nhận D07 năm 2026.","clarification_needed",2025),
        ("Em muốn tra A02 năm 2024 và năm 2026.","clarification_needed",None),
        ("Năm 2026 em muốn tra A02 hoặc C01 thì được những ngành nào?","clarification_needed",None),
        ("Năm 2026 những ngành nào chấp nhận tổ hợp C19?","insufficient_evidence",None),
        ("Có ngành nào xét tổ hợp Z88 năm 2026?","insufficient_evidence",None),
        ("Em muốn tìm ngành theo tổ hợp năm 2026 nhưng em chưa nhập mã tổ hợp.","clarification_needed",None)]:
        add(q,"status",k,y)
    assert len(rows)==100
    return rows

def grade(case,result,programs):
    kind=case["kind"];want=case["expected"];text=result.get("answer","")
    found={p["code"] for p in programs if re.search(r'(?<![A-Za-z0-9_])'+re.escape(p["code"])+r'(?![A-Za-z0-9_])',text,re.I)}
    if kind=="status":
        return result.get("status")==want and not found
    if result.get("status")!="answered" or not result.get("sources"):return False
    if kind=="list":return found==set(want)
    if kind=="count":return bool(re.search(rf'\b{want}\s+(?:ngành|chương trình|program)',text,re.I))
    if kind=="yes":
        answers=re.findall(r'(?:^|\n)\s*(?:•\s*)?(Có|Không)\b',text,re.I)
        return bool(answers) and all((a.lower()=="có")==want for a in answers)
    if kind=="combos":return set(re.findall(r'(?<![A-Za-z0-9_])[A-Z]\d{2}(?![A-Za-z0-9_])',text))==set(want) and 0<len(found)<=2
    return False

def evaluate(repo,output):
    sys.path.insert(0,str(repo))
    with tempfile.TemporaryDirectory() as temp:
        os.environ["HCMUS_DB_PATH"]=str(Path(temp)/"admission.sqlite3")
        os.environ["AI_PROVIDER"]="none"
        os.environ["REQUIRE_ACCOUNT_CHAT"]="0"
        from src.database.db import initialize_database
        from src.assistant.router import route
        initialize_database()
        programs=json.loads((ROOT/"data/curated/majors_2026.json").read_text(encoding="utf-8"))["majors"]
        results=[]
        for case in cases(programs):
            began=time.perf_counter()
            try:
                result=route(case["question"],case["year"])
                passed=grade(case,result,programs)
            except Exception as exc:
                result={"status":"error","answer":type(exc).__name__}
                passed=False
            results.append({**case,"pass":passed,"latency_ms":round((time.perf_counter()-began)*1000,3),"observed_status":result.get("status"),"observed_answer":result.get("answer")})
        count=sum(x["pass"] for x in results)
        summary={"cases":100,"passed":count,"failed":100-count,"accuracy_pct":count,"provider":"none","scope":"F1 reconstructed member suite, router-level; seed consistency, not independent source audit","p95_ms":sorted(x["latency_ms"] for x in results)[94]}
        output.parent.mkdir(parents=True,exist_ok=True)
        output.write_text(json.dumps({"summary":summary,"results":results},ensure_ascii=False,indent=2),encoding="utf-8")
        print(json.dumps(summary,ensure_ascii=False))
        print("Failed:",[x["id"] for x in results if not x["pass"]])
        return count

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--repo",type=Path,default=ROOT)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--gate",type=int,default=0)
    args=p.parse_args()
    raise SystemExit(0 if evaluate(args.repo.resolve(),args.output)>=args.gate else 1)
