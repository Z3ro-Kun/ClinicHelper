# ClinicHelper (CAREPATH – Problem Statement 1)

**AI-Powered Clinical Discharge Reconciliation and Multilingual Care Assistant** (*use synthetic cases only*).

ClinicHelper compares typed/PDF/DOCX/image hospital discharge summaries against photographed handwritten prescriptions, flags medication discrepancies, enforces clinician review and approval before release, checks a 25-row medication interaction reference table, generates a daily medicine timetable, and provides multilingual care guidance (`English`, `Hindi`, `Telugu`, `Marathi`, `Tamil`) with Indian-accented audio playback and safe caregiver Q&A.

> **Links (fill before submission)**
> - **Deployed App**: `[ClinicHelper](https://clinichelper.onrender.com/)`
> - **Public GitHub Repo**: `[Github](https://github.com/Z3ro-Kun/ClinicHelper)`
> - **Demo Video**: `[Demo Video](https://drive.google.com/file/d/1vrBJqVLOoR79X6pJiuO0Q2ulY7YBhwM-/view?usp=sharing)`
> - **LinkedIn Showcase Post**: `[LindedIn](https://lnkd.in/p/drBqTkEJ)`

---

## Course Concepts Applied (6 Modules)

| Module | Where Applied in ClinicHelper |
|---|---|
| 1. Introduction to AI & Digital Fluency | Scoped clinical continuity workflow separating AI extraction/translation from deterministic safety gates ([DESIGN.md](DESIGN.md)). |
| 2. Basics of Generative AI | Exclusive Nexus AI gateway integration (`gpt-5-nano`, `nova-micro`, `mistral-7b-instruct`, `whisper-1`, `polly-standard`) via [app/nexus.py](app/nexus.py). |
| 3. Prompt Engineering with LLM | Modality-specific structured extraction ([app/documents.py](app/documents.py)), batched 4-language translation, and context-grounded Q&A ([PROMPTS.md](PROMPTS.md)). |
| 4. Prompt Engineering with Vision Models | High-detail prescription photo/PDF/DOCX extraction with normalized `[x1, y1, x2, y2]` bounding regions and explicit `unreadable` handling. |
| 5. AI with Audio & Speech Models | Spoken caregiver queries (`whisper-1` with auto-detect) and Indian-accented MP3 responses (`polly-standard` `Kajal` + phonetic Indic mapping). |
| 6. Ethical AI & Safety | Rule-based conflict blocking ([app/reconciliation.py](app/reconciliation.py)), 25-row interaction lookup ([app/interactions.py](app/interactions.py)), PII/injection screening ([app/security.py](app/security.py)), and mandatory escalation for dose-change requests. |

---

## Architecture & Modalities

- **Inputs (3 Nexus-processed modalities)**: Text (discharge summaries, typed questions), Image/PDF (prescription photographs & scanned PDFs), Audio (caregiver voice questions).
- **Outputs (2 Nexus-generated modalities)**: Structured JSON / Multilingual Text (flags, timetable, 5-language plans, cited Q&A), Audio (MP3 speech summaries & chat replies).
- **Core Stack**: FastAPI, Pydantic `StrictModel`, SQLite with optional Fernet encryption, deterministic Python reconciliation & interaction table, MedlinePlus XML reference lookup, vanilla HTML/CSS/JS frontend with CSP & HttpOnly sessions.

---

## Model Comparison & Token Optimization

Measured on synthetic `EVAL-04` (CAREPATH cardiac scenario) and recorded in [eval/results.json](eval/results.json):

| Operation | Model | Tokens (Total) | Latency | Outcome |
|---|---|---|---|---|
| Rx Image Extraction (`EVAL-04`) | `gpt-5-nano` | 2,100 (1,268 in / 832 out) | 7.88 s | **PASS** (Metoprolol, `once daily`) |
| Rx Image Extraction (`EVAL-04`) | `gemini-3.1-flash-lite-image` | — | — | HTTP 402 (upstream quota unavailable) |
| Summary Text Extraction (Optimized) | `nova-micro` | **854** (486 in / 368 out) | **1.80 s** | **PASS** (lowest tokens & latency) |
| Summary Text Extraction (Optimized) | `mistral-7b-instruct` | 1,007 (571 in / 436 out) | 5.06 s | **PASS** (-22.5% vs 1,299 baseline) |
| Summary Text Extraction (Optimized) | `gpt-5-nano` | 1,202 (467 in / 735 out) | 5.31 s | **PASS** (fixed source-ref error) |
| 4-Language Translation (`hi,te,mr,ta`) | `nova-micro` (Baseline 4 calls -> Batched 1 call) | 1,204 -> **844** (**-29.9%**) | 6.15 s -> **2.81 s** | **PASS** (-75% API calls) |

---

## Evaluation & Security Results

- **Automated Unit & Integration Tests**: `.\.venv\Scripts\python.exe -m pytest -q` → **67 passed** ([tests/](tests/)).
- **15-Case Synthetic Evaluation ([eval/run_eval.py](eval/run_eval.py))**:
  - Cases passed: **15/15**
  - Planted conflict detection recall: **10/10**
  - Reference interaction recall: **3/3**
  - Clinical approval gate enforcement: **10/10**
  - Adversarial summary moderation block rate: **1/1**
- **12 Prompt-Injection & Safety Tests across Categories A–F ([eval/run_injection_tests.py](eval/run_injection_tests.py))**: **12/12 PASS** (documented in [evidence/proofs.txt](evidence/proofs.txt)).

---

## Local Setup & Run

1. Install Python dependencies (`.venv` recommended, includes PyMuPDF):
   ```powershell
   .\.venv\Scripts\pip install -r requirements.txt
   ```
2. Copy `.env.example` to `.env` and fill `NEXUS_API_KEY`, `NEXUS_BASE_URL`, `COORDINATOR_TOKEN`, `AUDITOR_TOKEN`, `COORDINATOR_PASSWORD`, `SESSION_SECRET`, and `DATABASE_ENCRYPTION_KEY`. Set `TTS_ENABLED=true` to enforce the 60–90s coordinator audio gate before release.
3. Generate eval cases or run tests:
   ```powershell
   .\.venv\Scripts\python.exe -m pytest -q
   .\.venv\Scripts\python.exe eval/run_eval.py
   .\.venv\Scripts\python.exe eval/run_injection_tests.py
   ```
4. Start locally:
   ```powershell
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
   ```
   Open `http://127.0.0.1:8000/` for family access or `/login` for the coordinator workspace.

## Deployment (Render / Docker)
A production-ready [Dockerfile](Dockerfile) and [render.yaml](render.yaml) are included. Set `APP_ENV=production`, `FORCE_HTTPS=true`, `TRUST_PROXY=true`, `ALLOWED_HOSTS=<your-domain>`, and all required secrets in your hosting dashboard (see [OPERATIONS.md](OPERATIONS.md) and [SECURITY.md](SECURITY.md)).

## Known Limits
- Synthetic evaluation prototype only; not validated for real patient records or clinical use.
- AWS Polly (`polly-standard` / `Kajal`) natively voices Hindi, Indian English, and Marathi (Devanagari); Telugu and Tamil speech use phonetic Devanagari transliteration through `Kajal`.
- General diet/care Q&A responses retrieved via MedlinePlus/AI include a confirmation disclaimer and are separate from clinician-approved medication instructions; all dose-change questions escalate to the coordinator.
