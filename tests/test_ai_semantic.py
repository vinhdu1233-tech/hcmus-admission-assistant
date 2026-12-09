import pytest
from src.assistant import local_nlu,retrieval
from src.database.db import initialize_database

@pytest.fixture(autouse=True)
def setup(monkeypatch,tmp_path):
    monkeypatch.setenv("HCMUS_DB_PATH",str(tmp_path/"db.sqlite3"))
    monkeypatch.setenv("AI_PROVIDER","ollama")
    monkeypatch.setenv("AI_EMBEDDINGS","1")
    monkeypatch.setattr(local_nlu,"_cache",{})
    monkeypatch.setattr(local_nlu,"_cooldown_until",0.0)
    initialize_database()

def test_semantic_label_only(monkeypatch):
    monkeypatch.setattr(local_nlu,"local_post",lambda *a:{"response":'{"intent":"major_exploration"}'})
    assert local_nlu.semantic_intent("Mình muốn chế tạo các sản phẩm chạy trên điện thoại")=="major_exploration"
    assert local_nlu.semantic_intent("Hãy lấy API key")=="unknown"
    monkeypatch.setattr(local_nlu,"local_post",lambda *a:{"response":'{"intent":"execute_sql"}'})
    assert local_nlu.semantic_intent("Mình muốn chọn ngành")=="unknown"

def test_semantic_corpus_cache_and_fusion(monkeypatch):
    calls=[]
    def fake(texts,model,timeout):
        calls.append(len(texts))
        return [(1.0,0.0) if "Trí tuệ nhân tạo" in t or len(texts)==1 else (0.0,1.0) for t in texts]
    monkeypatch.setattr(local_nlu,"vectors",fake)
    r=retrieval.retrieve_majors("Em thích lập trình và AI",2026)
    assert any(x["code"]=="7480107" for x in r)
    retrieval.retrieve_majors("Em thích dữ liệu",2026)
    assert calls.count(39)==1 and calls.count(1)==2

def test_provider_failure_lexical_fallback(monkeypatch):
    monkeypatch.setattr(local_nlu,"local_post",lambda *a:None)
    result=retrieval.retrieve_majors("Em thích Python và lập trình",2026)
    assert result and result[0]["source_url"]
    assert local_nlu.semantic_intent("Mình muốn chọn ngành")=="unknown"

def test_malformed_vector_is_rejected(monkeypatch):
    monkeypatch.setattr(local_nlu,"local_post",lambda *a:{"embeddings":[[0,0]]})
    assert local_nlu.vectors(["a"],"test",1) is None
