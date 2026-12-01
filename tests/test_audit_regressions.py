import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.workflow import invalidate, answer_question
from test_sessions_ui import released_text_case
from app.store import transaction, get, save


def test_invalidation_clears_old_answers():
    case = {'plan': {}, 'family_hash': 'old', 'questions': [
        {'status': 'answered', 'answer': 'Old instructions', 'evidence': 'old review'}]}
    invalidate(case)
    assert case['questions'][0]['answer'] is None
    assert case['questions'][0]['status'] == 'pending'
    assert 'plan' not in case and 'family_hash' not in case


def test_old_approved_answer_is_not_reused():
    case = {'plan': {'approval_id': 'new', 'original': {'lines': []}},
            'questions': [{'text': 'When?', 'status': 'answered', 'answer': 'Old answer',
                           'evidence': 'Old review', 'approval_id': 'old'}]}
    assert answer_question(case, 'When?') is None


def test_family_session_revoked_when_release_code_changes(monkeypatch, tmp_path):
    case_id, code = released_text_case(monkeypatch, tmp_path)
    client = TestClient(app)
    assert client.post('/family/auth', json={'case_id': case_id, 'access_code': code}).status_code == 200
    assert client.get(f'/family/{case_id}/plan').status_code == 200
    with transaction() as db:
        case = get(db, case_id)
        case['family_hash'] = 'replacement'
        save(db, case)
    assert client.get(f'/family/{case_id}/plan').status_code == 403
