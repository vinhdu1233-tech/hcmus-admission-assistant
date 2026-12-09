"""Local, source-aware lexical retrieval over 2026 HCMUS admissions records.

This is retrieval over program names, editorial tags and any manually verified
HCMUS program-profile summaries. Profiles are incomplete; no embeddings.
Requires SQLite only; runs without an AI provider or API key.
"""
from __future__ import annotations

import json
import math
import re
import unicodedata
from collections import Counter

from src.database.db import all_majors
from src.assistant.local_nlu import semantic_rank

STOPWORDS = frozenset("""
em toi minh ban hay cho la va voi cua trong neu muon thich nhieu hoc hoc sinh
nganh nao nen chon phu hop nhat co the khong duoc o tai truong hcmus
nam tuyen sinh tu van goi y ve tim hieu chuyen muon theo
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
    "vat ly": "dien tu ban dan",
    "hoa hoc": "hoa thi nghiem",
    "sinh hoc": "cong nghe sinh hoc",
    "moi truong": "sinh hoc hoa hoc",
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
        if not tokens(positive):return []
        question=positive
        simple=fold(question)
    if re.search(r'\b(?:ve tranh|choi dan|da bong|nau an|ca hat|nhay mua)\b',simple) and not re.search(r'\b(?:lap trinh|toan|sinh hoc|hoa hoc|vat ly|du lieu|may tinh|dien tu|moi truong|vi mach|dia chat|robot|phan mem|tri tue nhan tao)\b',simple):
        return []
    terms = query_terms(question)
    if not terms:
        return []
    rows = all_majors(year)
    if allowed_codes is not None:rows=[r for r in rows if r["code"] in allowed_codes]
    if not rows:
        return []

    # A long HCMUS profile can contain incidental words from unrelated
    # hobbies. Require at least one meaningful subject anchor in programme
    # names or editorial tags before scoring the expanded profile text.
    anchors = [
        set(tokens(row["name"] + " " + " ".join(json.loads(row["tags_json"]))))
        for row in rows
    ]
    meaningful_terms = {term for term in terms if len(term) >= 3 or term == "ai"}
    lexical_grounded=bool(meaningful_terms and any(meaningful_terms & anchor for anchor in anchors))
    semantic=semantic_rank(question,rows)
    if not lexical_grounded and not semantic:
        return []

    documents = []
    for row in rows:
        tags = json.loads(row["tags_json"])
        # Repetition is intentional: a program name is stronger evidence than
        # editor-generated tags; tags are only hints, not official curriculum.
        official = row.get("official_profile") or ""
        document = tokens(
            (row["name"] + " ") * 3
            + (" ".join(tags) + " ") * 2
            + official
        )
        documents.append(Counter(document))

    length = [sum(d.values()) or 1 for d in documents]
    avgdl = sum(length) / len(length)
    df = Counter(term for document in documents for term in document)
    query_frequency = Counter(terms)
    n = len(documents)
    ranked = []

    for row, doc, dl in zip(rows, documents, length):
        score = 0.0
        for term in query_frequency:
            tf = doc.get(term, 0)
            if not tf:
                continue
            idf = math.log(1 + (n - df[term] + 0.5) / (df[term] + 0.5))
            score += idf * tf * 2.2 / (tf + 1.2 * (0.25 + 0.75 * dl / avgdl))
        if score > 0:
            item = dict(row)
            item["tags"] = json.loads(row["tags_json"])
            item["retrieval_score"] = round(score, 4)
            ranked.append(item)

    ranked.sort(key=lambda item: (-item["retrieval_score"], item["name"], item["code"]))
    if semantic:
        # Reciprocal rank fusion: compare ranks, not unrelated raw score scales.
        lex={x["code"]:i+1 for i,x in enumerate(ranked[:10])} if lexical_grounded else {}
        sem={code:i+1 for i,(code,_) in enumerate(semantic)}
        scores={code:(1/(60+lex[code]) if code in lex else 0)+(1/(60+sem[code]) if code in sem else 0) for code in set(lex)|set(sem)}
        lookup={r["code"]:r for r in rows}
        ranked=[]
        for code in sorted(scores,key=lambda k:(-scores[k],k)):
            item=dict(lookup[code]);item["tags"]=json.loads(item["tags_json"]);item["retrieval_score"]=round(scores[code],6)
            ranked.append(item)
    return ranked[:max(1, min(int(limit), 10))]
