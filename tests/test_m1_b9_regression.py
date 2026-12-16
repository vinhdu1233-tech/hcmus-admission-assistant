"""B9 regression: DB resource ownership, explicit intersection, and budget routing."""
import re
import sqlite3

import pytest
from src.database import db
from src.assistant.ai import _validate
from src.assistant.conversation import ConversationManager
from src.assistant.knowledge import tuition_values
from src.assistant.router import detect_intent


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setenv('HCMUS_DB_PATH', str(tmp_path / 'admissions.sqlite3'))
    monkeypatch.setenv('AI_PROVIDER', 'none')
    monkeypatch.setenv('AI_EMBEDDINGS', '0')
    db.initialize_database()


@pytest.mark.parametrize('func,args', [
    ('initialize_database', ()), ('search_majors', (2026, 'A01')),
    ('all_majors', (2026,)), ('get_methods', (2026,)), ('count_majors', (2026,)),
])
def test_connection_closed_on_return(monkeypatch, func, args):
    original = db.connect
    opened = []
    def tracked(*a, **kw):
        con = original(*a, **kw)
        opened.append(con)
        return con
    monkeypatch.setattr(db, 'connect', tracked)
    try:
        getattr(db, func)(*args)
        assert opened
        for con in opened:
            with pytest.raises(sqlite3.ProgrammingError, match='closed'):
                con.execute('SELECT 1')
    finally:
        for con in opened:
            con.close()


def codes(text):
    return set(re.findall(r'(?<!\w)7\d{4}[a-z0-9]\d(?:_[A-Z]+)?(?!\w)', text))


@pytest.mark.parametrize('left,right', [('A00','A01'),('A01','A00'),('B00','A00'),('A01','D07'),('A00','D01')])
def test_explicit_intersection(left, right):
    mgr = ConversationManager()
    expected = {r['code'] for r in db.search_majors(2026, left, 50)} & {r['code'] for r in db.search_majors(2026, right, 50)}
    assert expected
    if {left,right} == {'A00','A01'}:
        assert len(expected) == 26
    answer = mgr.answer(f'Năm 2026 ngành nào xét cả {left} và {right}?', None, 'new')
    assert answer['status'] == 'answered'
    assert codes(answer['answer']) == expected
    assert answer['sources'] and all(s['admission_year'] == 2026 for s in answer['sources'])


@pytest.mark.parametrize('query,status', [
    ('Năm 2026 ngành nào xét A00 hoặc A01?', 'clarification_needed'),
    ('Năm 2026 ngành nào không xét cả A00 và A01?', 'clarification_needed'),
    ('Năm 2026 ngành nào xét cả A00 và Z99?', 'insufficient_evidence'),
    ('Năm 2027 ngành nào xét cả A00 và A01?', 'insufficient_evidence'),
    ('Ngành nào xét cả A00 và A01?', 'clarification_needed'),
])
def test_ambiguous_or_unsupported_intersection(query, status):
    result = ConversationManager().answer(query, None, 'new')
    assert result['status'] == status and not codes(result['answer'])


def test_intersection_count():
    result = ConversationManager().answer('Có bao nhiêu ngành xét cả A00 và A01 năm 2026?', None, 'new')
    assert result['status'] == 'answered' and '26 ngành' in result['answer']
    assert result['sources']


@pytest.mark.parametrize('query,combo', [
    ('Em thích lập trình, chỉ chọn ngành học phí dưới 45 triệu đồng/năm, năm 2026.', None),
    ('Em thích lập trình, xét A01 và học phí dưới 45 triệu/năm năm 2026.', 'A01'),
])
@pytest.mark.parametrize('prior', [False, True])
def test_budget_recommendation(query, combo, prior):
    mgr = ConversationManager()
    if prior:
        mgr.answer('Em thích sinh học, nên chọn ngành nào năm 2026?', None, 'new')
    assert detect_intent(query) == 'major_exploration'
    result = mgr.answer(query, None, 'new')
    assert result['intent'] == 'major_exploration' and result['status'] == 'answered'
    selected = codes(result['answer'])
    assert selected and selected & {'7480201_NN','7480107'}
    rows = {r['code']:r for r in db.all_majors(2026)}
    assert all(tuition_values(c) and max(tuition_values(c)) < 45_000_000 for c in selected)
    if combo:
        assert all(combo in rows[c]['combinations'].split(', ') for c in selected)
    assert any(s['url'].endswith('/hoc-phi/') for s in result['sources'])


def test_plain_tuition_lookup_unchanged():
    assert detect_intent('Học phí ngành Trí tuệ nhân tạo năm 2026 là bao nhiêu?') == 'tuition_lookup'


def test_ai_validation_guard_retained():
    candidates = [{'code':'7480107'}]
    assert _validate({'recommendations':[{'code':'7480107','reason':'Lý do phù hợp với sở thích.'}]}, candidates)
    assert _validate({'recommendations':[{'code':'unknown','reason':'Lý do phù hợp với sở thích.'}]}, candidates) is None
    assert _validate({'recommendations':[{'code':'7480107','reason':'x'*301}]}, candidates) is None
