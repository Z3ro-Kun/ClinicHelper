import pytest
from fastapi import HTTPException

from app import nexus


class FakeResponse:
    def __init__(self, content, finish_reason='stop'):
        self.content = content
        self.finish_reason = finish_reason

    def json(self):
        return {'choices': [{'message': {'content': self.content},
                             'finish_reason': self.finish_reason}],
                'usage': {'total_tokens': 12}}


def test_chat_accepts_fenced_and_prose_wrapped_json(monkeypatch):
    monkeypatch.setenv('NEXUS_TEXT_MODEL', 'mistral-7b-instruct')
    captured = {}

    def fake_call(*args, **kwargs):
        captured.update(kwargs['payload'])
        return FakeResponse('Result follows:\n```json\n{"document_id":"summary"}\n```'), 0.1

    monkeypatch.setattr(nexus, 'call', fake_call)
    result, usage = nexus.chat('NEXUS_TEXT_MODEL', 'system', 'document')
    assert result == {'document_id': 'summary'}
    assert captured['response_format'] == {'type': 'json_object'}
    assert captured['max_tokens'] == 6000
    assert usage['usage']['total_tokens'] == 12


def test_gpt5_uses_completion_budget_and_rejects_empty_output(monkeypatch):
    monkeypatch.setenv('NEXUS_VISION_MODEL', 'gpt-5-nano')
    captured = {}

    def fake_call(*args, **kwargs):
        captured.update(kwargs['payload'])
        return FakeResponse(''), 0.1

    monkeypatch.setattr(nexus, 'call', fake_call)
    with pytest.raises(HTTPException) as error:
        nexus.chat('NEXUS_VISION_MODEL', 'system', [])
    assert error.value.status_code == 502
    assert captured['max_completion_tokens'] == 6000
    assert captured['reasoning_effort'] == 'low'
    assert 'max_tokens' not in captured
