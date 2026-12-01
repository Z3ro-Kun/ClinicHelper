import pytest
from fastapi import HTTPException
from app.main import create_case, resolve, Resolution
from app.models import CaseInput
from app.workflow import suggest_plan, SuggestPlan
from app import nexus
from test_workflow import sample


@pytest.mark.parametrize('script', ['omitted', None, '', 'Short'])
def test_suggestions_require_saved_review_and_remain_unapproved(monkeypatch, tmp_path, script):
    monkeypatch.setenv('DATABASE_PATH', str(tmp_path / 'suggestions.db'))
    case = create_case(CaseInput.model_validate(sample()), 'reviewer')
    calls = []
    def chat(*args):
        calls.append(args)
        data = {'lines': [{'text': 'Verified follow-up instruction', 'evidence': 'Coordinator decision', 'questions': [],
                           'source_ids': [case['input']['summary']['document_id'], case['input']['prescription']['document_id']]}]}
        if script != 'omitted':
            data['audio_script'] = script
        return data, {}
    monkeypatch.setattr(nexus, 'chat', chat)
    with pytest.raises(HTTPException):
        suggest_plan(case['id'], SuggestPlan(expected_revision=case['revision']), 'reviewer')
    assert not calls
    for flag in case['flags']:
        case = resolve(case['id'], flag['id'], Resolution(expected_revision=case['revision'], action='verified_absent',
                       value=None, reason='Checked supplied evidence', evidence='Source review'), 'reviewer')
    result = suggest_plan(case['id'], SuggestPlan(expected_revision=case['revision']), 'reviewer')
    assert result['approved'] is False
    assert result['lines'][0]['source_ids'] == []
    assert result['audio_script'] == 'Verified follow-up instruction'
    assert 'review_decisions' in calls[0][2]
    monkeypatch.setattr(nexus, 'chat', lambda *args: ({'lines': [
        {'text': 'Unsupported instruction', 'evidence': 'Invented citation', 'source_ids': ['unknown-source']}]}, {}))
    with pytest.raises(HTTPException, match='source that was not retrieved'):
        suggest_plan(case['id'], SuggestPlan(expected_revision=case['revision']), 'reviewer')
