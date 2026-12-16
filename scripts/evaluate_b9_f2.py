"""B9 F2 ranking replay using M3's unchanged 100-case file.

In-process assistant evaluation, not an HTTP/load/browser or independent
holdout test. Uses a temporary admissions DB; no production writes.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mode",choices=["M0","M1","M2"],required=True)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    raw=(ROOT/"tests/m3_cases.json").read_bytes()
    digest=hashlib.sha256(raw).hexdigest()
    if digest!="5dd33d6ca28a598692868098ad5c68c7c6b584fa8ed72419b6cfbf105bd5a32c":
        raise SystemExit("M3 cases hash differs; do not compare scores until verified.")
    gold=json.loads(raw)
    os.environ["AI_PROVIDER"]="none" if args.mode=="M0" else "ollama"
    os.environ["AI_EMBEDDINGS"]="1" if args.mode=="M2" else "0"
    os.environ.setdefault("OLLAMA_BASE_URL","http://127.0.0.1:11434")
    os.environ.setdefault("OLLAMA_MODEL","qwen3:4b")
    os.environ.setdefault("OLLAMA_EMBED_MODEL","bge-m3")
    from src.database.db import initialize_database,all_majors
    from src.assistant.conversation import ConversationManager
    from src.assistant import retrieval,router
    cases=[(key,g) for key,g in gold.items() if key.startswith("F2-") and g.get("labels")]
    assert len(cases)==14
    rows=[]
    explain=router.explain_with_ai
    semantic=retrieval.semantic_rank
    counters={"explanation_calls":0,"valid_explanations":0,"semantic_calls":0,"nonempty_semantic":0}
    def track_ai(*a,**kw):
        counters["explanation_calls"]+=1
        result=explain(*a,**kw)
        counters["valid_explanations"]+=bool(result)
        return result
    def track_sem(*a,**kw):
        counters["semantic_calls"]+=1
        result=semantic(*a,**kw)
        counters["nonempty_semantic"]+=bool(result)
        return result
    router.explain_with_ai=track_ai
    retrieval.semantic_rank=track_sem
    with tempfile.TemporaryDirectory(prefix="hcmus-b9-") as temp:
        os.environ["HCMUS_DB_PATH"]=str(Path(temp)/"admissions.sqlite3")
        initialize_database()
        assert len(all_majors(2026))==39
        for key,g in cases:
            start=time.perf_counter()
            before=dict(counters)
            error=None
            try:
                reply=ConversationManager().answer(g["input"],None,"isolated")
            except Exception as exc:
                reply={"status":"error","answer":"","sources":[]}
                error=type(exc).__name__+": "+str(exc)
            elapsed=(time.perf_counter()-start)*1000
            codes=[]
            for line in reply["answer"].splitlines():
                if line.startswith("• "):
                    m=re.search(r' \((7[0-9a-z]{6}(?:_[A-Z]+)?)\)(?=[: ]|$)',line)
                    if m: codes.append(m.group(1))
            labels=[g["labels"].get(c,"I") if c not in codes[:i] else "duplicate"
                    for i,c in enumerate(codes)]
            valid=len(codes)<=3 and all(c in g["labels"] for c in codes) and len(set(codes))==len(codes)
            if not valid or reply["status"]!="answered":
                labels=["I"]*len(codes)
            rows.append({"case":key,"question":g["input"],"codes":codes,"labels":labels,
                         "status":reply["status"],"elapsed_ms":round(elapsed,2),
                         "provider":{k:counters[k]-before[k] for k in counters},
                         "error":error,"reply":reply})
            print(key,",".join(codes) or "(no result)",labels,reply["status"],flush=True)
    returned=sum(len(r["labels"]) for r in rows)
    relevant=sum(r["labels"].count("R") for r in rows)
    hit=sum("R" in r["labels"][:3] for r in rows)
    top=sum(r["labels"][:1]==["R"] for r in rows)
    metrics={"precision":{"numerator":relevant,"denominator":returned,"value":relevant/returned if returned else 0,"slo":.90},
             "hit_at_3":{"numerator":hit,"denominator":len(rows),"value":hit/len(rows),"slo":.95},
             "top_1":{"numerator":top,"denominator":len(rows),"value":top/len(rows),"slo":.95}}
    for metric in metrics.values():
        metric["pass"]=metric["value"]>=metric["slo"]
    summary={"scope":"in-process ranking replay, not final system acceptance",
             "mode_requested":args.mode,"ai_provider":os.environ["AI_PROVIDER"],
             "embeddings":os.environ["AI_EMBEDDINGS"],"ollama_model":os.environ["OLLAMA_MODEL"],
             "embedding_model":os.environ["OLLAMA_EMBED_MODEL"],"gold_sha256":digest,
             "commit":subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
             "working_tree":subprocess.check_output(["git","status","--porcelain"],cwd=ROOT,text=True),
             "metrics":metrics,"provider_counts":counters,
             "p95_in_process_ms":sorted(r["elapsed_ms"] for r in rows)[math.ceil(.95*len(rows))-1],
             "cases":rows}
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
    for name,m in metrics.items():
        print(f"{name}: {m['numerator']}/{m['denominator']} = {m['value']:.2%} | {'PASS' if m['pass'] else 'FAIL'}")
    print("Provider counts:",counters)
    print("Saved:",args.out)
    if args.mode!="M0" and counters["valid_explanations"]==0:
        print("WARNING: no valid live model explanation; not evidence of live AI success.")
    if args.mode=="M2" and counters["nonempty_semantic"]==0:
        print("WARNING: no nonempty semantic results; M2 embedding path not verified.")
    return 0 if all(m["pass"] for m in metrics.values()) else 1

if __name__=="__main__":
    raise SystemExit(main())
