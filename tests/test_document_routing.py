import io
import zipfile

import pytest
from fastapi import HTTPException
from PIL import Image

from app import documents


def png():
    stream = io.BytesIO()
    Image.new('RGB', (40, 40), 'white').save(stream, 'PNG')
    return stream.getvalue()


def test_docx_embedded_image_is_preserved_and_sent_to_vision(monkeypatch):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w') as archive:
        archive.writestr('word/document.xml', '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:p><w:r><w:t>Supplied text</w:t></w:r></w:p></w:document>')
        archive.writestr('word/media/image1.png', png())
    source = documents.prepare(stream.getvalue(), 'test.docx')
    assert source['kind'] == 'mixed'
    assert source['lines'] == ['Supplied text']
    def chat(variable, prompt, content):
        assert variable == 'NEXUS_VISION_MODEL'
        assert 'Supplied text' in content[0]['text']
        assert content[1]['type'] == 'image_url'
        return empty(), {}
    monkeypatch.setattr(documents.nexus, 'chat', chat)
    documents.extract(source, 'summary')


def empty():
    return dict(document_id='summary', medicines=[], follow_up=[], warning_signs=[],
                unreadable_regions=[], care_instructions=[], unrecognized_items=[])


@pytest.mark.parametrize('image', [False, True])
def test_routing_and_empty_collections(monkeypatch, image):
    monkeypatch.delenv('NEXUS_EXTRACTION_MODEL', raising=False)
    source = documents.prepare(png(), 'test.png') if image else documents.text_source('Viral fever with throat ache.')
    def chat(variable, prompt, content):
        assert variable == 'NEXUS_VISION_MODEL'
        assert 'ALWAYS include every root key' in prompt
        return empty(), {}
    monkeypatch.setattr(documents.nexus, 'chat', chat)
    result, _ = documents.extract(source, 'summary')
    assert result.medicines == []


def test_missing_collection_still_rejected(monkeypatch):
    data = empty()
    del data['medicines']
    monkeypatch.setattr(documents.nexus, 'chat', lambda *args: (data, {}))
    with pytest.raises(HTTPException, match='medicines: missing'):
        documents.extract(documents.text_source('Supplied text'), 'summary')


def test_reported_summary_live_response_regression(monkeypatch):
    data = empty()
    data['unrecognized_items'] = [{'value': 'Viral fever with throat ache.', 'status': 'present',
                                   'sources': [{'document_id': 'summary', 'line': 1}]}]
    monkeypatch.setattr(documents.nexus, 'chat', lambda *args: (data, {}))
    result, _ = documents.extract(documents.text_source('Viral fever with throat ache.'), 'summary')
    assert not result.warning_signs
    assert result.unrecognized_items[0].sources[0].line == 1


def test_mixed_source_rejects_invalid_image_reference(monkeypatch):
    data = empty()
    data['unrecognized_items'] = [{'value': 'Supplied text', 'status': 'present',
                                   'sources': [{'document_id': 'summary', 'page': 2,
                                                'region': [0.1, 0.1, 0.9, 0.9]}]}]
    monkeypatch.setattr(documents.nexus, 'chat', lambda *args: (data, {}))
    source = dict(kind='mixed', lines=['Supplied text'], pages=[documents.image_data(png())])
    with pytest.raises(HTTPException, match='invalid source references'):
        documents.extract(source, 'summary')


def test_pdf_pages_go_to_vision():
    import fitz
    with fitz.open() as pdf:
        page = pdf.new_page()
        page.insert_image(fitz.Rect(20, 20, 100, 100), stream=png())
        source = documents.prepare(pdf.tobytes(), 'scanned.pdf')
    assert source['kind'] == 'image'
    assert len(source['pages']) == 1


def test_intake_text_and_image_without_summary_upload(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    from app.main import app
    from test_sessions_ui import security_env
    security_env(monkeypatch, tmp_path)
    calls = []
    def chat(variable, prompt, content):
        calls.append(variable)
        result = empty()
        if isinstance(content, list):
            result['document_id'] = 'prescription'
        else:
            result['unrecognized_items'] = [{'value': 'Viral fever with throat ache.', 'status': 'present',
                                            'sources': [{'document_id': 'summary', 'line': 1}]}]
        return result, {}
    monkeypatch.setattr(documents.nexus, 'chat', chat)
    with TestClient(app) as client:
        assert client.post('/auth/login', json={'name': 'nurse', 'credential': 'safe-local-password'}).status_code == 200
        response = client.post('/intake', data={'patient_alias': 'Synthetic case',
                               'summary_text': 'Viral fever with throat ache.', 'synthetic_confirmed': 'true'},
                               files={'prescription': ('test.png', png(), 'image/png')})
    assert response.status_code == 200, response.text
    assert len(calls) == 2
    assert response.json()['status'] == 'review_required'
    assert any(flag['kind'] == 'prescription_review' for flag in response.json()['flags'])


def test_nurse_correction_requires_real_source_and_reconciles(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    from app.main import app
    from test_sessions_ui import security_env
    security_env(monkeypatch, tmp_path)
    def chat(variable, prompt, content):
        doc = 'prescription' if isinstance(content, list) else 'summary'
        return {**empty(), 'document_id': doc}, {}
    monkeypatch.setattr(documents.nexus, 'chat', chat)
    with TestClient(app) as client:
        client.post('/auth/login', json={'name': 'nurse', 'credential': 'safe-local-password'})
        response = client.post('/intake', data={'patient_alias': 'Demo case', 'summary_text': 'Synthetic discharge',
                                               'synthetic_confirmed': 'true'},
                               files={'prescription': ('photo.png', png(), 'image/png')})
        assert response.status_code == 200, response.text
        case = response.json()
        assert any(f['kind'] == 'prescription_review' and f['status'] == 'open' for f in case['flags'])
        assert client.get(f"/cases/{case['id']}/readiness").json()['release_allowed'] is False
        field = lambda value, source: {'value': value, 'status': 'present', 'sources': [source]}
        image_source = {'document_id': 'prescription', 'page': 1, 'region': [0, 0, 1, 1]}
        med = {'name': field('Example medicine', image_source),
               'dose': field('Example dose', image_source),
               'frequency': field('Example frequency', image_source),
               'duration': {'value': None, 'status': 'missing', 'sources': []}}
        extraction = case['input']
        extraction['prescription']['medicines'] = [med]
        body = {'expected_revision': case['revision'], 'reason': 'Checked original photo carefully',
                'extraction': extraction}
        invalid = {**body, 'extraction': __import__('copy').deepcopy(extraction)}
        invalid['extraction']['prescription']['medicines'][0]['name']['sources'][0]['page'] = 2
        failure = client.post(f"/cases/{case['id']}/correct", json=invalid)
        assert failure.status_code == 422
        corrected = client.post(f"/cases/{case['id']}/correct", json=body)
        assert corrected.status_code == 200, corrected.text
        updated = corrected.json()
        assert updated['input']['prescription']['medicines'][0]['name']['value'] == 'Example medicine'
        assert not any(f['kind'] == 'prescription_review' for f in updated['flags'])
        assert any(f['kind'] == 'missing_item' for f in updated['flags'])
        assert client.get(f"/cases/{case['id']}/readiness").json()['release_allowed'] is False


def test_existing_empty_prescription_case_gains_review_blocker(monkeypatch, tmp_path):
    from app.main import create_case, read_case, readiness
    from app.models import CaseInput
    from app.store import transaction, get, save
    from test_sessions_ui import security_env
    from test_workflow import sample
    security_env(monkeypatch, tmp_path)
    created = create_case(CaseInput.model_validate(sample()), 'coordinator:test')
    with transaction() as db:
        existing = get(db, created['id'])
        existing['input']['prescription']['medicines'] = []
        existing['sources'] = {'prescription': documents.prepare(png(), 'photo.png')}
        existing['flags'] = [flag for flag in existing['flags'] if flag['kind'] != 'prescription_review']
        save(db, existing)
    loaded = read_case(created['id'], 'coordinator:test')
    assert sum(f['kind'] == 'prescription_review' for f in loaded['flags']) == 1
    assert loaded['revision'] == created['revision'] + 1
    assert readiness(created['id'], 'coordinator:test')['blocking_flags']
    assert read_case(created['id'], 'coordinator:test')['revision'] == loaded['revision']
