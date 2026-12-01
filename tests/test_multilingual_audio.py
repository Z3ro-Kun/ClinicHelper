from pathlib import Path
from fastapi.testclient import TestClient

from app.main import app, create_case, resolve, Resolution
from app.models import CaseInput
from app import nexus, references
from app.workflow import (
    PlanInput,
    ReviewTranslation,
    Approval,
    draft_plan,
    review_text_plan,
    release,
    detect_language,
    inspect_audio,
)
from test_sessions_ui import security_env
from test_workflow import sample, field


def _reviewed_case(monkeypatch, tmp_path):
    security_env(monkeypatch, tmp_path)
    monkeypatch.setenv('RATE_LIMIT_FAMILY', '500')
    monkeypatch.setenv('CHAT_TTS_ENABLED', 'true')
    monkeypatch.setenv('NEXUS_TTS_MODEL', 'polly-standard')
    monkeypatch.setenv('NEXUS_API_KEY', 'test-key')
    monkeypatch.setenv('NEXUS_BASE_URL', 'https://nexus.example')
    case = create_case(CaseInput.model_validate(sample()), 'coordinator:test')
    for flag in case['flags']:
        case = resolve(
            case['id'],
            flag['id'],
            Resolution(
                action='verified_absent',
                value=None,
                reason='Verified synthetic omission',
                evidence='Source review',
                expected_revision=case['revision'],
            ),
            'coordinator:test',
        )
    return case


def _release_multilingual_case(monkeypatch, tmp_path):
    case = _reviewed_case(monkeypatch, tmp_path)
    hi = {
        'lines': ['भोजन के बाद एक गोली लें'],
        'questions': [['दवा कब लेनी है?']],
        'audio_script': 'यह आपकी स्वीकृत देखभाल योजना है।',
    }
    te = {
        'lines': ['భోజనం తర్వాత ఒక మాత్ర వేసుకోండి'],
        'questions': [['మందు ఎప్పుడు వేసుకోవాలి?']],
        'audio_script': 'ఇది మీ ఆమోదించబడిన సంరక్షణ ప్రణాళిక.',
    }

    mr = {
        'lines': ['जेवणानंतर एक गोळी घ्या'],
        'questions': [['गोळी केव्हा घ्यायची?']],
        'audio_script': 'ही तुमची मंजूर उपचार योजना आहे.',
    }
    ta = {
        'lines': ['உணவுக்குப் பின் ஒரு மாத்திரை எடுத்துக்கொள்ளுங்கள்'],
        'questions': [['மாத்திரை எப்போது எடுக்க வேண்டும்?']],
        'audio_script': 'இது உங்கள் அங்கீகரிக்கப்பட்ட பராமரிப்புத் திட்டம்.',
    }

    def fake_chat(variable, system, content):
        if 'keyed by language code' in system:
            return {'hi': hi, 'te': te, 'mr': mr, 'ta': ta}, {'usage': {'total_tokens': 45}}
        if 'Hindi' in system:
            return hi, {'usage': {'total_tokens': 15}}
        if 'Telugu' in system:
            return te, {'usage': {'total_tokens': 15}}
        if 'Marathi' in system:
            return mr, {'usage': {'total_tokens': 15}}
        if 'Tamil' in system:
            return ta, {'usage': {'total_tokens': 15}}
        raise AssertionError(f'Unexpected translation prompt: {system}')

    monkeypatch.setattr(nexus, 'chat', fake_chat)
    case = draft_plan(
        case['id'],
        PlanInput(
            expected_revision=case['revision'],
            lines=[
                {
                    'text': 'Take one tablet after meals',
                    'evidence': 'Source review',
                    'questions': ['When should I take the tablet?'],
                }
            ],
            audio_script='This is your approved care plan.',
        ),
        'coordinator:test',
    )
    assert set(case['plan']['translations'].keys()) == {'en', 'hi', 'te', 'mr', 'ta'}
    case = review_text_plan(
        case['id'],
        ReviewTranslation(
            expected_revision=case['revision'],
            translations=case['plan']['translations'],
            confirmed=True,
        ),
        'coordinator:test',
    )
    access = release(
        case['id'],
        Approval(expected_revision=case['revision'], confirmed=True),
        'coordinator:test',
    )
    return case['id'], access['family_token']


def _client():
    return TestClient(app, client=('127.0.0.2', 50000))


def test_coordinator_ui_does_not_fix_language_and_family_ui_has_switcher(monkeypatch, tmp_path):
    security_env(monkeypatch, tmp_path)
    monkeypatch.setenv('RATE_LIMIT_FAMILY', '500')
    client = _client()
    coordinator_html = client.get('/coordinator').text
    assert 'id="language"' not in coordinator_html
    assert 'id="clear-summary-file"' in coordinator_html
    assert 'id="clear-prescription"' in coordinator_html
    family_html = client.get('/family/chat').text
    assert 'id="language-select"' in family_html
    assert 'id="auto-detect"' in family_html
    for opt in ('value="en"', 'value="hi"', 'value="te"'):
        assert opt in family_html


def test_family_can_switch_between_english_hindi_and_telugu(monkeypatch, tmp_path):
    case_id, token = _release_multilingual_case(monkeypatch, tmp_path)
    client = _client()
    assert client.post('/family/auth', json={'case_id': case_id, 'access_code': token}).status_code == 200

    en_plan = client.get(f'/family/{case_id}/plan?language=en').json()
    hi_plan = client.get(f'/family/{case_id}/plan?language=hi').json()
    te_plan = client.get(f'/family/{case_id}/plan?language=te').json()
    mr_plan = client.get(f'/family/{case_id}/plan?language=mr').json()
    ta_plan = client.get(f'/family/{case_id}/plan?language=ta').json()
    assert en_plan['available_languages'] == ['en', 'hi', 'te', 'mr', 'ta']
    assert en_plan['lines'] == ['Take one tablet after meals']
    assert hi_plan['lines'] == ['भोजन के बाद एक गोली लें']
    assert te_plan['lines'] == ['భోజనం తర్వాత ఒక మాత్ర వేసుకోండి']
    assert mr_plan['lines'] == ['जेवणानंतर एक गोळी घ्या']
    assert ta_plan['lines'] == ['உணவுக்குப் பின் ஒரு மாத்திரை எடுத்துக்கொள்ளுங்கள்']
    assert len(en_plan['timetable']) == 1 and en_plan['timetable'][0]['medicine'] == 'Metoprolol'


def test_auto_language_detection_for_text_and_voice_replies(monkeypatch, tmp_path):
    case_id, token = _release_multilingual_case(monkeypatch, tmp_path)
    client = _client()
    assert client.post('/family/auth', json={'case_id': case_id, 'access_code': token}).status_code == 200

    # Devanagari Hindi matched question
    r_hi = client.post(
        f'/family/{case_id}/questions',
        json={'text': 'दवा कब लेनी है?', 'language': 'auto', 'auto_detect': True},
    ).json()
    assert r_hi['detected_language'] == 'hi'
    assert r_hi['status'] == 'answered'
    assert r_hi['message'] == 'भोजन के बाद एक गोली लें'

    # Telugu script high-risk/unmatched question -> pending reply in Telugu (when QA AI is disabled/unavailable)
    monkeypatch.setenv('QA_AI_ENABLED', 'false')
    r_te = client.post(
        f'/family/{case_id}/questions',
        json={'text': 'నాకు జ్వరం వస్తే ఏం చేయాలి?', 'language': 'auto', 'auto_detect': True},
    ).json()
    assert r_te['detected_language'] == 'te'
    assert r_te['status'] == 'pending'
    assert 'డాక్టర్' in r_te['message'] or 'వైద్యుడిని' in r_te['message']

    # Romanized Hindi/Telugu and Urdu-script spoken Hindi detection
    assert detect_language('dawai kab leni hai?') == 'hi'
    assert detect_language('دوا کب لینی ہے؟') == 'hi'
    assert detect_language('mandu eppudu vesukovali?') == 'te'
    assert detect_language('When should I take the tablet?') == 'en'

    # Spoken question via microphone omits language hint AND English prompt when auto_detect=True
    transcribe_calls = []

    def fake_transcribe(raw, filename, mime, language=None, prompt=None):
        transcribe_calls.append((language, prompt))
        return 'When should I take the tablet?', {'model': 'whisper-1', 'detected_language': 'english'}

    monkeypatch.setattr(nexus, 'transcribe', fake_transcribe)
    r_voice = client.post(
        f'/family/{case_id}/questions/audio',
        data={'language': 'auto', 'auto_detect': 'true'},
        files={'audio': ('q.webm', b'fake-webm-bytes', 'audio/webm')},
    ).json()
    assert transcribe_calls == [(None, None)]
    assert r_voice['detected_language'] == 'en'
    assert r_voice['message'] == 'Take one tablet after meals'

    # Explicit Hindi selection passes language='hi' to Whisper
    r_voice_hi = client.post(
        f'/family/{case_id}/questions/audio',
        data={'language': 'hi', 'auto_detect': 'false'},
        files={'audio': ('q.webm', b'fake-webm-bytes', 'audio/webm')},
    ).json()
    assert transcribe_calls[-1] == ('hi', None)
    assert r_voice_hi['detected_language'] == 'hi'


def _sample_mp3() -> bytes:
    # Two valid MPEG-1 Layer III frames (128 kbps, 44100 Hz, 417 bytes each) -> ~0.052s valid MP3
    frame = b'\xff\xfb\x90\x00' + (b'\x00' * 413)
    return frame * 40


def test_audio_replies_and_mp3_support(monkeypatch, tmp_path):
    sample_mp3 = _sample_mp3()
    media_type, duration = inspect_audio(sample_mp3)
    assert media_type == 'audio/mpeg'
    assert duration > 1.0

    case_id, token = _release_multilingual_case(monkeypatch, tmp_path)
    client = _client()
    assert client.post('/family/auth', json={'case_id': case_id, 'access_code': token}).status_code == 200

    reply = client.post(
        f'/family/{case_id}/questions',
        json={'text': 'दवा कब लेनी है?', 'language': 'auto', 'auto_detect': True},
    ).json()
    assert reply['reply_audio_available'] is True

    speech_calls = []

    def fake_speech(text, language=None):
        speech_calls.append((text, language))
        return sample_mp3, {'model': 'polly-standard', 'calls': 1}

    monkeypatch.setattr(nexus, 'speech', fake_speech)

    audio_resp = client.get(f"/family/{case_id}/questions/{reply['id']}/audio?language=hi")
    assert audio_resp.status_code == 200
    assert audio_resp.headers['content-type'] == 'audio/mpeg'
    assert audio_resp.content == sample_mp3
    assert speech_calls == [('भोजन के बाद एक गोली लें', 'hi')]

    # Second fetch serves cached audio without calling Nexus TTS again
    cached_resp = client.get(f"/family/{case_id}/questions/{reply['id']}/audio?language=hi")
    assert cached_resp.status_code == 200
    assert len(speech_calls) == 1

    # Greeting audio also speaks in selected language
    greet_resp = client.get(f'/family/{case_id}/greeting/audio?language=te')
    assert greet_resp.status_code == 200
    assert greet_resp.headers['content-type'] == 'audio/mpeg'
    assert len(speech_calls) == 2 and speech_calls[1][1] == 'te'

    # On-demand plan speech endpoint also works when pre-generated audio is absent
    plan_speak = client.get(f'/family/{case_id}/plan/speak?language=en')
    assert plan_speak.status_code == 200
    assert plan_speak.headers['content-type'] == 'audio/mpeg'
    assert len(speech_calls) == 3 and speech_calls[2][1] == 'en'


def test_short_name_credentials_and_change_access_code(monkeypatch, tmp_path):
    case_id, token = _release_multilingual_case(monkeypatch, tmp_path)
    # Name-related short ID ("Synthetic R" -> "r-XXXX") and 6-char access code
    assert case_id.startswith('r-') and len(case_id) <= 12
    assert len(token) == 6 and token.isalnum()

    client = _client()
    assert client.post('/family/auth', json={'case_id': case_id, 'access_code': token}).status_code == 200
    changed = client.post(f'/family/{case_id}/access-code', json={'new_code': 'mycode99'})
    assert changed.status_code == 200
    # Existing session remains active
    assert client.get(f'/family/{case_id}/plan').status_code == 200
    # Old code fails, new code succeeds
    fresh = _client()
    assert fresh.post('/family/auth', json={'case_id': case_id, 'access_code': token}).status_code == 403
    assert fresh.post('/family/auth', json={'case_id': case_id, 'access_code': 'mycode99'}).status_code == 200


def test_legacy_hindi_case_can_switch_to_telugu_on_demand(monkeypatch, tmp_path):
    security_env(monkeypatch, tmp_path)
    monkeypatch.setenv('RATE_LIMIT_FAMILY', '500')
    monkeypatch.setenv('NEXUS_API_KEY', 'test-key')
    monkeypatch.setenv('NEXUS_BASE_URL', 'https://nexus.example')
    case = create_case(CaseInput.model_validate(sample()), 'coordinator:test')
    for flag in case['flags']:
        case = resolve(
            case['id'], flag['id'],
            Resolution(action='verified_absent', value=None, reason='Checked', evidence='Source', expected_revision=case['revision']),
            'coordinator:test',
        )
    hi = {'lines': ['भोजन के बाद लें'], 'questions': [['कब लें?']], 'audio_script': 'स्वीकृत योजना।'}
    te = {'lines': ['భోజనం తర్వాత తీసుకోండి'], 'questions': [['ఎప్పుడు?']], 'audio_script': 'ఆమోదించబడిన ప్రణాళిక.'}
    monkeypatch.setattr(nexus, 'chat', lambda *a: (hi, {}))
    case = draft_plan(case['id'], PlanInput(
        expected_revision=case['revision'], language='hi',
        lines=[{'text': 'Take after meals', 'evidence': 'Source', 'questions': ['When?']}],
        audio_script='Approved plan script.'), 'coordinator:test')
    case = review_text_plan(case['id'], ReviewTranslation(
        expected_revision=case['revision'], translated=hi, confirmed=True), 'coordinator:test')
    access = release(case['id'], Approval(expected_revision=case['revision'], confirmed=True), 'coordinator:test')

    client = TestClient(app)
    assert client.post('/family/auth', json={'case_id': case['id'], 'access_code': access['family_token']}).status_code == 200
    monkeypatch.setattr(nexus, 'chat', lambda *a: (te, {}))
    te_plan = client.get(f"/family/{case['id']}/plan?language=te").json()
    assert te_plan['language'] == 'te'
    assert te_plan['lines'] == ['భోజనం తర్వాత తీసుకోండి']


def test_case_knowledge_and_web_search_qa(monkeypatch, tmp_path):
    case_id, token = _release_multilingual_case(monkeypatch, tmp_path)
    client = _client()
    assert client.post('/family/auth', json={'case_id': case_id, 'access_code': token}).status_code == 200

    # 1. Deterministic prescription schedule answer even with QA AI disabled
    monkeypatch.setenv('QA_AI_ENABLED', 'false')
    sched = client.post(
        f'/family/{case_id}/questions',
        json={'text': 'When should I take which medicine?', 'language': 'en', 'auto_detect': True},
    ).json()
    assert sched['status'] == 'answered'
    assert 'Metoprolol' in sched['message'] and '25 mg' in sched['message']

    # 2. Diet/food question triggers MedlinePlus search + AI synthesis
    monkeypatch.setenv('QA_AI_ENABLED', 'true')
    monkeypatch.setattr(
        references,
        'search',
        lambda term: [{'id': 'R1', 'title': 'DASH Eating Plan', 'url': 'https://medlineplus.gov/dasheatingplan.html',
                       'excerpt': 'Prefer vegetables, fruits, whole grains; avoid high sodium and fried foods.'}],
    )
    monkeypatch.setattr(
        nexus,
        'chat',
        lambda var, sys, payload: ({
            'mode': 'answered',
            'answer': 'Prefer fresh vegetables, fruits, and low-salt meals; avoid salty and fried foods.',
            'source_type': 'web_search',
            'used_urls': ['https://medlineplus.gov/dasheatingplan.html'],
        }, {'usage': {'total_tokens': 30}}),
    )
    diet = client.post(
        f'/family/{case_id}/questions',
        json={'text': 'What can I eat and what should I avoid?', 'language': 'en', 'auto_detect': True},
    ).json()
    assert diet['status'] == 'answered'
    assert 'vegetables' in diet['message']
    assert diet['sources'] == ['https://medlineplus.gov/dasheatingplan.html']

    # 3. High-risk dose-change question still escalates to coordinator
    escalated = client.post(
        f'/family/{case_id}/questions',
        json={'text': 'Can I give a double dose if he misses one?', 'language': 'en', 'auto_detect': True},
    ).json()
    assert escalated['status'] == 'pending' and escalated['answer'] is None


def test_indian_tts_voice_selection_and_telugu_phonetic_mapping(monkeypatch):
    from app.workflow import _telugu_to_devanagari_for_tts
    monkeypatch.delenv('NEXUS_TTS_VOICE', raising=False)
    monkeypatch.setenv('NEXUS_TTS_MODEL', 'polly-standard')
    assert nexus.tts_voice('hi') == 'Kajal'
    assert nexus.tts_voice('te') == 'Kajal'
    assert nexus.tts_voice('en') == 'Kajal'
    mapped = _telugu_to_devanagari_for_tts('భోజనం తర్వాత Paracetamol 500 mg వేసుకోండి.')
    assert 'भोजनं' in mapped
    assert 'Paracetamol 500 mg' in mapped
    assert not any('\u0c00' <= ch <= '\u0c7f' for ch in mapped)


def test_translation_handles_short_script_and_empty_questions(monkeypatch, tmp_path):
    case = _reviewed_case(monkeypatch, tmp_path)
    # Simulate model flattening empty questions, adding an extra key, and returning <10-char translated script.
    monkeypatch.setattr(
        nexus,
        'chat',
        lambda var, sys, payload: ({
            'lines': ['आराम करें', 'पानी पिएं'] if 'Hindi' in sys else ['విశ్రాంతి', 'నీళ్లు'],
            'questions': [],
            'audio_script': 'आराम करें।' if 'Hindi' in sys else 'విశ్రాంతి.',
            'extra_note': 'ignored',
        }, {'usage': {'total_tokens': 10}}),
    )
    drafted = draft_plan(
        case['id'],
        PlanInput(
            expected_revision=case['revision'],
            lines=[
                {'text': 'Take rest', 'evidence': 'Summary'},
                {'text': 'Drink water', 'evidence': 'Summary'},
            ],
            audio_script='Take rest.',
        ),
        'coordinator:test',
    )
    assert drafted['plan']['translations']['hi']['questions'] == [[], []]
    assert drafted['plan']['translations']['te']['audio_script'] == 'విశ్రాంతి.'


def test_interaction_lookup_table_timetable_and_coordinator_reissue(monkeypatch, tmp_path):
    from app.interactions import INTERACTION_TABLE, lookup_interactions, build_timetable
    assert len(INTERACTION_TABLE) >= 20
    data = sample()
    data['prescription']['medicines'].append({
        'name': {'value': 'Verapamil', 'status': 'present', 'sources': [{'document_id': 'slip', 'line': 2}]},
        'dose': {'value': '40 mg', 'status': 'present', 'sources': [{'document_id': 'slip', 'line': 2}]},
        'frequency': {'value': 'once daily after meals', 'status': 'present', 'sources': [{'document_id': 'slip', 'line': 2}]},
        'duration': {'value': '7 days', 'status': 'present', 'sources': [{'document_id': 'slip', 'line': 2}]},
    })
    interactions = lookup_interactions({'input': data, 'flags': []})
    assert any(i['id'] == 'INT-01' and i['severity'] == 'high' for i in interactions)
    timetable = build_timetable({'input': data, 'flags': []}, 'hi')
    assert len(timetable) == 2
    assert timetable[0]['medicine'] == 'Metoprolol'

    case_id, old_token = _release_multilingual_case(monkeypatch, tmp_path)
    client = _client()
    assert client.post('/auth/login', json={'name': 'nurse', 'credential': 'safe-local-password'}).status_code == 200
    current = client.get(f'/cases/{case_id}').json()
    reissued = client.post(
        f'/cases/{case_id}/access-code',
        json={'expected_revision': current['revision'], 'confirmed': True},
    )
    assert reissued.status_code == 200
    new_token = reissued.json()['family_token']
    assert len(new_token) == 6 and new_token != old_token
    assert _client().post('/family/auth', json={'case_id': case_id, 'access_code': old_token}).status_code == 403
    assert _client().post('/family/auth', json={'case_id': case_id, 'access_code': new_token}).status_code == 200


def test_single_doc_present_medicine_field_auto_accepted_without_clarification():
    from app.reconciliation import reconcile
    data = sample()
    # Summary omits duration; prescription states 30 days (no conflict).
    data['prescription']['medicines'][0]['duration'] = {
        'value': '30 days', 'status': 'present', 'sources': [{'document_id': 'slip', 'line': 1}],
    }
    flags = reconcile(CaseInput.model_validate(data))
    dur_flag = next(f for f in flags if f['path'] == 'summary.medicines.0.duration')
    assert dur_flag['status'] == 'resolved'
    assert dur_flag['decision']['value'] == '30 days'


def test_canonical_medicine_matching_prevents_omeprazole_duplicate_flags():
    from app.reconciliation import reconcile
    data = sample()
    data['summary']['medicines'] = [{
        'name': field('Omeprazole', 'summary'),
        'dose': field('20 mg', 'summary'),
        'frequency': field('1-0-0 before food', 'summary'),
        'duration': field('10 days', 'summary'),
    }]
    data['prescription']['medicines'] = [{
        'name': field('Cap. Omeprazole 20mg', 'slip'),
        'dose': field('20mg', 'slip'),
        'frequency': field('1-0-0 (before food)', 'slip'),
        'duration': field('x 10 days', 'slip'),
    }]
    flags = reconcile(CaseInput.model_validate(data))
    assert not any(f['kind'] in ('conflict', 'missing_item', 'missing') for f in flags)

    # Real dosage difference MUST still trigger a conflict flag.
    data['prescription']['medicines'][0]['dose'] = field('40mg', 'slip')
    flags2 = reconcile(CaseInput.model_validate(data))
    assert any(f['kind'] == 'conflict' and f['path'] == 'medicines.omeprazole.dose' for f in flags2)


def test_single_doc_medicine_with_missing_duration_does_not_duplicate_missing_flag():
    from app.reconciliation import reconcile
    data = sample()
    data['summary']['medicines'] = []
    data['prescription']['medicines'] = [{
        'name': field('Cap. Omeprazole 20mg', 'slip'),
        'dose': field('20mg', 'slip'),
        'frequency': field('1-0-0', 'slip'),
        'duration': {'value': None, 'status': 'missing', 'sources': []},
    }]
    flags = reconcile(CaseInput.model_validate(data))
    open_med_flags = [f for f in flags if 'medicines' in f['path'] and f['status'] == 'open']
    assert len(open_med_flags) == 1
    assert open_med_flags[0]['kind'] == 'missing_item'


def test_extraction_cleans_harmless_empty_string_and_retries_once(monkeypatch):
    from app import documents
    calls = []
    valid = {
        'document_id': 'summary',
        'medicines': [{
            'name': {'value': 'Omeprazole', 'status': 'present', 'sources': [{'document_id': 'summary', 'line': 1, 'page': 1}]},
            'dose': {'value': '20 mg', 'status': 'present', 'sources': [{'document_id': 'summary', 'line': 1}]},
            'frequency': {'value': '1-0-0 before food', 'status': 'present', 'sources': [{'document_id': 'summary', 'line': 1}]},
            'duration': {'value': '', 'status': 'missing', 'sources': []},
        }],
        'follow_up': [],
        'warning_signs': [],
        'unreadable_regions': [],
        'care_instructions': [],
        'unrecognized_items': [],
    }

    def fake_chat(variable, prompt, content):
        calls.append(prompt)
        if len(calls) == 1:
            return {'document_id': 'summary', 'medicines': [], 'follow_up': ['bad plain string'],
                    'warning_signs': [], 'unreadable_regions': []}, {}
        return valid, {'calls': 1}

    monkeypatch.setattr(documents.nexus, 'chat', fake_chat)
    result, _ = documents.extract(documents.text_source('Omeprazole 20 mg 1-0-0 before food'), 'summary')
    assert len(calls) == 2
    assert result.medicines[0].duration.value is None
    assert result.medicines[0].duration.status == 'missing'
