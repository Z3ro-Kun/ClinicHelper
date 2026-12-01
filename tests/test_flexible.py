import pytest
from pydantic import ValidationError
from app.models import CaseInput, CareInstruction
from app.reconciliation import reconcile
from app.main import create_case, read_case, readiness, home, STATIC
from test_workflow import sample, field


def instruction(text, category='diet', doc='summary'):
    return {'category': category, 'instruction': field(text, doc)}


def test_legacy_payload_and_independent_defaults():
    first, second = CaseInput.model_validate(sample()), CaseInput.model_validate(sample())
    first.summary.care_instructions.append(CareInstruction.model_validate(instruction('Supplied instruction')))
    assert second.summary.care_instructions == []


def test_flexible_items_persist_and_block(tmp_path, monkeypatch):
    monkeypatch.setenv('DATABASE_PATH', str(tmp_path / 'case.db'))
    data = sample()
    data['summary']['care_instructions'] = [instruction('Avoid dust', 'environment')]
    data['summary']['unrecognized_items'] = [field('Unclassified supplied instruction')]
    case = create_case(CaseInput.model_validate(data), 'test-reviewer')
    saved = read_case(case['id'], 'test-reviewer')
    assert saved['input']['summary']['care_instructions'] == case['input']['summary']['care_instructions']
    kinds = {f['kind'] for f in saved['flags']}
    assert {'care_instruction_review', 'instruction_omission', 'unrecognized_item'} <= kinds
    assert readiness(case['id'], 'test-reviewer')['blocking_flags']


def test_different_instructions_are_not_automatically_classified_as_contradictions():
    data = sample()
    data['summary']['care_instructions'] = [instruction('Increase fluids', 'hydration')]
    data['prescription']['care_instructions'] = [instruction('Restrict fluids', 'hydration', 'slip')]
    flags = [f for f in reconcile(CaseInput.model_validate(data)) if 'care_instructions' in f['path']]
    assert [f['kind'] for f in flags].count('instruction_difference') == 1
    assert all(f['kind'] != 'conflict' for f in flags)


def test_agreement_still_requires_review():
    data = sample()
    for key in ('summary', 'prescription'):
        data[key]['care_instructions'] = [instruction('Avoid dust', 'environment', key)]
    flags = reconcile(CaseInput.model_validate(data))
    assert sum(f['kind'] == 'care_instruction_review' for f in flags) == 2
    assert not any(f['kind'] == 'instruction_difference' for f in flags)


def test_unreadable_and_missing_flexible_fields_stay_distinct():
    data = sample()
    data['summary']['care_instructions'] = [{'category': 'other', 'instruction': field(None, status='unreadable')}]
    data['summary']['unrecognized_items'] = [field(None, status='missing')]
    flags = reconcile(CaseInput.model_validate(data))
    assert any(f['kind'] == 'unreadable' and 'care_instructions' in f['path'] for f in flags)
    assert any(f['kind'] == 'missing' and 'unrecognized_items' in f['path'] for f in flags)


def test_flexible_content_requires_source_and_strict_category():
    for item in [dict(category='invented', instruction=field('text')),
                 dict(category='other', instruction=dict(value='text', status='present', sources=[]))]:
        with pytest.raises(ValidationError):
            CareInstruction.model_validate(item)


def test_frontend_served_and_assets_exist():
    assert 'FAMILY CARE' in home()
    assert 'Coordinator sign in' in home()
    assert (STATIC / 'app.js').is_file()
    assert (STATIC / 'style.css').is_file()
