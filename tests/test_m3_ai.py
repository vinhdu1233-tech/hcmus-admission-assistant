"""Model boundary tests. Fixtures only: no external model requests."""
import json
from io import BytesIO
from unittest.mock import Mock
from urllib import request
from urllib.error import HTTPError

import pytest
from src.assistant import ai, dialogue as d, local_nlu as n, conversation_engine as engine

ROW = {"code":"7480107","name":"Artificial intelligence","tags":["AI"]}
ITEM = {"code":ROW["code"],"reason":"Matches the stated focus on AI."}


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    for key,value in {"AI_PROVIDER":"ollama","OLLAMA_BASE_URL":"http://127.0.0.1:11434",
                      "AI_NATURAL_CONVERSATION":"1","OLLAMA_MODEL":"test",
                      "AI_SEMANTIC_ROUTING":"1","AI_EMBEDDINGS":"1"}.items():
        monkeypatch.setenv(key,value)
    monkeypatch.setattr(n,"_cache",{})
    monkeypatch.setattr(n,"_cooldown_until",0.0)
    monkeypatch.setattr(request,"build_opener",Mock(side_effect=AssertionError("unexpected network")))


def reply(mp,body,status=200):
    opener=Mock()
    if isinstance(body,Exception):
        opener.open.side_effect=body
    else:
        raw=body if isinstance(body,bytes) else json.dumps({"response":json.dumps(body)}).encode()
        stream=BytesIO(raw)
        stream.status=status
        opener.open.return_value=stream
    mp.setattr(request,"build_opener",Mock(return_value=opener))
    return opener.open


@pytest.mark.parametrize("payload", [None,{},{"recommendations":[None]},
    {"recommendations":[ITEM,ITEM]},{"recommendations":[dict(ITEM,code="NO_CODE")]},
    {"recommendations":[dict(ITEM,reason="short")]},{"recommendations":[dict(ITEM,reason="x"*301)]},
    {"recommendations":[ITEM]*4},{"recommendations":[]}])
def test_cf008_reject_invalid(payload):
    assert ai._validate(payload,[ROW]) is None


@pytest.mark.parametrize("length",[8,300])
def test_cf008_reason_boundary(length):
    item=dict(ITEM,reason="a"*length)
    assert ai._validate({"recommendations":[item]},[ROW])=={ROW["code"]:item["reason"]}


@pytest.mark.parametrize("body,status",[(TimeoutError(),200),(b"{}",503),(b"{" ,200),
    pytest.param(b"x"*65537,200,id="over-64KiB"),({"recommendations":[dict(ITEM,code="unlisted")]},200)])
def test_cf010_unusable_reply(monkeypatch,body,status):
    call=reply(monkeypatch,body,status)
    assert ai._explain_ollama("test",[ROW]) is None
    call.assert_called_once()


def test_cf011_supported_code_only(monkeypatch):
    reply(monkeypatch,{"recommendations":[ITEM]})
    assert ai.explain_with_ai("test",[ROW])=={ROW["code"]:ITEM["reason"]}
    monkeypatch.setenv("AI_PROVIDER","none")
    assert ai.explain_with_ai("test",[ROW]) is None
    assert ai.explain_with_ai("test",[]) is None


@pytest.mark.parametrize("key,value",[("OLLAMA_MODEL",""),("OLLAMA_MODEL","m"*121),
                                     ("OLLAMA_BASE_URL","https://example.invalid")])
def test_cf010_no_request(monkeypatch,key,value):
    monkeypatch.setenv(key,value)
    assert ai._explain_ollama("test",[ROW]) is None
    request.build_opener.assert_not_called()


@pytest.mark.parametrize("message",["Chào bạn, học phí?", "Xin chào A01", "Chào 2026",
                                    "Hôm nay có deadline không?", "Tôi muốn mua sách"])
def test_cf019_non_social_question(message):
    assert engine.natural_response(message) is None


@pytest.mark.parametrize("text",["Cam kết trúng tuyển", "Đã lưu", "https://example.invalid",
                                 "Năm 2027", "ok",pytest.param("x"*801,id="over-800")])
def test_cf019_unsupported_claims(monkeypatch,text):
    post=Mock(return_value={"response":json.dumps({"reply":text})})
    monkeypatch.setattr(engine,"local_post",post)
    assert engine.natural_response("Xin chào") is None
    post.assert_called_once()


@pytest.mark.parametrize("text,action,indices",[
    ("","new",()),("So sánh ngành 1 với ngành 2","compare",(1,2)),
    ("so sánh","compare",()),("ngành thứ hai học gì","detail",(2,)),
    ("học phí ngành 1","tuition",()),("điểm chuẩn","new",()),("thử vẽ","new",())])
def test_cf022_decisions(text,action,indices):
    result=d.decide_rules(text,waiting_for_interest=True,selected_codes=("a","b"))
    assert (result.action,result.indices)==(action,indices)


@pytest.mark.parametrize("payload",[b"{",pytest.param(b"x"*16385,id="over-16KiB"),{"action":"unknown_action"},
    {"action":"detail","indices":[4]}, {"action":"detail","indices":[True]},
    {"action":"interest","focus":123}, {"action":"interest","focus":"x"*161}])
def test_cf023_reject_invalid(monkeypatch,payload):
    call=reply(monkeypatch,payload)
    assert d.decide_ollama("data",question="?",year=2026,followup_prompt="",candidate_names=[])==d.Decision()
    call.assert_called_once()


def test_cf023_preserve_focus(monkeypatch):
    reply(monkeypatch,{"action":"interest","focus":"imaginary","indices":[]})
    result=d.decide_ollama("sinh học",question="?",year=2026,followup_prompt="",candidate_names=[])
    assert result==d.Decision("interest","sinh học",())


@pytest.mark.parametrize("raw,expected",[(b"{}",{}),(b"{} ",None),(b"xx",None),
    (TimeoutError(),None),(HTTPError("http://127.0.0.1",503,"offline",{},None),None)])
def test_cf029_transport(monkeypatch,raw,expected):
    call=reply(monkeypatch,raw)
    assert n.local_post("/api/embed",{},1,2)==expected
    call.assert_called_once()


def test_cf029_unknown_route():
    assert n.local_post("/other",{},1,50) is None
    request.build_opener.assert_not_called()


@pytest.mark.parametrize("message",["otp", "a"*501])
def test_cf030_skip_private(monkeypatch,message):
    post=Mock()
    monkeypatch.setattr(n,"local_post",post)
    assert n.semantic_intent(message)=="unknown"
    post.assert_not_called()


@pytest.mark.parametrize("rows", [[],[[],[]],[[1],[1,2]],[[False],[1]],[[0],[2]],
                                   [[float("inf")],[1]],[[1e300],[2]]])
def test_cf031_vectors(monkeypatch,rows):
    monkeypatch.setattr(n,"local_post",lambda *args:{"embeddings":rows})
    assert n.vectors(["a","b"],"fake",2) is None


def test_cf032_corpus_cache(monkeypatch):
    vectors=Mock(side_effect=[[(1.,0.)],[(1.,0.)],[(0.,1.)],[(1.,)]])
    monkeypatch.setattr(n,"vectors",vectors)
    assert n.semantic_rank("match",[ROW])==[(ROW["code"],1.)]
    assert n.semantic_rank("orthogonal",[ROW])==[]
    assert n.semantic_rank("wrong dimension",[ROW])==[]
    assert vectors.call_count==4


def test_cf032_cooldown(monkeypatch):
    vectors=Mock(return_value=None)
    monkeypatch.setattr(n,"vectors",vectors)
    assert n.semantic_rank("a",[ROW])==[]
    assert n.semantic_rank("b",[ROW])==[]
    vectors.assert_called_once()
