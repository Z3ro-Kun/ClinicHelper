import io
import json
import wave
import zipfile
import pytest
from fastapi import HTTPException
from app.main import create_case, resolve, Resolution
from app.models import CaseInput
from app.store import transaction, get, save
from app import documents, nexus
from app.workflow import (PlanInput, draft_plan, ReviewTranslation, generate_audio, Approval, release,
                          family_plan, family_audio, ask, Question, human_answer, HumanAnswer,
                          correct, Correction)
from test_workflow import sample


@pytest.fixture
def case(tmp_path, monkeypatch):
    monkeypatch.setenv('DATABASE_PATH', str(tmp_path / 'core.db'))
    c = create_case(CaseInput.model_validate(sample()), 'reviewer')
    for f in c['flags']:
        c = resolve(c['id'], f['id'], Resolution(action='verified_absent', value=None,
                    reason='Verified synthetic omission', evidence='Source review', expected_revision=c['revision']), 'reviewer')
    return c


def wav(seconds):
    b = io.BytesIO()
    with wave.open(b, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000)
        w.writeframes(b'\0\0' * (8000 * seconds))
    return b.getvalue()


def prepare_plan(c, monkeypatch, seconds=65):
    monkeypatch.setenv('TTS_ENABLED', 'true')
    translated = {'lines': ['समीक्षा निर्देश'], 'questions': [['कब समीक्षा है?']], 'audio_script': 'यह स्वीकृत योजना का परीक्षण है।'}
    monkeypatch.setattr(nexus, 'chat', lambda *a: (translated, {'usage': {'total_tokens': 20}}))
    c = draft_plan(c['id'], PlanInput(expected_revision=c['revision'], language='hi',
                   lines=[{'text': 'Verified review instruction', 'evidence': 'Coordinator confirmation', 'questions': ['When is review?']}],
                   audio_script='This is the verified test script.'), 'reviewer')
    monkeypatch.setattr(nexus, 'speech', lambda *a: (wav(seconds), {'usage': None}))
    return generate_audio(c['id'], ReviewTranslation(expected_revision=c['revision'], translated=translated, confirmed=True), 'reviewer')


def test_release_questions_and_revocation(case, monkeypatch):
    with pytest.raises(HTTPException):
        family_plan(case['id'], 'Bearer wrong')
    case = prepare_plan(case, monkeypatch)
    result = release(case['id'], Approval(expected_revision=case['revision'], confirmed=True), 'reviewer')
    auth = 'Bearer ' + result['family_token']
    plan = family_plan(case['id'], auth)
    assert 'input' not in plan and 'sources' not in plan
    assert family_audio(case['id'], auth).media_type == 'audio/wav'
    assert ask(case['id'], Question(text='When is review?'), auth)['status'] == 'answered'
    unsupported = ask(case['id'], Question(text='Can I give a double dose if he misses one?'), auth)
    assert unsupported['status'] == 'pending' and unsupported['answer'] is None
    with transaction() as db:
        c = get(db, case['id'])
    c = human_answer(c['id'], unsupported['id'], HumanAnswer(expected_revision=c['revision'], answer='Clinician-reviewed reply', evidence='Verified clarification', confirmed=True), 'reviewer')
    assert family_plan(c['id'], auth)['questions'][-1]['answer'] == 'Clinician-reviewed reply'
    correct(c['id'], Correction(expected_revision=c['revision'], extraction=CaseInput.model_validate(sample()), reason='Corrected a source reading'), 'reviewer')
    with pytest.raises(HTTPException):
        family_plan(c['id'], auth)


def test_audio_duration_gate(case, monkeypatch):
    c = prepare_plan(case, monkeypatch, 10)
    with pytest.raises(HTTPException) as e:
        release(c['id'], Approval(expected_revision=c['revision'], confirmed=True), 'reviewer')
    assert e.value.status_code == 409


def test_open_flags_block_plan(case, monkeypatch):
    with transaction() as db:
        c = get(db, case['id']); c['flags'][0]['status'] = 'escalated'; save(db, c)
    monkeypatch.setattr(nexus, 'chat', lambda *a: pytest.fail('Model must not be called'))
    with pytest.raises(HTTPException):
        draft_plan(c['id'], PlanInput(expected_revision=c['revision'], language='hi', lines=[{'text':'text','evidence':'source'}], audio_script='A sufficiently long script'), 'reviewer')


def test_document_source_validation(monkeypatch):
    data = sample()['summary']
    monkeypatch.setattr(nexus, 'chat', lambda *a: (data, {}))
    result, _ = documents.extract(documents.text_source('Source line'), 'summary')
    assert result.document_id == 'summary'
    data['medicines'][0]['name']['sources'][0]['line'] = 99
    with pytest.raises(HTTPException):
        documents.extract(documents.text_source('Source line'), 'summary')


def test_invalid_uploads():
    for raw, name in [(b'', 'a.txt'), (b'not an image', 'a.png'), (b'x', 'a.exe')]:
        with pytest.raises(HTTPException):
            documents.prepare(raw, name)


def test_docx_text_is_read_without_executing_embedded_content():
    buffer = io.BytesIO()
    xml = (b'<?xml version="1.0" encoding="UTF-8"?>'
           b'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
           b'<w:body><w:p><w:r><w:t>Metoprolol 25 mg twice daily</w:t></w:r></w:p></w:body></w:document>')
    with zipfile.ZipFile(buffer, 'w') as archive:
        archive.writestr('word/document.xml', xml)
    source = documents.prepare(buffer.getvalue(), 'summary.docx')
    assert source['kind'] == 'text'
    assert source['lines'] == ['Metoprolol 25 mg twice daily']


def test_image_evidence_requires_region_and_page(monkeypatch):
    data = sample()['summary']
    monkeypatch.setattr(nexus, 'chat', lambda *a: (data, {}))
    with pytest.raises(HTTPException):
        documents.extract({'kind':'image','pages':['data:image/jpeg;base64,AA==']}, 'summary')


def test_no_example_loader():
    from app.main import STATIC, home
    assert 'Load synthetic example' not in home()
    assert "$('demo')" not in (STATIC / 'app.js').read_text(encoding='utf-8')
