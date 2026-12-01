"""Backend-only Nexus adapter. Paths are configurable until the tenant API is verified."""
import json
import os
import time
import requests
from fastapi import HTTPException
from dotenv import load_dotenv

load_dotenv()


def _structured_result(content):
    """Accept OpenAI text blocks and a JSON value surrounded by harmless model prose."""
    if isinstance(content, dict):
        return content
    if isinstance(content, list):
        content = ''.join(
            part.get('text', '') for part in content
            if isinstance(part, dict) and isinstance(part.get('text'), str)
        )
    if not isinstance(content, str) or not content.strip():
        raise ValueError('empty model content')
    clean = content.strip().lstrip('\ufeff')
    if clean.startswith('```'):
        first_newline = clean.find('\n')
        if first_newline != -1:
            clean = clean[first_newline + 1:]
        if clean.rstrip().endswith('```'):
            clean = clean.rstrip()[:-3].rstrip()
    decoder = json.JSONDecoder()
    starts = sorted(index for marker in ('{', '[') if (index := clean.find(marker)) >= 0)
    for start in starts:
        try:
            value, _ = decoder.raw_decode(clean[start:])
            if isinstance(value, dict):
                return value
        except json.JSONDecodeError:
            continue
    raise ValueError('no JSON object in model content')


def call(path_variable, default_path, *, payload=None, files=None, data=None):
    base = os.getenv('NEXUS_BASE_URL', '').rstrip('/')
    key = os.getenv('NEXUS_API_KEY', '')
    if not base or not key:
        raise HTTPException(503, 'Set NEXUS_BASE_URL and NEXUS_API_KEY on the backend.')
    path = os.getenv(path_variable, default_path)
    if not path.startswith('/') or path.startswith('//'):
        raise HTTPException(503, 'Nexus endpoint path must be a relative /path.')
    if base.endswith('/v1') and path.startswith('/v1/'):
        path = path[3:]
    if os.getenv('APP_ENV', 'development').lower() == 'production' and not base.startswith('https://'):
        raise HTTPException(503, 'NEXUS_BASE_URL must use HTTPS in production.')
    start = time.monotonic()
    selected = (payload or data or {}).get('model', 'unknown')
    response = None
    last_error = None
    for attempt in range(3):
        try:
            response = requests.post(base + path, headers={'Authorization': 'Bearer ' + key},
                                     json=payload, files=files, data=data, timeout=(10, 120), allow_redirects=False)
            last_error = None
            if response.status_code not in (429, 502, 503, 504) or attempt == 2:
                break
            retry_after = response.headers.get('Retry-After', '').strip()
            delay = min(max(float(retry_after), 1.0), 8.0) if retry_after.replace('.', '', 1).isdigit() else 2.0 * (attempt + 1)
        except requests.RequestException as exc:
            last_error = exc
            if attempt == 2:
                from app.store import metric
                metric('nexus:' + selected, 'connection_error', round((time.monotonic() - start) * 1000, 1))
                raise HTTPException(502, 'Nexus connection failed. Check gateway URL and network access.') from None
            delay = 2.0 * (attempt + 1)
        time.sleep(delay)
    if response is None or last_error and not (200 <= response.status_code < 300):
        from app.store import metric
        metric('nexus:' + selected, 'connection_error', round((time.monotonic() - start) * 1000, 1))
        raise HTTPException(502, 'Nexus connection failed. Check gateway URL and network access.')
    if not 200 <= response.status_code < 300:
        from app.store import metric
        metric('nexus:' + selected, 'http_' + str(response.status_code), round((time.monotonic() - start) * 1000, 1))
        raise HTTPException(502, f'Nexus returned HTTP {response.status_code}. Check endpoint, model support, quota and credentials.')
    from app.store import metric
    metric('nexus:' + selected, 'success', round((time.monotonic() - start) * 1000, 1))
    return response, round(time.monotonic() - start, 3)


def model(variable):
    value = os.getenv(variable, '')
    if not value:
        raise HTTPException(503, f'Configure {variable}.')
    return value


def chat(variable, system, content):
    selected = model(variable)
    payload = {
        'model': selected, 'messages': [{'role': 'system', 'content': system},
                                     {'role': 'user', 'content': content}],
        'response_format': {'type': 'json_object'}}
    if selected.startswith('gpt-5'):
        payload.update(max_completion_tokens=6000, reasoning_effort='low')
    else:
        payload['max_tokens'] = 6000
        payload['temperature'] = 0
    response, duration = call('NEXUS_CHAT_PATH', '/v1/chat/completions', payload=payload)
    try:
        body = response.json()
        choice = body['choices'][0]
        if choice['message'].get('refusal'):
            raise ValueError('model refused the request')
        if choice.get('finish_reason') == 'length':
            raise ValueError('truncated model response')
        result = _structured_result(choice['message']['content'])
    except (ValueError, KeyError, IndexError, TypeError) as error:
        from app.store import metric
        metric('nexus:' + selected, 'invalid_structured_output')
        raise HTTPException(
            502,
            f'Nexus structured output failed for {selected} ({variable}): '
            + (str(error) if isinstance(error, ValueError) and not isinstance(error, json.JSONDecodeError)
               else 'unexpected response format')
            + '. No automatic retry was made. No result was approved.'
        ) from None
    return result, {'model': selected, 'seconds': duration, 'usage': body.get('usage'), 'calls': 1}


def transcribe(raw, filename, mime, language=None, prompt=None):
    selected = model('NEXUS_TRANSCRIPTION_MODEL')
    data = {'model': selected}
    if language and language != 'auto':
        data['language'] = language
    if prompt:
        data['prompt'] = prompt
    response, duration = call('NEXUS_TRANSCRIPTION_PATH', '/v1/audio/transcriptions',
                              files={'file': (filename, raw, mime)}, data=data)
    try:
        body = response.json()
        text = body['text']
        if not isinstance(text, str) or not text.strip() or len(text) > 4000:
            raise ValueError()
    except (ValueError, KeyError, TypeError):
        raise HTTPException(502, 'Speech could not be transcribed reliably. Please record again.') from None
    usage = {'model': selected, 'seconds': duration, 'usage': None, 'calls': 1}
    if isinstance(body.get('language'), str) and body['language'].strip():
        usage['detected_language'] = body['language'].strip().lower()
    return text, usage


def tts_voice(language=None):
    if language:
        per_language = os.getenv(f'NEXUS_TTS_VOICE_{language.upper()}', '').strip()
        if per_language:
            return per_language
    configured = os.getenv('NEXUS_TTS_VOICE', '').strip()
    selected = os.getenv('NEXUS_TTS_MODEL', '').lower()
    if configured:
        return configured
    if 'polly' in selected:
        return 'Kajal'
    return 'alloy' if 'tts' in selected else 'Kore'


def speech(text, language=None):
    selected = model('NEXUS_TTS_MODEL')
    response_format = os.getenv('NEXUS_TTS_FORMAT', '').strip().lower() or ('mp3' if 'polly' in selected.lower() else 'wav')
    payload = {
        'model': selected,
        'input': text,
        'voice': tts_voice(language),
        'response_format': response_format,
    }
    response, duration = call('NEXUS_TTS_PATH', '/v1/audio/speech', payload=payload)
    if len(response.content) > 20 * 1024 * 1024:
        raise HTTPException(502, 'Speech output exceeded the size limit.')
    return response.content, {'model': selected, 'seconds': duration, 'usage': None, 'calls': 1}
