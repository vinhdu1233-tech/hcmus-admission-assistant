"""Editorial academic topic vocabulary; no test IDs, gold labels or program codes.

Topic evidence is an inference from program titles, not an official curriculum
claim. Use specific interests before generic cross-disciplinary words.
"""
from __future__ import annotations
import re

# (topic, direct program-title phrases, student interest phrases)
TOPICS = (
    ("software", ("cong nghe thong tin","khoa hoc may tinh","ky thuat phan mem","he thong thong tin"),
     ("phan mem","ung dung dien thoai","ung dung di dong","mobile app","software","web developer","phat trien web","xay dung ung dung","lap trinh web","khoa hoc may tinh","cong nghe thong tin","cntt","he thong thong tin","an ninh mang","bao mat mang")),
    ("data", ("khoa hoc du lieu","thong ke"),
     ("du lieu","data","data analyst","data science","thong ke","phan tich so lieu","xac suat","business analytics")),
    ("ai", ("tri tue nhan tao",),
     ("tri tue nhan tao","ai","may hoc","hoc may","machine learning","deep learning","thi giac may tinh","nlp")),
    ("biology", ("sinh hoc","cong nghe sinh hoc"),
     ("sinh hoc","sinh vat","di truyen","vi sinh","te bao","sinh hoc phan tu","biology","biotech","biotechnology","genetics")),
    ("chemistry", ("hoa hoc","ky thuat hoa hoc"),
     ("hoa hoc","phan ung hoa","phan ung hoa hoc","hoa phan tich","hoa huu co","hoa vo co","chemistry","chemical engineering")),
    ("environment", ("moi truong",),
     ("moi truong","o nhiem","xu ly nuoc","nuoc thai","bien doi khi hau","phat trien ben vung","environment","environmental science")),
    ("marine", ("hai duong hoc",),
     ("hai duong","dai duong","dong chay bien","song bien","oceanography","khoa hoc bien")),
    ("pure_math", ("toan hoc",),
     ("toan ly thuyet","chung minh dinh ly","chung minh toan","toan thuan tuy","pure math","dai so truu tuong","giai tich ly thuyet")),
    ("applied_math", ("toan ung dung","toan tin"),
     ("toan ung dung","toan tin","mo hinh toan","toi uu hoa","applied mathematics","numerical methods")),
    ("physics", ("vat ly hoc",),
     ("vat ly","quang hoc","quang pho","co hoc luong tu","vat ly ly thuyet","physics","optics","quantum mechanics")),
    ("geology", ("dia chat",),
     ("dia chat","khoang san","dat da","lich su trai dat","thach hoc","dia tang","geology","mineralogy","tectonics")),
    ("chips", ("ban dan","thiet ke vi mach"),
     ("ban dan","vi mach","chip","semiconductor","integrated circuit","ic design","vlsi")),
    ("electronics", ("dien tu","vien thong"),
     ("dien tu","vien thong","robot","robotics","iot","mach dien","embedded systems","electronics")),
    ("materials", ("vat lieu",),
     ("vat lieu","polymer","polyme","vat lieu nano","materials science","nanomaterials")),
    ("education", ("cong nghe giao duc",),
     ("cong nghe giao duc","edtech","thiet ke bai giang","e learning","educational technology")),
    ("nuclear", ("ky thuat hat nhan",),
     ("hat nhan","lo phan ung","nuclear engineering","nuclear physics")),
    ("medical_physics", ("vat ly y khoa",),
     ("vat ly y khoa","xa tri","chan doan hinh anh","medical physics","radiotherapy")),
)

def phrase_present(text, phrase):
    return bool(re.search(r"(?<![a-z0-9])"+re.escape(phrase)+r"(?![a-z0-9])",text))

def academic_topics(query):
    """Map positive preferences to weighted academic themes."""
    weights={key:1.0 for key,_,phrases in TOPICS if any(phrase_present(query,p) for p in phrases)}
    if phrase_present(query,"lap trinh") or any(phrase_present(query,p) for p in ("coding","code","python","java","programming")):
        # General programming spans computing, AI and data; specific software
        # or AI objectives are stronger signals than this broad preference.
        for key,w in (("software",0.9),("ai",0.82),("data",0.82)):
            weights.setdefault(key,w)
    if phrase_present(query,"toan") and not any(k in weights for k in ("pure_math","applied_math")):
        for key,w in (("pure_math",0.75),("applied_math",0.75),("data",0.75)):
            weights.setdefault(key,w)
    if "environment" in weights and any(phrase_present(query,p) for p in ("o nhiem nuoc","bien","dai duong")) and not phrase_present(query,"nuoc thai"):
        weights.setdefault("marine",0.85)
    # Specific specializations take precedence over their parent discipline.
    if "medical_physics" in weights or "nuclear" in weights:
        weights.pop("physics",None)
    if "chips" in weights:
        weights.pop("electronics",None)
    return weights

def program_topics(title):
    """Identify direct subject from normalized title, not incidental profile words."""
    # Specific titles and admission groups must not be mistaken for their
    # parent disciplines. Remove program format suffixes before matching.
    title=re.sub(r"\s*\(chuong trinh[^)]*\)","",title)
    if "nhom nganh toan hoc" in title:
        return {"pure_math","applied_math"}
    if "nhom nganh vat ly hoc" in title:
        return {"physics","electronics"}
    for key in ("medical_physics","nuclear","chips","software","data","ai","biology",
                "chemistry","environment","marine","pure_math","applied_math","physics",
                "geology","electronics","materials","education"):
        names=next(names for topic,names,_ in TOPICS if topic==key)
        if any(phrase_present(title,name) for name in names):
            return {key}
    return set()

def direct_relevance(weights,title):
    return max((weights.get(t,0.0) for t in program_topics(title)),default=0.0)
