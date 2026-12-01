from fastapi.testclient import TestClient

from app.main import app, create_case, resolve, Resolution
from app.models import CaseInput
from app.workflow import (PlanInput, ReviewTranslation, Approval, draft_plan,
                          review_text_plan, release)
from app import nexus
from test_workflow import sample


def security_env(monkeypatch, tmp_path):
    monkeypatch.setenv('DATABASE_PATH', str(tmp_path / 'sessions.db'))
    monkeypatch.setenv('COORDINATOR_TOKEN', 'c' * 32)
    monkeypatch.setenv('COORDINATOR_USERNAME', 'nurse')
    monkeypatch.setenv('COORDINATOR_PASSWORD', 'safe-local-password')
    monkeypatch.setenv('SESSION_SECRET', 's' * 32)
    monkeypatch.setenv('TTS_ENABLED', 'false')


def released_text_case(monkeypatch, tmp_path):
    security_env(monkeypatch, tmp_path)
    case = create_case(CaseInput.model_validate(sample()), 'coordinator:test')
    for flag in case['flags']:
        case = resolve(case['id'], flag['id'], Resolution(
            action='verified_absent', value=None, reason='Verified synthetic omission',
            evidence='Source review', expected_revision=case['revision']), 'coordinator:test')
    translated = {'lines': ['स्वीकृत निर्देश'], 'questions': [['समीक्षा कब है?']],
                  'audio_script': 'यह स्वीकृत देखभाल योजना है।'}
    monkeypatch.setattr(nexus, 'chat', lambda *args: (translated, {'usage': {'total_tokens': 20}}))
    case = draft_plan(case['id'], PlanInput(
        expected_revision=case['revision'], language='hi',
        lines=[{'text': 'Verified instruction', 'evidence': 'Source review',
                'questions': ['When is review?']}],
        audio_script='This is the approved care plan.'), 'coordinator:test')
    case = review_text_plan(case['id'], ReviewTranslation(
        expected_revision=case['revision'], translated=translated, confirmed=True), 'coordinator:test')
    access = release(case['id'], Approval(expected_revision=case['revision'], confirmed=True), 'coordinator:test')
    return case['id'], access['family_token']


def test_coordinator_login_uses_http_only_session(monkeypatch, tmp_path):
    security_env(monkeypatch, tmp_path)
    client = TestClient(app)
    entry = client.get('/', follow_redirects=False)
    assert entry.status_code == 303 and entry.headers['location'] == '/family'
    assert 'Are you a care coordinator?' in client.get('/family').text
    assert 'Coordinator token' not in client.get('/coordinator').text
    assert 'id="case-error"' in client.get('/coordinator').text
    assert client.post('/auth/login', json={'name': 'nurse', 'credential': 'wrong'}).status_code == 401
    response = client.post('/auth/login', json={'name': 'nurse', 'credential': 'safe-local-password'})
    assert response.status_code == 200
    assert 'httponly' in response.headers['set-cookie'].lower()
    assert client.get('/auth/me').json()['name'] == 'nurse'
    assert client.get('/cases/not-found').status_code == 404


def test_tts_cold_allows_reviewed_text_and_family_chat(monkeypatch, tmp_path):
    case_id, access_code = released_text_case(monkeypatch, tmp_path)
    client = TestClient(app)
    login = client.post('/family/auth', json={'case_id': case_id, 'access_code': access_code})
    assert login.status_code == 200
    plan = client.get(f'/family/{case_id}/plan').json()
    assert plan['audio_available'] is False
    assert client.get(f'/family/{case_id}/audio').status_code == 404
    upload = client.post(f'/family/{case_id}/questions/attachment',
                         data={'caption': 'Please review this document'},
                         files={'attachment': ('note.txt', b'Synthetic follow-up note', 'text/plain')})
    assert upload.status_code == 200
    assert upload.json()['status'] == 'pending'
