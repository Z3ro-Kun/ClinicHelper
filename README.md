# ClinicHelper

Clinical discharge document comparison and nurse-approved family guidance. **Use synthetic cases only.** An AI extraction is a draft for human review, not a prescription or medical decision.

## Start locally

1. Install `requirements.txt` in a Python environment and put the required variables from `.env.example` in `.env`. The project-local `.venv` includes PyMuPDF for PDF support on this machine.
2. Start with `.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload` in PowerShell.
3. Visit http://127.0.0.1:8000/ for family sign-in, or follow **Are you a care coordinator?** to `/login`. Coordinator sign-in uses `COORDINATOR_USERNAME` and `COORDINATOR_PASSWORD`, not the bearer token.
4. Run `.\.venv\Scripts\python.exe -m pytest -q` for automated tests.

## Clinical workflow

The coordinator submits a typed summary and a prescription image, PDF, DOCX or text file. Image/PDF pages and embedded DOCX raster images go to the Nexus vision model. Structured evidence records source lines or image regions. For text, extraction defaults to the configured vision model unless `NEXUS_EXTRACTION_MODEL` is supplied. The text, vision, translation and transcription adapters all call the Nexus gateway.

The coordinator sees plain-language review cards and the original documents. If no medicines are extracted from a prescription, the app explicitly blocks approval and requests a document check. The coordinator can enter medicines using labeled fields and select a source line or image. Each correction recomputes discrepancies and is audited. The family receives only a reviewed and released plan; unsupported questions appear in the coordinator's queue.

`TTS_ENABLED=false` currently provides a reviewed, translated **text-only** plan. A standalone provider probe produced Polly MP3 with `voice=alloy`, but the application audio route still assumes WAV. Do not enable TTS until the application validates its language, audio format and duration. Spoken questions can be recorded in the family chat after release, but their transcripts still require manual verification for uncertain medicine names.

## Limits

Handwriting extraction remains unreliable on difficult photographs. The nurse must compare the original with every extracted medicine, dose and timing. This is a development prototype, not validated for real patients or a clinical deployment. Individual staff accounts, measured extraction and conflict recall on a synthetic evaluation set, browser usability testing, production operations, and a supplied interaction reference table remain unfinished. Read [AUDIT.md](AUDIT.md), [TEAM_WALKTHROUGH.md](TEAM_WALKTHROUGH.md) and [SECURITY.md](SECURITY.md) for decisions and detailed status.
