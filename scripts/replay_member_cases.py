"""Replay raw member conversations against an isolated router (no account writes).

Original observed answers are not gold labels. This script NEVER treats HTTP
200 or status=answered as correctness. Outputs a per-turn human-review file.
Requires a JSON bank exported from the original member Word files.
"""
from __future__ import annotations
import argparse,json,os,sys,tempfile,time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--dataset",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--repo",type=Path,default=ROOT)
    p.add_argument("--provider",choices=["none","ollama"],default="none")
    p.add_argument("--limit",type=int,default=0,help="Limit number of conversations after filtering; 0=all")
    p.add_argument("--case-id",action="append",default=[],help="Select explicit scenario IDs")
    args=p.parse_args()
    sys.path.insert(0,str(args.repo.resolve()))
    bank=json.loads(args.dataset.read_text(encoding="utf-8"))
    cases=[x for x in bank["cases"] if not args.case_id or x["id"] in args.case_id]
    # These require the actual authenticated API and seeded product fixture.
    skipped=[x["id"] for x in cases if x.get("category")=="account_tools"]
    cases=[x for x in cases if x.get("category")!="account_tools"]
    if args.limit>0:cases=cases[:args.limit]
    with tempfile.TemporaryDirectory() as temp:
        os.environ["HCMUS_DB_PATH"]=str(Path(temp)/"admissions.sqlite3")
        os.environ["HCMUS_PRODUCT_DB_PATH"]=str(Path(temp)/"product.sqlite3")
        os.environ["AI_PROVIDER"]=args.provider
        from src.database.db import initialize_database
        from src.assistant.conversation import ConversationManager
        initialize_database()
        results=[]; statuses={}
        for case in cases:
            manager=ConversationManager()
            turns=[]
            for turn in case["turns"]:
                q=turn["message"];began=time.perf_counter()
                if not q.strip() or len(q.strip())>1000:
                    result={"status":"error","answer":"Invalid input (router harness prevalidation)","sources":[]}
                else:
                    try:result=manager.answer(q.strip(),None,case["id"])
                    except Exception as exc:result={"status":"error","answer":type(exc).__name__,"sources":[]}
                status=result.get("status","error")
                statuses[status]=statuses.get(status,0)+1
                turns.append({**turn,"new_response":{k:result.get(k) for k in ("answer","intent","status","sources")},"latency_ms":round((time.perf_counter()-began)*1000,3),"review_grade":None})
            results.append({**case,"turns":turns})
        args.output.parent.mkdir(parents=True,exist_ok=True)
        summary={"scenarios_replayed":len(results),"turns_replayed":sum(len(x["turns"]) for x in results),"statuses_not_accuracy":statuses,"provider":args.provider,"skipped_account_fixture_ids":skipped,"human_review_required":True}
        args.output.write_text(json.dumps({"summary":summary,"results":results},ensure_ascii=False,indent=2),encoding="utf-8")
        print(json.dumps(summary,ensure_ascii=False))
if __name__=="__main__":main()
