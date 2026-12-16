"""Local, source-aware lexical retrieval over 2026 HCMUS admissions records.

Field-weighted lexical retrieval with academic-topic relevance and optional
semantic rank fusion. Runs without an AI provider or API key.
"""
from __future__ import annotations

import json
import math
import re
import unicodedata
from collections import Counter

from src.database.db import all_majors
from src.assistant.local_nlu import semantic_rank
from src.assistant.relevance import academic_topics, direct_relevance

STOPWORDS = frozenset("""
em toi minh ban hay cho la va voi cua trong neu muon thich nhieu hoc hoc sinh
nganh nao nen chon phu hop nhat co the khong duoc o tai truong hcmus
nam tuyen sinh tu van goi y ve tim hieu chuyen muon theo gi lam mot cac nhung
nghien cuu thi nghiem phong lab thuc hanh hoat dong cong nghe ky thuat chuong trinh
dong tien trieu phi chi chon xet tuyen nghiep nghe cong viec
""".split())

# Application-authored synonym hints; not official HCMUS descriptions.
SYNONYMS = {
    "code": "lap trinh phan mem",
    "coding": "lap trinh phan mem",
    "python": "lap trinh phan mem",
    "java": "lap trinh phan mem",
    "web": "lap trinh cong nghe thong tin",
    "app": "lap trinh phan mem",
    "game": "lap trinh may tinh",
    "robot": "ky thuat dien tu",
    "robotics": "ky thuat dien tu",
    "du lieu": "thong ke phan tich",
    "data": "du lieu phan tich thong ke",
    "ai": "tri tue nhan tao",
    "vat ly": "vat ly hoc",
    "hoa hoc": "hoa thi nghiem",
    "sinh hoc": "cong nghe sinh hoc",
    "moi truong": "tai nguyen o nhiem",
    "may hoc": "tri tue nhan tao du lieu",
    "dien thoai": "lap trinh phan mem ung dung",
    "bien doi khi hau": "moi truong tai nguyen",
    "an ninh mang": "may tinh cong nghe thong tin",
    "bao mat mang": "may tinh cong nghe thong tin",
    "data analyst": "phan tich du lieu thong ke",
    "machine learning": "tri tue nhan tao du lieu",
    "phat trien ben vung": "moi truong tai nguyen",
}

def fold(text: str) -> str:
    normalized = unicodedata.normalize("NFD", text.lower())
    unaccented = "".join(c for c in normalized if unicodedata.category(c) != "Mn")
    return unaccented.replace("đ", "d")


def tokens(text: str) -> list[str]:
    return [
        term for term in re.findall(r"[a-z0-9]+", fold(text))
        if len(term) > 1 and term not in STOPWORDS and not re.fullmatch(r"20\d\d", term)
    ]


def query_terms(query: str) -> list[str]:
    base = tokens(query)
    expanded = list(base)
    folded = " " + fold(query) + " "
    for phrase, related in SYNONYMS.items():
        if re.search(r"(?<![a-z0-9])" + re.escape(phrase) + r"(?![a-z0-9])", folded):
            expanded.extend(tokens(related))
    return expanded


def retrieve_majors(question: str, year: int, limit: int = 5, *, allowed_codes=None) -> list[dict]:
    """BM25-like lexical rank on SQLite-backed names and editorial tags.

    Returns an empty list on no evidence, rather than inventing a recommendation.
    Source fields and official identifiers originate in SQLite records.
    """
    # Generic hobbies must not match incidental individual tokens such as
    # "dan" in "ban dan". Require a genuine academic anchor for mixed hobbies.
    simple=fold(question)
    # Remove explicit negative preferences from the retrieval query.
    # Do not convert "không thích lập trình" into a positive interest.
    if re.search(r'\b(?:khong thich|khong muon hoc|khong quan tam den|khong dam me|dislike|do not like)\b',simple):
        positive=re.sub(r'\b(?:khong thich|khong muon hoc|khong quan tam den|khong dam me|dislike|do not like)\b.*?(?=\b(?:nhung|ma|em thich|minh thich|toi thich|i like|nam 20\d{2})\b|[,;.!?]|$)',' ',simple)
        # A positive multiword subject may consist entirely of stopwords.
        # Defer the evidence check until academic phrases are recognized.
        question=positive
        simple=fold(question)
    if re.search(r'\b(?:ve tranh|choi dan|da bong|nau an|ca hat|nhay mua)\b',simple) and not re.search(r'\b(?:lap trinh|toan|sinh hoc|hoa hoc|vat ly|du lieu|may tinh|dien tu|moi truong|vi mach|dia chat|robot|phan mem|tri tue nhan tao)\b',simple):
        return []
    # Recognize whole subject phrases before lexical stopword filtering.
    # Vietnamese 'sinh hoc', for example, is meaningful as a phrase even
    # though both tokens occur in generic student-language stopwords.
    weights = academic_topics(simple)
    terms = query_terms(question)
    if not terms and not weights:
        return []
    rows = all_majors(year)
    if allowed_codes is not None:rows=[r for r in rows if r["code"] in allowed_codes]
    if not rows:
        return []

    # Direct academic themes override incidental mentions in other programs.
    # Eligibility has already been applied by the caller; the model cannot
    # expand beyond the eligible SQLite rows.
    direct = {r["code"]:direct_relevance(weights,fold(r["name"])) for r in rows}
    strongest = max(direct.values(), default=0.0)
    if weights:
        if strongest <= 0:
            return []
        eligible = {code for code, score in direct.items() if score >= 0.80 * strongest}
    else:
        eligible = {r["code"] for r in rows}

    # Compute separate BM25-style scores, avoiding long profile descriptions
    # overwhelming an exact subject match in names or editorial tags.
    fields = [
        [Counter(tokens(r["name"])) for r in rows],
        [Counter(tokens(" ".join(json.loads(r["tags_json"])))) for r in rows],
        [Counter(tokens(r.get("official_profile") or "")) for r in rows],
    ]
    meaningful = set(terms)
    anchors = [set(n) | set(t) for n,t in zip(fields[0],fields[1])]
    lexical_grounded = any(meaningful & anchor for anchor in anchors)
    semantic = semantic_rank(question,rows)
    if not weights and not lexical_grounded and not semantic:
        return []

    scores = [0.0] * len(rows)
    for documents, weight in zip(fields,(3.0,2.0,0.65)):
        lengths = [sum(d.values()) for d in documents]
        average = max(sum(lengths)/len(rows),1.0)
        df = Counter(term for document in documents for term in document)
        for i,(doc,dl) in enumerate(zip(documents,lengths)):
            for term in meaningful:
                tf = doc.get(term,0)
                if tf:
                    idf = math.log(1+(len(rows)-df[term]+0.5)/(df[term]+0.5))
                    scores[i] += weight*idf*tf*2.2/(tf+1.2*(0.25+0.75*dl/average))

    ranked = []
    for i,row in enumerate(rows):
        code=row["code"]
        if code not in eligible:
            continue
        if not weights and not (meaningful & anchors[i]):
            continue
        if scores[i]>0 or direct[code]>0:
            ranked.append((code,scores[i]))
    ranked.sort(key=lambda x:(-direct[x[0]],-x[1],x[0]))
    lex={code:i+1 for i,(code,_) in enumerate(ranked[:10])}
    sem={code:i+1 for i,(code,score) in enumerate(semantic)
         if code in eligible and (weights or code in lex or score>=0.65)}
    lookup={r["code"]:r for r in rows}

    if not weights and ranked:
        # A relative confidence floor for lexical-only, unfamiliar queries.
        # This is an editorial heuristic, not a calibrated probability.
        floor=0.55*ranked[0][1]
        lex={code:i+1 for i,(code,score) in enumerate(ranked[:10]) if score>=floor}
        sem={code:i for code,i in sem.items() if code in lex}
    codes=set(lex)|set(sem)
    fused={code: (0.70/(10+lex[code]) if code in lex else 0.0)
                 +(0.30/(10+sem[code]) if code in sem else 0.0)
           for code in codes}
    # Direct relevance is the primary key; weighted RRF resolves ties.
    result=[]
    for code in sorted(codes,key=lambda c:(-direct[c],-fused[c],c)):
        item=dict(lookup[code])
        item["tags"]=json.loads(item["tags_json"])
        item["retrieval_score"]=round(direct[code]+fused[code],6)
        result.append(item)
    return result[:max(1,min(int(limit),10))]
