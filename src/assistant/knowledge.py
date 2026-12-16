"""Reviewed public facts; independent from the admissions-year SQL catalog."""
import json,re
from functools import lru_cache
from pathlib import Path
from src.assistant.admission_query import has,normalize_aliases,resolve_programs
from src.database.db import all_majors
@lru_cache(maxsize=1)
def bank():
    return json.loads((Path(__file__).resolve().parents[2]/"data/curated/knowledge_2026.json").read_text(encoding="utf-8"))
def facet(message):
    s=normalize_aliases(message)
    for name,phrases in (
        ("tuition",("hoc phi","hocphi","chi phi hoc","bao nhieu tien")),
        ("cutoff",("diem chuan","diem trung tuyen")),
        ("scholarship",("hoc bong",)),
        ("career",("co hoi nghe nghiep","ra truong lam gi","tot nghiep lam gi","lam nghe gi","viec lam sau tot nghiep","nghe nghiep","ra lam gi","lam cong viec gi","lam nhung cong viec gi","co the lam gi","lam viec o dau","dau ra nghe nghiep")),
        ("curriculum",("chuong trinh dao tao","hoc nhung mon","hoc mon gi","mon hoc","hoc may nam","hoc bao lau","hoc bang tieng anh","ngon ngu giang day","hoc gi","hoc nhung gi")),
    ):
        if any(has(s,t) for t in phrases):return name
    return None
def money(v):return f"{v:,}".replace(",",".")+" đồng"
def tuition_values(code):
    d=bank()["tuition"]
    return d["amounts_vnd"].get(code) or [x[1] for x in d["group_components"].get(code,[])]
def knowledge_answer(message,year,kind=None,selected=None):
    kind=kind or facet(message)
    if not kind:return None
    intent="tuition_lookup" if kind=="tuition" else "knowledge_lookup"
    def result(answer,status="answered",sources=(),codes=()):
        return dict(answer=answer,intent=intent,status=status,sources=list(sources),_lookup_codes=tuple(codes))
    if year is None:return result("Bạn muốn hỏi năm tuyển sinh/năm học nào? Kho dữ liệu hiện có thông tin năm 2026.","clarification_needed")
    b=bank()
    rows,explicit=resolve_programs(message,all_majors(2026)) if selected is None else (selected,True)
    s=normalize_aliases(message)
    # Do not promise eligibility, monthly tuition, salary, course-by-course or future scores.
    if any(has(s,t) for t in ("chac chan","bao dam","duoc nhan khong","co du dieu kien","luong bao nhieu","muc luong","luong trung binh","ty le co viec lam","moi thang","mot tin chi","diem san","du doan","du kien diem","co do khong")):
        return result("Chưa đủ dữ liệu để xác định mức/điều kiện cá nhân hoặc dự đoán kết quả. Bạn cần đối chiếu thông báo chính thức.","insufficient_evidence")
    if year!=2026:return result(f"Chưa có dữ liệu {kind} được đối chiếu cho năm {year}. Không dùng số liệu 2026 thay cho năm bạn hỏi.","insufficient_evidence")
    if explicit and not rows:return result("Chưa xác định được đúng tên hoặc mã chương trình.","insufficient_evidence")
    def source(title,url):return dict(title=title,url=url,admission_year=2026)
    if kind=="scholarship":
        d=b["scholarship"]
        return result(d["summary"]+" Xem điều kiện chính thức năm 2026; AI không xác nhận bạn đủ điều kiện.",sources=[source("Học bổng tuyển sinh HCMUS 2026",d["url"])],codes=[r["code"] for r in rows])
    if kind=="cutoff" and any(has(s,t) for t in ("phuong thuc 1a","phuong thuc 1b","xet tuyen thang","diem thi thpt rieng","diem dgnl rieng","thang 1200")):
        return result("Bảng hiện có là điểm chuẩn tổng hợp phương thức 2, không phải ngưỡng hoặc điểm riêng THPT/ĐGNL hay phương thức 1a/1b.","insufficient_evidence")
    if not rows:
        if kind=="cutoff" and any(has(s,t) for t in ("tat ca","toan bo","bang diem chuan","danh sach","cao nhat","thap nhat","xep hang")):
            rows=all_majors(2026)
            if has(s,"cao nhat") or has(s,"thap nhat"):
                rows=sorted(rows,key=lambda r:b["cutoff"]["values"][r["code"]],reverse=has(s,"cao nhat"))[:1]
            elif has(s,"xep hang"):rows=sorted(rows,key=lambda r:-b["cutoff"]["values"][r["code"]])
        elif any(has(s,t) for t in ("nganh","ma","chuong trinh","cntt")) and not any(has(s,t) for t in ("cac nganh","nhung nganh","toan truong","cua truong")):
            return result("Bạn muốn hỏi ngành hoặc chương trình nào?","clarification_needed")
        if not rows:
            if kind=="cutoff":
                d=b["cutoff"]
                return result("Điểm chuẩn xét tuyển tổng hợp 2026 nằm trong khoảng 21,50–29,32 trên thang 30 (71,67–97,73 trên thang 100). Đây là kết quả đã công bố, không phải điểm sàn hoặc dự đoán.",sources=[source("Công bố điểm chuẩn 10/08/2026",d["url"])])
            if kind=="tuition":
                return result("Học phí công bố năm học 2026–2027 trong bảng đã nhập: 32.600.000–70.000.000 đồng tùy chương trình. Hãy chọn ngành để xem mức cụ thể.",sources=[source("Bảng học phí HCMUS 2026–2027",b["tuition"]["url"])])
            return result("Bạn muốn tìm hiểu chương trình nào?","clarification_needed")
    lines=[];sources=[];found=0
    def add_source(title,url):
        if not any(x["url"]==url for x in sources):sources.append(source(title,url))
    shown=rows if kind=="cutoff" else rows[:10]
    for r in shown:
        code=r["code"];prefix=f"• {r['name']} ({code}): "
        if kind=="tuition":
            values=tuition_values(code)
            if values:
                parts=b["tuition"]["group_components"].get(code)
                value="; ".join(name+": "+money(v) for name,v in parts) if parts else money(values[0])
                lines.append(prefix+value);found+=1
                add_source("Học phí HCMUS năm học 2026–2027",b["tuition"]["url"])
            else:lines.append(prefix+"chưa có mức đã xác minh.")
        elif kind=="cutoff":
            val=b["cutoff"]["values"].get(code)
            if val is not None:
                value100=b["cutoff"]["values_100"][code]
                ministry=b["cutoff"]["ministry_codes"][code]
                lines.append(prefix+f"{val:.2f}/30; {value100:.2f}/100 (phương thức 2; mã Bộ: {ministry})");found+=1
                add_source("Bảng điểm chuẩn chính thức HCMUS 10/08/2026",b["cutoff"]["official_table_url"])
                add_source("Công bố điểm chuẩn 10/08/2026",b["cutoff"]["url"])
            else:lines.append(prefix+"chưa nhập điểm chuẩn của chương trình này.")
        else:
            profile=b["profiles"].get(code)
            if profile:
                scope=profile.get("source_scope","program")
                label={"group":" [Nguồn theo nhóm ngành]","faculty":" [Định hướng theo khoa/ngành]","related":" [Tham khảo từ ngành/chương trình liên quan]","curriculum_inference":" [Định hướng tham khảo suy ra từ nội dung đào tạo]"}
                lines.append(prefix+profile[kind]+label.get(scope,""));found+=1
                add_source("Giới thiệu ngành HCMUS",profile["url"])
            elif kind=="curriculum" and r.get("official_profile") and r.get("profile_source_url"):
                lines.append(prefix+r["official_profile"]);found+=1
                add_source("Giới thiệu ngành HCMUS",r["profile_source_url"])
            else:lines.append(prefix+"chưa có thông tin chi tiết được đối chiếu.")
    note={"tuition":"Mức theo bảng năm học 2026–2027; số tiền đóng thực tế phụ thuộc tín chỉ. Không phải tổng học phí toàn khóa.","cutoff":"Điểm chuẩn năm 2026, phương thức xét tuyển tổng hợp (2), đã gồm điểm cộng và ưu tiên; không phải điểm thi thô hay bảo đảm trúng tuyển.","curriculum":"Mô tả chương trình tham khảo; cần xem khung đào tạo đúng khóa để biết học phần bắt buộc.","career":"Định hướng nghề nghiệp tham khảo, không cam kết việc làm hoặc mức lương."}[kind]
    if len(shown)<len(rows):lines.append(f"Đang hiển thị {len(shown)}/{len(rows)} chương trình; hãy chọn nhóm nhỏ hơn để xem tiếp.")
    return result("\n".join(lines)+"\n"+note,"answered" if found else "insufficient_evidence",sources,[r["code"] for r in rows])
