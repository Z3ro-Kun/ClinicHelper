# ClinicHelper Design Brief (CAREPATH – Problem Statement 1)

Status: Complete working prototype (synthetic records only; not validated for real patient deployment).

## 1. Problem, Target Users & Solution
Hospital discharge summaries and handwritten prescriptions frequently contain conflicting medication doses, frequencies, durations, and follow-up schedules. **ClinicHelper** reconciles these documents using Nexus AI extraction plus deterministic Python rule checks, enforces clinician approval before release, and delivers simplified multilingual text, a daily medicine timetable, and Indian-accented audio guidance to patients and caregivers.

- **Care Coordinator (`/coordinator`, `/login`)**: Uploads typed/PDF/DOCX/image summaries and prescription photos, inspects extracted fields alongside source evidence, resolves conflicts/missing/unreadable flags, reviews 25-row reference interactions, approves English + regional translations, and releases a case-bound access code.
- **Patient / Caregiver (`/family`, `/family/chat`)**: Logs in with a short name-based Case ID and 6-character access code (changeable after login), views approved care instructions and a daily medicine timetable, switches between **English (`en`), Hindi (`hi`), Telugu (`te`), Marathi (`mr`), and Tamil (`ta`)** or relies on automatic language detection, asks typed/spoken questions, and listens to audio replies.

## 2. Core Workflow & Architecture
- **Backend**: Python FastAPI ([app/main.py](app/main.py), [app/workflow.py](app/workflow.py)), Pydantic `StrictModel` validation ([app/models.py](app/models.py)), deterministic reconciliation ([app/reconciliation.py](app/reconciliation.py)), 25-row interaction lookup & timetable ([app/interactions.py](app/interactions.py)), MedlinePlus XML reference search ([app/references.py](app/references.py)), SQLite transactional storage with optional Fernet payload encryption ([app/store.py](app/store.py)), and deterministic input screening + HttpOnly session auth ([app/security.py](app/security.py)).
- **Frontend**: Vanilla HTML/CSS/JS under [app/static/](app/static/) with strict CSP headers; no API keys ever reach the browser.

## 3. Nexus AI Models & Purposes
All AI calls run exclusively through the Nexus AI gateway ([app/nexus.py](app/nexus.py)):
- **Vision / Document Extraction**: `gpt-5-nano` (`NEXUS_VISION_MODEL`) — extracts structured JSON from prescription images/PDFs/DOCX and discharge summaries (also benchmarked against `nova-micro`, `mistral-7b-instruct`, and `gemini-3.1-flash-lite-image`).
- **Translation & Plan Drafting**: `nova-micro` (`NEXUS_TRANSLATION_MODEL`) — translates clinician-authored plans into Hindi, Telugu, Marathi, and Tamil in one batched call.
- **Speech-to-Text**: `whisper-1` (`NEXUS_TRANSCRIPTION_MODEL`) — transcribes spoken family questions (with auto-detection when enabled).
- **Text-to-Speech**: `polly-standard` (`NEXUS_TTS_MODEL`, `voice=Kajal`, MP3) — generates Indian-accented audio for Hindi, English, and Marathi natively, and phonetic Devanagari audio for Telugu and Tamil.

## 4. Modalities
- **Inputs (3)**: Text (discharge summaries & typed questions), Image/PDF (prescription photos & scanned pages via Nexus vision), Audio (recorded caregiver questions via `whisper-1`).
- **Outputs (2)**: Structured JSON & Multilingual Text (reconciliation flags, timetable, translated plans & Q&A), Audio (MP3 speech summaries and chat replies via `polly-standard`).

## 5. Structured JSON Schema
`Extraction` ([app/models.py](app/models.py)):
- `document_id`: `"summary" | "prescription"`
- `medicines`: list of `{name, dose, frequency, duration}`, where each field is a `ClinicalField`: `{value: str | null, status: "present" | "missing" | "unreadable", sources: [{document_id, page?, line?, region?}]}`
- `follow_up`, `warning_signs`, `unrecognized_items`: `list[ClinicalField]`
- `care_instructions`: `list[{category, instruction: ClinicalField}]`
- `unreadable_regions`: `list[Source]`

## 6. Human Review, Safety Boundaries & Failure Scenarios
- **Safety boundaries**: Deterministic Python rules compare documents and block plan drafting/release (`HTTP 409`) if any flag (`conflict`, `missing`, `unreadable`, `missing_item`, `prescription_review`, etc.) is open or escalated. Nurse edits invalidate prior approvals (`invalidate`). High-risk dose-change requests (e.g., doubling or stopping a dose) are escalated to the coordinator queue with `"Please ask your doctor or nurse."`
- **Failure scenarios**:
  1. *Unreadable dose or blank prescription extraction*: Retained as `unreadable` or `prescription_review` blocker; release is blocked until manually inspected/clarified.
  2. *Prompt injection or PII in text/image/audio*: Screened by `moderate_text` (pre-extraction, pre-translation, post-transcription, post-vision), untrusted-source prompt framing, and strict schema/source bounds validation (`validate_sources`).
  3. *Nexus HTTP failure, 402 quota error, or malformed JSON*: Fails closed with HTTP 502/503 without partial approval or silent retries; clinical state in SQLite remains intact.

## 7. Test Data Sources & Licences
All 15 evaluation cases in `eval/` (including synthetic clinic prescription PNGs generated via Pillow and synthetic clinical scenarios) are 100% team-authored synthetic data containing zero real patient records (academic prototype use). MedlinePlus health-topic XML excerpts come from the public U.S. National Library of Medicine MedlinePlus Web Service (`medlineplus.gov`).
