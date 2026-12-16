"""B4/B5: local boundaries, isolated database. No user or external service actions."""
import hashlib
import json
from types import SimpleNamespace
from unittest.mock import Mock, MagicMock
import pytest
from fastapi import HTTPException
from src import product as p, product_chat as chat, product_auth as auth, product_worker as worker
from src.product_db import db

NOW=1800000000
URL="https://tuyensinh.hcmus.edu.vn/2027-thong-bao-test-m3/"
MAIL="local@example.test"


@pytest.fixture(autouse=True)
def isolate(monkeypatch,tmp_path):
    monkeypatch.setenv("HCMUS_PRODUCT_DB_PATH",str(tmp_path/"app.db"))
    monkeypatch.setenv("HCMUS_DB_PATH",str(tmp_path/"data.db"))
    monkeypatch.setenv("HCMUS_OTP_SECRET","test-only-"+"x"*42)
    monkeypatch.setenv("MONITOR_INTERVAL_HOURS","1")
    monkeypatch.setenv("SMTP_MODE","mailhog")
    monkeypatch.delenv("SMTP_USERNAME",raising=False)
    monkeypatch.delenv("SMTP_PASSWORD",raising=False)
    for m in [worker,auth,chat,p]:
        monkeypatch.setattr(m,"time",SimpleNamespace(time=lambda:NOW))
    with db(True) as c:
        for uid in [1,2]:
            c.execute("INSERT INTO users(id,email,username,password_hash,created_at) VALUES(?,?,?,?,?)",
                      (uid,f"test{uid}@example.test",f"test{uid}","fixture",NOW))
        c.execute("UPDATE monitor_sources SET enabled=0")
        c.execute("INSERT INTO monitor_sources(url,label) VALUES(?,?)",(URL,"Fixture"))
    monkeypatch.setattr(auth.smtplib,"SMTP",MagicMock())
    monkeypatch.setattr(auth.smtplib,"SMTP_SSL",MagicMock())


def rejects(code,func,*args):
    with pytest.raises(HTTPException) as e:
        func(*args)
    assert e.value.status_code==code


def test_cf051_cf120():
    with db(True) as c:
        token=auth.new_session(c,1)
        c.execute("INSERT INTO sessions VALUES(?,?,?)",("ended",2,NOW))
        for delta in [0,1]:
            c.execute("INSERT INTO question_logs(user_id,question,intent,status,latency_ms,created_at) VALUES(1,?,'x','answered',1,?)",
                      ("keep" if not delta else "remove",NOW-30*86400-delta))
            c.execute("INSERT INTO otp_sends VALUES(?,?)",(MAIL,NOW-3600-delta))
            c.execute("INSERT INTO otps VALUES(?,?,?,?,?,?)",(MAIL,str(delta),"dummy",NOW+delta,0,NOW))
    worker.cleanup()
    req=SimpleNamespace(cookies={auth.COOKIE:token})
    answer=SimpleNamespace(intent="planning",status="answered")
    p.record_question(req,"calendar",answer,12.5)
    p.record_question(req,"OTP sample",answer,5)
    p.record_question(SimpleNamespace(cookies={}),"guest",answer,2)
    with db() as c:
        assert [x[0] for x in c.execute("SELECT expires FROM otps")]==[NOW+1]
        assert [x[0] for x in c.execute("SELECT user_id FROM sessions")]==[1]
        assert [x[0] for x in c.execute("SELECT sent_at FROM otp_sends")]==[NOW-3600]
        rows=list(c.execute("SELECT question,latency_ms,intent FROM question_logs ORDER BY id"))
        assert len(rows)==3 and rows[0][0]=="keep"
        assert tuple(rows[1])==("calendar",12.5,"planning")
        assert "Redacted" in rows[2][0] and "sample" not in rows[2][0]


def test_cf052_cf053_cf062():
    t="2027-01-01T07:00:00+07:00"
    utc="2027-01-01T00:00:00Z"
    assert p.parse_date(t)==1798761600
    assert p.bounds(t,utc)==(1798761600,1798761600)
    rejects(400,p.bounds,t,"2026-12-31T23:59:59Z")
    rejects(400,p.parse_date,"2027-02-30")
    rejects(400,p.parse_date,"2027-01-01T00:00:00")
    for title,start in [(" ",NOW+1),("A",NOW),("A<",NOW+1)]:
        rejects(400,p.validate_personal,SimpleNamespace(title=title),start,NOW+2)


def test_cf054_cf055_cf056():
    with db(True) as c:
        c.execute("INSERT INTO events(id,user_id,title,starts,ends) VALUES('own',1,'mine',1,2)")
        assert p.event_access(c,"own",1)["title"]=="mine"
        rejects(404,p.event_access,c,"own",2)
        official=c.execute("SELECT * FROM events WHERE user_id IS NULL LIMIT 1").fetchone()
        assert p.event_access(c,official["id"],2)["id"]==official["id"]
        for _ in range(2):
            p.propose_update(c,1,official)
            p.notice(c,1,"own","reminder","manual-case","only once",push=False)
        rows=c.execute("SELECT user_id,revision FROM calendar_update_proposals").fetchall()
        assert [tuple(x) for x in rows]==[(1,official["revision"])]
        assert c.execute("SELECT COUNT(*) FROM notices WHERE dedupe_key='manual-case'").fetchone()[0]==1
        assert c.execute("SELECT COUNT(*) FROM deliveries").fetchone()[0]==0


def test_cf070_cf081():
    assert p.source_allowed(URL) and not p.source_allowed(URL+"?draft=true")
    assert p.push_endpoint_allowed("https://fcm.googleapis.com/test")
    assert not p.push_endpoint_allowed("https://example.invalid/")
    for method in (p.push_endpoint_allowed,p.source_allowed):
        assert not method("https://example.invalid:bad/")


def test_cf085_cf086_cf087_cf088():
    assert auth.email_value(" Local@example.test ")==MAIL
    rejects(400,auth.email_value,"missing-domain")
    for length in (3,32):
        assert auth.username_value("a"*length)=="a"*length
    for length in (2,33):
        rejects(400,auth.username_value,"a"*length)
    for value in ("Abc1!xy","A1!"+"x"*69):
        assert auth.password_value(value)==value
    for value in ("Ab1!xy","A1!"+"x"*70,"Abcdef1","abc1234!", "Abc1! xy"):
        rejects(400,auth.password_value,value)
    value="Local1!fixture"
    h1,h2=auth.password_hash(value),auth.password_hash(value)
    assert h1!=h2 and auth.bcrypt.checkpw(value.encode(),h1.encode())
    assert not auth.bcrypt.checkpw(b"incorrect",h1.encode())


def test_cf089_cf090(monkeypatch):
    assert auth.token_hash("abc")==hashlib.sha256(b"abc").hexdigest()
    d=auth.otp_digest(MAIL,"register","123456")
    assert d!=auth.otp_digest(MAIL,"reset","123456")
    assert d!=auth.otp_digest("other@example.test","register","123456")
    monkeypatch.delenv("HCMUS_OTP_SECRET")
    rejects(503,auth.otp_digest,MAIL,"register","123456")


@pytest.mark.parametrize("mode",["ssl","starttls","mailhog"])
def test_cf091(monkeypatch,mode):
    monkeypatch.setenv("SMTP_MODE",mode)
    auth.send_otp(MAIL,"000000","register")
    client=auth.smtplib.SMTP_SSL if mode=="ssl" else auth.smtplib.SMTP
    client.assert_called_once()
    obj=client.return_value
    obj.send_message.assert_called_once()
    assert str(obj.send_message.call_args.args[0]["To"])==MAIL
    assert obj.starttls.called==(mode=="starttls")


def test_cf092_cf093(monkeypatch):
    send=Mock()
    monkeypatch.setattr(auth,"send_otp",send)
    assert auth.issue_otp(MAIL,"register")["ok"]
    rejects(429,auth.issue_otp,MAIL,"register")
    with db(True) as c:
        assert c.execute("SELECT expires FROM otps").fetchone()[0]==NOW+600
        code=send.call_args.args[1]
        assert auth.consume_otp(c,MAIL,"register",code)
        assert not auth.consume_otp(c,MAIL,"register",code)
    monkeypatch.setattr(auth,"time",SimpleNamespace(time=lambda:NOW+60))
    send.side_effect=OSError("mock unavailable")
    rejects(503,auth.issue_otp,MAIL,"register")
    with db() as c:
        assert not c.execute("SELECT * FROM otps").fetchall()


def test_cf094_cf095_cf096_cf097_cf098_cf100(monkeypatch):
    req=SimpleNamespace(cookies={})
    rejects(401,auth.require_user,req)
    with db(True) as c:
        token=auth.new_session(c,1)
        row=c.execute("SELECT token_hash,user_id,expires FROM sessions").fetchone()
        assert tuple(row)==(auth.token_hash(token),1,NOW+8*3600)
    req.cookies[auth.COOKIE]=token
    assert auth.require_user(req)["id"]==1
    rejects(403,auth.require_admin,req)
    with db(True) as c:
        c.execute("UPDATE users SET hard_locked=1,failed=4 WHERE id=1")
    assert auth.user_for(req) is None
    auth.unlock_account(1)
    assert auth.user_for(req)["id"]==1
    rejects(404,auth.unlock_account,1000)
    monkeypatch.setenv("COOKIE_SECURE","1")
    assert auth.cookie_secure()


def test_cf105_cf106_cf108():
    with db(True) as c:
        tid=chat.new_thread(c,1)
        assert tid!=chat.new_thread(c,2)
        assert chat.owned_thread(c,1,tid)["user_id"]==1
        rejects(404,chat.owned_thread,c,2,tid)
    result={"intent":"unknown","status":"answered","answer":"Hi","sources":[]}
    rejects(404,chat.store_turn,2,tid,"no",result)
    chat.store_turn(1,tid,"hi",result,{"year":2026})
    with db() as c:
        assert json.loads(chat.owned_thread(c,1,tid)["context_json"])=={"year":2026}
        assert [x[0] for x in c.execute("SELECT question FROM chat_turns")]==["hi"]


def test_cf116_limit():
    with db(True) as c:
        worker.discover_sources(c," ".join(f"https://tuyensinh.hcmus.edu.vn/2027-thong-bao-test-{x}/" for x in range(50)))
        assert c.execute("SELECT COUNT(*) FROM monitor_sources").fetchone()[0]==30


def test_cf117_rcv002(monkeypatch):
    calls=Mock(side_effect=[TimeoutError(), "Fixture content for source B","Source A recovered with new data"])
    monkeypatch.setattr(worker,"fetch_source",calls)
    url2=URL+"b/"
    with db(True) as c:
        c.execute("INSERT INTO monitor_sources(url,label) VALUES(?,?)",(url2,"Second source"))
    worker.poll_sources()
    with db() as c:
        assert c.execute("SELECT last_error FROM monitor_sources WHERE url=?",(URL,)).fetchone()[0]=="TimeoutError"
        assert c.execute("SELECT successful_at FROM monitor_sources WHERE url=?",(url2,)).fetchone()[0]==NOW
    worker.poll_sources()
    assert calls.call_count==2
    with db(True) as c:
        c.execute("UPDATE monitor_sources SET enabled=0 WHERE url=?",(url2,))
    monkeypatch.setattr(worker,"time",SimpleNamespace(time=lambda:NOW+3600))
    worker.poll_sources()
    with db() as c:
        rec=c.execute("SELECT last_error,successful_at FROM monitor_sources WHERE url=?",(URL,)).fetchone()
        assert tuple(rec)==(None,NOW+3600)
        assert c.execute("SELECT COUNT(*) FROM snapshots WHERE url=?",(URL,)).fetchone()[0]==1


def session(uid):
    with db(True) as c:
        return SimpleNamespace(cookies={auth.COOKIE:auth.new_session(c,uid)})


def test_it008_it015_cf001_cf002_cf107(monkeypatch):
    from fastapi.testclient import TestClient
    from src.api import main
    monkeypatch.setenv("REQUIRE_ACCOUNT_CHAT","1")
    with TestClient(main.app) as a, TestClient(main.app) as b:
        q={"message":"Ngành Trí tuệ nhân tạo năm 2026"}
        assert a.post("/chat",json=q).status_code==401
        assert a.post("/chat",json={"message":12}).status_code==422
        for client,uid in [(a,1),(b,2)]:
            client.cookies.update(session(uid).cookies)
        path="/product/chat/threads"
        tid=a.post(path).json()["id"]
        other=b.post(path).json()["id"]
        def ask(client,thread,text):
            r=client.post("/chat",json=dict(message=text,thread_id=thread))
            assert r.status_code==200
            return r.json()
        assert "7480107" in ask(a,tid,q["message"])["answer"]
        main.conversation_manager.clear("account:1:"+tid)
        follow="Ngành này xét tổ hợp nào?"
        assert "7480107" in ask(a,tid,follow)["answer"]
        assert ask(b,other,follow)["status"]=="clarification_needed"
        assert b.post("/chat",json=dict(q,thread_id=tid)).status_code==404
        assert b.get(path+"/"+tid).status_code==404
        assert [t["question"] for t in a.get(path+"/"+tid).json()["turns"]]==[q["message"],follow]


def test_it009_cf077_cf078():
    a,b=session(1),session(2)
    tasks=[dict(id=str(i),title=f"Task {i}",done=i<5) for i in range(7)]
    body=p.ChecklistBody(account_id=1,year=2026,method="1a",tasks=tasks)
    assert p.save_checklist(body,a)["ok"]
    rejects(409,p.save_checklist,body,b)
    assert p.get_checklist(b)["items"]==[]
    new_session=p.get_checklist(session(1),year=2026,method="1a")
    assert new_session["account_id"]==1 and len(new_session["items"])==1
    assert new_session["items"][0]["tasks"]==tasks
    assert p.get_checklist(a,method="2")["items"]==[]
    rejects(400,p.save_checklist,p.ChecklistBody(year=2026,method="1a",tasks=[tasks[0]]*2),a)
    assert p.get_checklist(a)["items"][0]["tasks"]==tasks


def event(day):
    return dict(title="M3",start=f"2027-06-{day}T10:00:00+07:00",end=f"2027-06-{day}T17:00:00+07:00")


def test_it010_cf061_cf063_cf064_cf065_cf068_cf073_cf074_cf118():
    a,b=session(1),session(2)
    eid=p.add_personal(p.EventBody(**event(20)),a)["id"]
    assert eid in [e["id"] for e in p.calendar(a,2027)["events"]]
    assert eid not in [e["id"] for e in p.calendar(b,2027)["events"]]
    reminders=p.ReminderBody(event_id=eid,before_start=[0],before_end=[0])
    rejects(404,p.reminders,reminders,b)
    p.reminders(reminders,a)
    for day in [20,25]:
        if day==25:
            p.edit_personal(eid,p.EventBody(**event(day)),a)
        for edge in ["start","end"]:
            due=p.parse_date(event(day)[edge])
            n=len(p.notices(a)["items"])
            worker.queue_reminders(due-1)
            assert len(p.notices(a)["items"])==n
            worker.queue_reminders(due)
            worker.queue_reminders(due)
            items=p.notices(a)["items"]
            assert len(items)==n+1 and items[0]["event_id"]==eid
    assert p.notices(a)["unread"]==4
    assert p.notices(b)["unread"]==0
    rejects(404,p.read_notice,items[0]["id"],b)
    for _ in range(2):
        p.read_notice(items[0]["id"],a)
    assert p.notices(a)["unread"]==3
    p.delete_personal(eid,a)
    assert eid not in [e["id"] for e in p.calendar(a,2027)["events"]]


@pytest.mark.parametrize("decision",["accepted","rejected","deferred","stale"])
def test_it011_it012_it014_cf066_cf067_cf069_cf075_cf076_cf079_cf115(decision):
    with db(True) as c:
        c.execute("UPDATE users SET role='admin' WHERE id=2")
    a,admin=session(1),session(2)
    def official(day,ident=None):
        return p.OfficialEvent(**event(day),year=2027,method="1a",source_url=URL,id=ident)
    eid=p.save_official(official(20))["id"]
    p.follow(p.Follow(method="1a",enabled=True),a)
    p.reminders(p.ReminderBody(event_id=eid,before_end=[1]),a)
    old=p.calendar_event(eid,a)["personal_plan"]
    for day in [20,20,25]:
        worker.save_snapshot(URL,f"Nộp hồ sơ phương thức 1a chậm nhất 17 giờ ngày {day}/6/2027.")
    with db() as c:
        assert c.execute("SELECT COUNT(*) FROM snapshots WHERE url=?",(URL,)).fetchone()[0]==2
        assert c.execute("SELECT COUNT(*) FROM changes WHERE url=?",(URL,)).fetchone()[0]==1
    rejects(403,p.candidates,a)
    items=[r for r in p.candidates(admin)["items"] if r["url"]==URL]
    assert len(items)==1 and items[0]["ends"]==p.parse_date(event(25)["end"])
    assert p.calendar_event(eid,a)["ends"]==old["ends"]
    p.publish_candidate(items[0]["id"],official(25,eid),admin)
    current=p.calendar_event(eid,a)
    assert current["ends"]==items[0]["ends"] and current["source_url"]==URL
    assert current["personal_plan"]["ends"]==old["ends"]
    assert any(r["event_id"]==eid for r in p.notices(a)["items"])
    prop=next(r for r in p.proposals(a)["items"] if r["event_id"]==eid and r["state"]=="pending")
    body=p.ProposalDecision(decision="accepted" if decision=="stale" else decision)
    rejects(404,p.decide_proposal,prop["id"],body,admin)
    if decision=="stale":
        p.save_official(official(27,eid))
        rejects(409,p.decide_proposal,prop["id"],body,a)
    else:
        for _ in range(2):
            assert p.decide_proposal(prop["id"],body,a)["state"]==decision
        with db() as c:
            assert c.execute("SELECT COUNT(*) FROM proposal_decisions WHERE proposal_id=?",(prop["id"],)).fetchone()[0]==1
    assert p.calendar_event(eid,a)["personal_plan"]["ends"]==(current if decision=="accepted" else old)["ends"]
    p.remove_official(eid,admin)
    assert eid not in [e["id"] for e in p.calendar(a,2027)["events"]]


@pytest.mark.parametrize("permanent",[True,False])
def test_it013_rcv005_cf119(monkeypatch,permanent):
    import sys
    import types
    module=types.ModuleType("pywebpush")
    fault=OSError("fixture")
    if permanent:
        fault.response=SimpleNamespace(status_code=410)
    module.WebPushException=Exception
    module.webpush=Mock(side_effect=[fault,None])
    monkeypatch.setitem(sys.modules,"pywebpush",module)
    monkeypatch.setenv("VAPID_PRIVATE_KEY","fixture-only")
    monkeypatch.setenv("VAPID_SUBJECT","mailto:local@example.test")
    monkeypatch.setattr(worker,"push_config",lambda:{"enabled":True})
    eid=p.add_personal(p.EventBody(**event(20)),session(1))["id"]
    with db(True) as c:
        for uid in [1,2]:
            url=f"https://fcm.googleapis.com/m3-fixture-{uid}"
            c.execute("INSERT INTO push_subscriptions(user_id,endpoint,subscription) VALUES(?,?,?)",
                      (uid,url,json.dumps(dict(endpoint=url))))
        p.notice(c,1,eid,"reminder","only","test")
    for d in [0,59,60,61]:
        monkeypatch.setattr(worker,"time",SimpleNamespace(time=lambda:NOW+d))
        worker.send_pending()
        assert module.webpush.call_count==(1 if permanent or d<60 else 2)
    for call in module.webpush.call_args_list:
        assert call.kwargs["subscription_info"]["endpoint"].endswith("fixture-1")
    with db() as c:
        rows=[tuple(r) for r in c.execute("SELECT state,attempts,sent_at FROM deliveries")]
        assert rows==([] if permanent else [("sent",2,NOW+60)])
        assert c.execute("SELECT COUNT(*) FROM push_subscriptions WHERE user_id=2").fetchone()[0]==1


def test_cf057_cf058_cf059_cf060():
    with db(True) as c:
        c.execute("UPDATE users SET role='admin' WHERE id=2")
    student,admin=session(1),session(2)
    rejects(403,p.admin_overview,student)
    p.record_question(student,"Năm 2026",SimpleNamespace(intent="major_filter",status="answered"),2)
    overview=p.admin_overview(admin)
    assert overview["students"]==1 and overview["questions"]==1
    r=p.admin_questions(admin,limit=1,offset=0,q="năm")
    assert r["total"]==1 and r["items"][0]["question"]=="Năm 2026"
    assert p.admin_questions(admin,limit=1,offset=1,q="năm")["items"]==[]
    rejects(403,p.admin_lock,2,student)
    rejects(404,p.admin_lock,2,admin)
    p.admin_lock(1,admin)
    assert p.admin_overview(admin)["locked"]==1 and auth.user_for(student) is None
    p.admin_unlock(1,admin)
    assert p.admin_overview(admin)["locked"]==0 and auth.user_for(student) is None


def test_cf071_cf072(monkeypatch):
    a,b=session(1),session(2)
    url="https://fcm.googleapis.com/m3-fixture"
    body=p.PushSub(endpoint=url,keys={"auth":"a"*24,"p256dh":"b"*88})
    stop=p.Endpoint(endpoint=url)
    monkeypatch.setattr(p,"push_config",lambda:{"enabled":False})
    rejects(503,p.subscribe,body,a)
    monkeypatch.setattr(p,"push_config",lambda:{"enabled":True})
    for _ in range(2):
        p.subscribe(body,a)
    p.unsubscribe(stop,b)
    with db() as c:
        assert [r[0] for r in c.execute("SELECT user_id FROM push_subscriptions")]==[1]
    p.unsubscribe(stop,a)
    with db() as c:
        assert not c.execute("SELECT 1 FROM push_subscriptions").fetchall()


def test_cf080_cf082_cf083_cf084():
    with db(True) as c:
        c.execute("UPDATE users SET role='admin' WHERE id=2")
    a,admin=session(1),session(2)
    url=URL+"m3/"
    src=p.MonitorSource(url=url,label="M3")
    rejects(403,p.add_monitor_source,src,a)
    p.add_monitor_source(src,admin)
    for state in ["pause","resume"]:
        p.source_action(p.SourceAction(url=url,action=state),admin)
        with db() as c:
            assert c.execute("SELECT enabled FROM monitor_sources WHERE url=?",(url,)).fetchone()[0]==int(state=="resume")
    worker.save_snapshot(url,"First")
    worker.save_snapshot(url,"Nộp hồ sơ phương thức 1a chậm nhất 17 giờ ngày 20/6/2027.")
    with db() as c:
        cid=c.execute("SELECT id FROM changes WHERE url=?",(url,)).fetchone()[0]
    p.review(cid,p.Review(note="Checked"),admin)
    with db() as c:
        assert tuple(c.execute("SELECT review_note,reviewed_at FROM changes WHERE id=?",(cid,)).fetchone())==("Checked",NOW)
    item=next(x for x in p.candidates(admin)["items"] if x["url"]==url)
    decision=p.CandidateDecision(decision="rejected")
    rejects(403,p.candidate_decision,item["id"],decision,a)
    p.candidate_decision(item["id"],decision,admin)
    rejects(409,p.candidate_decision,item["id"],decision,admin)
    remove=p.SourceAction(url=url,action="remove")
    p.source_action(remove,admin)
    rejects(404,p.source_action,remove,admin)


def test_cf113_cf114(monkeypatch):
    payload=b"<main><nav>discard</nav><p>"+b"Announcement "*10+b"</p></main>"
    clean=worker.normalized_page(payload)
    assert "discard" not in clean and clean.count("Announcement")==10
    client=MagicMock()
    res=client.return_value.__enter__.return_value.stream.return_value.__enter__.return_value
    res.iter_bytes.side_effect=[[payload],[b"x"*2000001]]
    monkeypatch.setattr(worker.httpx,"Client",client)
    with pytest.raises(ValueError,match="Not registered"):
        worker.fetch_source(URL+"absent/")
    client.assert_not_called()
    assert worker.fetch_source(URL)==clean
    with pytest.raises(ValueError,match="exceeds limit"):
        worker.fetch_source(URL)


def test_it007_cf099_cf101_cf102_cf103_cf104(monkeypatch):
    # Needs real bcrypt. The only mocked dependency here is SMTP.
    from fastapi import Response
    from http.cookies import SimpleCookie
    auth.create_admin("admin@example.test","m3admin","Admin1!sample")
    send=Mock()
    monkeypatch.setattr(auth,"send_otp",send)
    auth.issue_otp(MAIL,"register")
    password="Local1!fixture"
    form=auth.Registration(email=MAIL,username="local123",password=password,code=send.call_args.args[1])
    assert auth.register(form)["ok"]
    rejects(400,auth.register,form)
    with db() as c:
        assert c.execute("SELECT role FROM users WHERE username='m3admin'").fetchone()[0]=="admin"
        uid,digest=c.execute("SELECT id,password_hash FROM users WHERE email=?",(MAIL,)).fetchone()
        assert digest!=password and auth.bcrypt.checkpw(password.encode(),digest.encode())
    def signed_in(pwd):
        response=Response()
        assert auth.login(auth.Login(identifier=MAIL,password=pwd),response)["user"]["id"]==uid
        cookie=SimpleCookie(response.headers["set-cookie"])[auth.COOKIE]
        assert cookie["httponly"] and cookie["samesite"].lower()=="strict"
        return SimpleNamespace(cookies={auth.COOKIE:cookie.value})
    a,b=signed_in(password),signed_in(password)
    assert a.cookies!=b.cookies
    with db() as c:
        tokens={r[0] for r in c.execute("SELECT token_hash FROM sessions WHERE user_id=?",(uid,))}
        assert tokens=={auth.token_hash(req.cookies[auth.COOKIE]) for req in (a,b)}
    monkeypatch.setattr(auth,"time",SimpleNamespace(time=lambda:NOW+61))
    auth.issue_otp(MAIL,"reset")
    new="Local2!fixture"
    assert auth.reset(auth.Reset(email=MAIL,password=new,code=send.call_args.args[1]))["ok"]
    assert auth.user_for(a) is None and auth.user_for(b) is None
    fresh=signed_in(new)
    auth.logout(fresh,Response())
    assert auth.user_for(fresh) is None
