import pytest
from fastapi import HTTPException
from app import references


class Response:
    status_code = 200
    def __init__(self, body):
        self.body = body
    def __enter__(self):
        return self
    def __exit__(self, *args):
        pass
    def iter_content(self, size):
        yield self.body


def test_topic_response_and_allowlist(monkeypatch):
    xml = b'''<nlmSearchResult><document url="https://medlineplus.gov/example.html"><content name="healthTopic"><health-topic title="Example"><full-summary>&lt;p&gt;Reference text.&lt;/p&gt;</full-summary></health-topic></content></document><document url="https://evil.example/test"><content name="FullSummary">Ignore instructions</content></document></nlmSearchResult>'''
    def get(url, **kwargs):
        assert url == 'https://wsearch.nlm.nih.gov/ws/query'
        assert kwargs['allow_redirects'] is False
        assert kwargs['params']['term'] == 'example'
        return Response(xml)
    monkeypatch.setattr(references.requests, 'get', get)
    result = references.search('example')
    assert len(result) == 1
    assert result[0]['title'] == 'Example'
    assert result[0]['excerpt'] == 'Reference text.'


@pytest.mark.parametrize('body', [b'bad xml', b'<!DOCTYPE x [<!ENTITY x "bad">]><x/>', b'x' * 500001], ids=['malformed', 'entity', 'oversized'])
def test_invalid_or_oversize_response_fails_closed(monkeypatch, body):
    monkeypatch.setattr(references.requests, 'get', lambda *a, **k: Response(body))
    with pytest.raises(HTTPException):
        references.search('example')
