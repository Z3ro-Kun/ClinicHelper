import os
import hmac
from uuid import uuid4
from pathlib import Path
from fastapi.staticfiles import StaticFiles
from fastapi import FastAPI, Depends, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from pydantic import Field
from app.models import CaseInput, Decision, StrictModel
from app.reconciliation import reconcile
from app.store import transaction, get, save, audit, audit_rows, delete_case, metric_summary, generate_case_id
from app.interactions import lookup_interactions
from app.security import (coordinator, reviewer_or_auditor, SecurityMiddleware, fingerprint,
                          create_session, read_session, SESSION_COOKIE, SESSION_SECONDS)
from dotenv import load_dotenv

load_dotenv()
app = FastAPI(title='ClinicHelper', version='0.1.0')
app.add_middleware(SecurityMiddleware)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=[x.strip() for x in os.getenv('ALLOWED_HOSTS', 'localhost,127.0.0.1,testserver').split(',') if x.strip()])
STATIC = Path(__file__).parent / 'static'
app.mount('/static', StaticFiles(directory=STATIC), name='static')


def require_case(db, case_id):
    case = get(db, case_id)
    if case is None:
        raise HTTPException(404, 'Case not found')
    if (case.get('sources', {}).get('prescription') and not case['input']['prescription']['medicines']
            and not any(f['kind'] == 'prescription_review' for f in case['flags'])):
        case['flags'].append(dict(id='prescription-review', kind='prescription_review',
                                 path='prescription.medicines', left=None, right=None, status='open'))
        case['revision'] += 1
        from app.workflow import invalidate
        invalidate(case)
        save(db, case)
        audit(db, case_id, 'system', 'prescription_review_required', {'reason': 'No medicines extracted'})
    case['interactions'] = lookup_interactions(case)
    return case


@app.get('/')
def home(request: Request = None):
    if request is None:  # Direct-call compatibility for lightweight unit tests.
        return (STATIC / 'family.html').read_text(encoding='utf-8')
    return RedirectResponse('/family', 303)


@app.get('/login', response_class=HTMLResponse)
def login_page():
    return (STATIC / 'login.html').read_text(encoding='utf-8')


@app.get('/coordinator', response_class=HTMLResponse)
def coordinator_home():
    return (STATIC / 'index.html').read_text(encoding='utf-8')


class Login(StrictModel):
    name: str = Field(min_length=1, max_length=100)
    credential: str = Field(min_length=1, max_length=512)


@app.post('/auth/login')
def login(body: Login, response: Response):
    username = os.getenv('COORDINATOR_USERNAME', '')
    password = os.getenv('COORDINATOR_PASSWORD', '')
    if not username or not password:
        raise HTTPException(503, 'Coordinator login is not configured. Set COORDINATOR_USERNAME and COORDINATOR_PASSWORD.')
    if not (hmac.compare_digest(body.name.strip().encode(), username.encode()) and hmac.compare_digest(body.credential.encode(), password.encode())):
        raise HTTPException(401, 'Invalid name or credential.')
    response.set_cookie(SESSION_COOKIE, create_session('coordinator', username), max_age=SESSION_SECONDS,
                        httponly=True, secure=os.getenv('APP_ENV', 'development').lower() == 'production',
                        samesite='strict', path='/')
    return {'authenticated': True, 'name': username, 'role': 'coordinator'}


@app.get('/auth/me')
def me(request: Request):
    session = read_session(request)
    if not session or session.get('role') != 'coordinator':
        raise HTTPException(401, 'Login required.')
    return {'name': session.get('sub'), 'role': session.get('role')}


@app.post('/auth/logout')
def logout(response: Response):
    response.delete_cookie(SESSION_COOKIE, path='/')
    return {'logged_out': True}


@app.get('/health')
def health():
    production = os.getenv('APP_ENV', 'development').lower() == 'production'
    return {'status': 'ok', 'nexus_configured': bool(os.getenv('NEXUS_API_KEY')),
            'environment': 'production' if production else 'development',
            'database_encryption': bool(os.getenv('DATABASE_ENCRYPTION_KEY')),
            'tts_enabled': os.getenv('TTS_ENABLED', 'false').lower() == 'true',
            'https_required': os.getenv('FORCE_HTTPS', 'false').lower() == 'true'}


@app.post('/cases', status_code=201)
def create_case(body: CaseInput, actor=Depends(coordinator)):
    with transaction() as db:
        case_id = generate_case_id(db, body.patient_alias)
        case = {'id': case_id, 'input': body.model_dump(), 'flags': reconcile(body),
                'status': 'review_required', 'revision': 1, 'questions': []}
        case['interactions'] = lookup_interactions(case)
        save(db, case)
        audit(db, case['id'], actor, 'case_created', {'revision': 1})
    return case


@app.get('/cases/{case_id}')
def read_case(case_id: str, actor=Depends(coordinator)):
    with transaction() as db:
        return require_case(db, case_id)


class Resolution(Decision):
    expected_revision: int = Field(ge=1)


@app.post('/cases/{case_id}/flags/{flag_id}/resolve')
def resolve(case_id: str, flag_id: str, body: Resolution, actor=Depends(coordinator)):
    with transaction() as db:
        case = require_case(db, case_id)
        if body.expected_revision != case['revision']:
            raise HTTPException(409, 'Case changed; reload before deciding')
        flag = next((f for f in case['flags'] if f['id'] == flag_id), None)
        if not flag:
            raise HTTPException(404, 'Flag not found')
        flag['decision'] = body.model_dump()
        flag['status'] = 'escalated' if body.action == 'escalate' else 'resolved'
        case['revision'] += 1
        from app.workflow import invalidate
        invalidate(case)
        save(db, case)
        audit(db, case_id, actor, 'flag_decision', {'flag_id': flag_id, **body.model_dump()})
        return case


@app.get('/cases/{case_id}/readiness')
def readiness(case_id: str, actor=Depends(coordinator)):
    with transaction() as db:
        case = require_case(db, case_id)
        blocked = [f['id'] for f in case['flags'] if f['status'] != 'resolved']
        tts_enabled = os.getenv('TTS_ENABLED', 'false').lower() == 'true'
        plan = case.get('plan', {})
        plan_ready = (plan.get('status') == 'audio_review' and 60 <= plan.get('duration', 0) <= 90) if tts_enabled else plan.get('status') == 'text_review'
        return {'blocking_flags': blocked, 'reconciliation_complete': not blocked,
                'release_allowed': not blocked and plan_ready, 'tts_enabled': tts_enabled,
                'reason': ('Release requires review of the final translated plan and 60-90 second audio.' if tts_enabled
                           else 'TTS is temporarily unavailable; release requires review of the final translated text.')}


@app.get('/cases/{case_id}/audit')
def history(case_id: str, actor=Depends(reviewer_or_auditor)):
    with transaction() as db:
        require_case(db, case_id)
        return audit_rows(db, case_id)


@app.get('/operations/metrics')
def operations_metrics(actor=Depends(reviewer_or_auditor)):
    with transaction() as db:
        return {'metrics': metric_summary(db), 'contains_clinical_content': False}


class DeleteConfirmation(StrictModel):
    expected_revision: int = Field(ge=1)
    confirmed: bool
    reason: str = Field(min_length=5, max_length=500)


@app.delete('/cases/{case_id}')
def remove_case(case_id: str, body: DeleteConfirmation, actor=Depends(coordinator)):
    if not body.confirmed:
        raise HTTPException(422, 'Explicit deletion confirmation is required.')
    with transaction() as db:
        case = require_case(db, case_id)
        if case['revision'] != body.expected_revision:
            raise HTTPException(409, 'Case changed; reload before deleting.')
        audit(db, None, actor, 'case_deleted', {'case_id_hash': fingerprint(case_id), 'reason': body.reason})
        delete_case(db, case_id)
    return {'deleted': True}


@app.get('/family', response_class=HTMLResponse)
def family_home():
    return (STATIC / 'family.html').read_text(encoding='utf-8')


@app.get('/family/chat', response_class=HTMLResponse)
def family_chat():
    return (STATIC / 'family-chat.html').read_text(encoding='utf-8')


from app.workflow import router
app.include_router(router)
