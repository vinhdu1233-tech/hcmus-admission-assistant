"""Class contracts CL-001..005 and CL-009..026. CL-006..008 live in test_m3_core."""
import pytest
from pydantic import ValidationError
from src.api import main
from src import product as p, product_auth as a
from src.assistant.ai import ProgramReason, RecommendationOutput

EVENT = dict(title="Test",start="2027-01-01T00:00:00+07:00",end="2027-01-02T00:00:00+07:00")
ENDPOINT="https://example.invalid/fixture"
TASK=dict(id="t1",title="Apply",done=False)
EMAIL="fixture@example.test"
REG=dict(email=EMAIL,password="Test1!abc",code="123456")
CASES=[
 ("CL-001",main.ChatRequest,dict(message="hi",admission_year=2026),dict(admission_year="2026"),"message"),
 ("CL-002",main.Source,dict(title="HCMUS",url=ENDPOINT),dict(admission_year="unknown"),"url"),
 ("CL-003",main.ChatResponse,dict(answer="A",intent="unknown",status="answered"),dict(status="invalid"),"intent"),
 ("CL-004",ProgramReason,dict(code="A",reason="Math"),dict(code=[]),"reason"),
 ("CL-005",RecommendationOutput,dict(recommendations=[]),dict(recommendations=[{}]),"recommendations"),
 ("CL-009",p.EventBody,EVENT,dict(title=""), "start"),
 ("CL-010",p.OfficialEvent,dict(**EVENT,year=2026,method="1a",source_url=ENDPOINT),dict(year=2101),"method"),
 ("CL-011",p.ReminderBody,dict(event_id="e",before_end=[0,1,4,7]),dict(before_end=[False]),"event_id"),
 ("CL-012",p.Follow,dict(method="1b",enabled=True),dict(method="x"),"method"),
 ("CL-013",p.PushSub,dict(endpoint=ENDPOINT,keys={"k":"1"}),dict(keys={"k":[]}),"keys"),
 ("CL-014",p.Endpoint,dict(endpoint=ENDPOINT),dict(endpoint="x"*2049),"endpoint"),
 ("CL-015",p.ProposalDecision,dict(decision="deferred"),dict(decision="reviewed"),"decision"),
 ("CL-016",p.ChecklistTask,TASK,dict(id=""),"title"),
 ("CL-017",p.ChecklistBody,dict(year=2025,method="2",tasks=[TASK]),dict(tasks=[TASK]*81),"year"),
 ("CL-018",p.CandidateDecision,dict(decision="reviewed"),dict(decision="accepted"),"decision"),
 ("CL-019",p.MonitorSource,dict(url=ENDPOINT,label="Test"),dict(label=""),"url"),
 ("CL-020",p.SourceAction,dict(url=ENDPOINT,action="resume"),dict(action="delete"),"action"),
 ("CL-021",p.Review,dict(note="x"*500),dict(note="x"*501),"note"),
 ("CL-022",a.EmailIn,dict(email=EMAIL),dict(email="a"*255),"email"),
 ("CL-023",a.Registration,dict(**REG,username="user"),dict(username="a"*33),"code"),
 ("CL-024",a.Reset,REG,dict(code=123456),"email"),
 ("CL-025",a.Login,dict(identifier="user",password="A1!test"),dict(password="a"*129),"identifier"),
 ("CL-026",a.LogoutBody,{},dict(endpoint="e"*2049),None),
]


@pytest.mark.parametrize("cid,model,good,bad,required",CASES,ids=[x[0] for x in CASES])
def test_schema(cid,model,good,bad,required):
    obj=model.model_validate(good)
    assert model.model_validate_json(obj.model_dump_json())==obj
    with pytest.raises(ValidationError) as err:
        model.model_validate({**good,**bad})
    assert next(iter(bad)) in {e["loc"][0] for e in err.value.errors()}
    if required:
        with pytest.raises(ValidationError) as err:
            model.model_validate({k:v for k,v in good.items() if k!=required})
        assert any(x["loc"]==(required,) and x["type"]=="missing" for x in err.value.errors())
    else:
        assert obj.endpoint is None
