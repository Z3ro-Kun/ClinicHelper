"""Bounded retrieval from the official MedlinePlus health-topic service."""
from html.parser import HTMLParser
from urllib.parse import urlsplit
from datetime import datetime, timezone
import xml.etree.ElementTree as ET
import requests
from fastapi import HTTPException
from app.security import moderate_text


class PlainText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def clean(value):
    parser = PlainText()
    parser.feed(value)
    return ' '.join(' '.join(parser.parts).split())


def search(term):
    moderate_text(term, 'reference_search')
    try:
        with requests.get('https://wsearch.nlm.nih.gov/ws/query',
                          params={'db': 'healthTopics', 'term': term, 'retmax': 3,
                                  'rettype': 'topic', 'tool': 'ClinicHelper'},
                          timeout=(15, 15), allow_redirects=False, stream=True) as response:
            if response.status_code != 200:
                raise ValueError()
            chunks = bytearray()
            for chunk in response.iter_content(8192):
                chunks.extend(chunk)
                if len(chunks) > 500_000:
                    raise ValueError()
        if b'<!DOCTYPE' in chunks or b'<!ENTITY' in chunks:
            raise ValueError()
        root = ET.fromstring(chunks)
    except (requests.RequestException, ValueError, ET.ParseError):
        raise HTTPException(502, 'MedlinePlus could not be searched. No reference advice was added.') from None
    result = []
    for node in root.findall('.//document')[:3]:
        url = node.get('url', '')
        parsed = urlsplit(url)
        if parsed.scheme != 'https' or parsed.netloc != 'medlineplus.gov':
            continue
        fields = {item.get('name'): clean(''.join(item.itertext())) for item in node.findall('content')}
        topic = node.find('.//health-topic')
        summary = node.find('.//full-summary')
        excerpt = clean(''.join(summary.itertext())) if summary is not None else fields.get('FullSummary', '')
        if not excerpt:
            continue
        result.append({'id': 'R' + str(len(result) + 1), 'title': topic.get('title', 'MedlinePlus health topic') if topic is not None else fields.get('title', 'MedlinePlus health topic'),
                       'url': url, 'excerpt': excerpt[:5000],
                       'retrieved_at': datetime.now(timezone.utc).isoformat()})
    return result
