# ClinicHelper: team implementation and review notebook

This is the living explanation of what we are building, why, and what remains unfinished. Updated 17 November 2026.

## Current implementation
### Family-first and structured-output correction (17 November 2026)
The first integrated UI incorrectly made coordinator sign-in the default entry and placed several action errors in one status line below intake. The root route now opens family access first, with an explicit "Are you a care coordinator?" link to the separate coordinator login. The coordinator workspace remains protected at `/coordinator`.

Validation and API failures now appear next to the originating field or action: case lookup errors sit below the case ID, intake validation sits beside alias/summary/prescription/confirmation, extraction failures sit below the extraction action, and review/plan decisions have local status regions. This prevents a failure above the fold from appearing as if nothing happened.

The document adapter previously assumed every successful Nexus response contained a bare JSON string. Models can wrap JSON in Markdown/prose, return OpenAI text blocks, or spend a GPT-5 completion budget on reasoning and leave the visible content empty. The adapter now requests JSON-object output, uses `max_completion_tokens` plus low reasoning effort for GPT-5 models, accepts fenced/prose-wrapped JSON safely, rejects empty/truncated output, and records only a privacy-safe invalid-output metric. Schema and source validation still run afterward; flexible parsing does not relax clinical validation.

### Integrated authentication, family chat and TTS-cold milestone (17 November 2026)
The coordinator token is no longer entered into browser JavaScript. `/login` accepts a separately configured coordinator name and password, exchanges them for a signed eight-hour HttpOnly SameSite session cookie, and then opens `/coordinator`. The long coordinator bearer token remains available for API/CLI compatibility and as a server-side role secret. This is safer and more usable than copying a long token into every page, but it is still one shared coordinator account rather than enterprise identity or MFA.

The family flow now has a separate access page and chat page. A valid case ID plus release code is exchanged for a case-bound HttpOnly family session; the release code is not retained in page storage. The chat composer supports typed questions, direct microphone recording, and TXT/DOCX/PDF/image attachments. Attachments are encrypted with the case and always enter the coordinator queue as pending. They are not sent to a model and cannot modify the approved plan. Legacy binary `.doc` is rejected; users must convert it to DOCX or PDF.

Whisper requests now include the chosen Hindi/Telugu language code. Follow-up recordings also receive up to 500 characters of the clinician-approved plan as vocabulary context, while intake recordings receive only extracted medicine names. This reduces medicine-name errors but does not make transcription authoritative. The original question remains a review item and uncertain medicine wording must be confirmed by the coordinator.

`TTS_ENABLED=false` deliberately keeps Polly cold while the supplied `polly-standard` Nexus alias is misrouted. Coordinators can review and release a clearly marked text-only plan through a separate text-review state. Family audio reports unavailable instead of failing. When TTS is enabled later, the original 60–90 second audio gate remains in force. The audit log records whether released content included audio; the team must not claim that the audio must-have is complete while this flag is off.

The refreshed interface separates authentication from work, keeps document intake and reconciliation in the coordinator workspace, and turns the family portal into a mobile-friendly conversation. Thirty-three automated tests now cover the earlier clinical/security behavior plus HttpOnly login sessions, TTS-cold text release, case-bound family sessions and pending attachment handling.

### Security, privacy and operations milestone
Added deterministic input screening before text extraction/translation, post-transcription screening and post-vision extraction screening. Rejections store only rule/category, length and a hash. Added separate coordinator and auditor roles, hashed release tokens, application payload/audit encryption with Fernet, production TLS and Nexus HTTPS checks, allowed-host enforcement, strict browser headers, in-process rate limits, privacy-safe aggregate metrics, case deletion and a retention maintenance command. Production refuses missing/weak security configuration.

The design does not add semantic response caching. Cross-case similarity reuse is unsafe for clinical instructions and could expose another family's content. Exact approved case/revision retrieval remains the safe approach. No webhooks or third-party enrichment were added because the workflow does not require them.

Security tests cover ciphertext at rest, failure with the wrong key, PII/injection rejection without content logging, role separation, production configuration, metrics minimization and retention deletion. Limitations remain: shared role tokens rather than individual identity, in-memory rather than distributed rate limits, SQLite for demonstration, no malware scanner and no automated alert delivery. See SECURITY.md, ETHICS.md and OPERATIONS.md for controls and runbooks.
### Document intake and family release milestone (current)
The synthetic example button was removed. New modules: documents.py handles image validation, PDF rendering and strict extraction/source validation; nexus.py handles backend-only model requests; workflow.py handles intake, corrections, translated plan review, WAV audio generation, release and family questions. All sources remain available to the coordinator. The model names are read from .env without exposing the key.

Why one vision pass: images and PDF pages are sent to the configured Nexus vision endpoint for transcription plus structured extraction in one call. There is no separate local AI OCR model and no assumption that nano-banana supports this API; live capability verification is required. PDFs render every page to avoid silently ignoring scanned content. This favors document coverage over token savings; optimization must later be measured.

Why manual canonical plan authoring: resolution logs alone do not define a consistent final plan. The coordinator writes verified statements and evidence after resolving all flags, then requests translation. Translated statements and FAQ variants are editable and require explicit review. The TTS adapter requests WAV so duration can be checked in Python. Audio outside 60–90 seconds cannot be released; revise the script and review again. Approval binds the current version. Clinical corrections or changed flag decisions invalidate the plan and family token.

Why conservative follow-up retrieval: exact approved question variants return their corresponding approved translated statement. Previously human-approved exact replies may be reused in the same case. Other questions receive a fixed referral and are logged for review. This deliberately sacrifices paraphrase recall; it is not semantic RAG. No medical answer is generated from model memory. Coordinator responses must be entered in the family language and explicitly approved.

Nexus usage data is retained when supplied; absent usage stays null, never a fabricated zero. API timing is recorded. Live calls could not be verified because DNS resolution of the configured gateway failed. PyMuPDF installation also failed due to network DNS restrictions. The PDF code is present but needs the dependency installed on the user's machine. Current adapter paths assume an OpenAI-compatible gateway and are configurable in .env.example; model aliases alone do not prove endpoint support.

Testing covers source rejection, malformed uploads, unresolved-item blocking, duration gating, approved-only family access, unsupported-question escalation, approved human responses and revocation after corrections, using mocked Nexus responses. This is not evidence of live model accuracy or completed clinical evaluation. Earlier milestone notes below are historical.
### Flexible data and basic frontend milestone
The root URL now serves a coordinator form for manually entering medicines, follow-up, warnings, categorized care instructions, unrecognized text, and unreadable source lines. A synthetic example helps test the workflow. The screen creates cases, loads them by ID, shows source JSON, records decisions, refreshes revisions and displays audit history. Credentials remain in the current page only; dynamic source text is rendered using textContent to prevent HTML execution.

Care instructions use a fixed validated envelope with flexible instruction text. Categories include diet, activity, environment, monitoring, wound care, devices, hydration, sleep, lifestyle and other. Unknown subject matter is retained under other or unrecognized_items. Each item keeps its source. Empty new collections preserve compatibility with older cases; they do not prove a document has been fully reviewed.

All flexible instructions require review even when wording agrees. Cross-document differences receive instruction_difference; content on only one side receives instruction_omission. These labels do not claim clinical contradiction. Semantic matching is not implemented. No medical advice is inferred from category membership.

The frontend currently supports manual structured entry, not document OCR uploads. Follow-up/warning/unrecognized multiline inputs use entered row numbers as source lines; medicine and care entries have explicit source-line inputs. The API additionally supports unreadable field status and image regions. Full source document highlighting and field-level status controls remain future work. Decisions are audit records, not yet edits to an approved canonical care plan.

The repository currently contains a backend foundation, not the completed multimodal product. Run `python -m uvicorn app.main:app --env-file .env --reload` and visit http://127.0.0.1:8000/docs for its interactive API. Set COORDINATOR_TOKEN in .env; authenticated requests use Authorization: Bearer followed by that token. Do not put credentials into screenshots or Git.

## Decisions and reasons
| Decision | Reason and tradeoff |
|---|---|
| FastAPI backend | Typed request validation and an inspectable API help the team explain and test workflow boundaries. |
| Pydantic models | Reject unexpected keys and inconsistent values. Schema validity does not establish clinical truth. |
| Explicit missing and unreadable statuses | Missing means the source lacks a value; unreadable means material exists but cannot be interpreted. Each needs a different reviewer response. |
| Preserve standalone unreadable regions | A model may fail to recognize an entire medicine line. The review item must survive without a medicine object. |
| No default dose or frequency | Defaults could turn missing evidence into a fabricated instruction. Administrative defaults are acceptable. |
| Code compares extracted values | Comparisons and release permissions must be reproducible and independent of a model's willingness to follow a prompt. |
| Conservative string normalization | Whitespace and casing are normalized. Brand aliases and abbreviations are not guessed; supplied reference mappings and reviewer matching will be added. This can overflag equivalent wording. |
| SQLite transactions for the first milestone | Simple local development with atomic case and audit writes. PostgreSQL and individual accounts are planned before a production deployment. JSON remains the clinical payload, not a collection of concurrently overwritten files. |
| Revision checks | A stale reviewer decision receives HTTP 409 instead of silently overwriting newer work. |
| Explicit evidence on decisions | A nurse correction must be distinguishable from model extraction and traceable to a source or recorded clarification. |
| Family release disabled for now | Flag resolution alone does not constitute approval of translated text and audio. The unfinished application must fail closed. |
| Nexus model IDs left empty | The assigned catalog has not been supplied. Inventing IDs or routing to a different provider would violate project requirements. |

## What happens in the implemented path
An authenticated coordinator submits two structured extractions. Pydantic validates them. Python creates flags for unknown fields, unreadable regions, duplicate medicine names, cross-document omissions, differing dose/frequency/duration and differences in follow-up/warnings. The database saves the case and an audit event together. The coordinator can resolve or escalate a flag with evidence and a reason. The revision increases. Readiness reports remaining blockers; it always denies family release at this milestone.

## Remaining work in dependency order
1. Mentor review of DESIGN.md; first five manually annotated synthetic cases.
2. Confirm Nexus base URL, enabled models, schemas, image coordinates, speech endpoints and usage reporting.
3. Implement upload checks, source preservation, text/vision extraction, transcription and validated retries. Treat all uploaded instructions as untrusted data.
4. Build coordinator screens with highlighted sources, manual extraction correction and automatic re-comparison. Current decisions are logged but do not yet update a canonical final plan.
5. Build per-user authentication, case-bound family access, question queue and approved response delivery.
6. Build canonical plan review, translation checks, audio script approval, TTS generation, duration verification and version-bound release. Reviewers must be able to check the target language.
7. Complete 15 cases including real handwritten photographs and human audio recordings. Test unseen inputs and injection categories.
8. Establish working baseline, compare models, measure and optimize real Nexus token usage. No baseline tag or savings claims until measured.
9. Deploy with HTTPS, secrets management, backups, access controls, rate limits and error monitoring. Prepare required evidence, slides, write-up and demo.

## Questions likely in review
**Why use AI?** To interpret documents, images and speech and translate approved facts. Its output remains subject to validation and human review.

**Why not ask an LLM which prescription is correct?** The supplied material cannot establish which conflicting instruction is intended. A clinician must verify it.

**Can a nurse answer questions absent from the plan?** The coordinator queue accepts those questions. A human can document and approve an appropriate response or escalate; subsequent AI answers use that case's approved material.

**Does JSON validation prevent hallucinations?** No. It checks structure and constraints; source evidence, clinical review, comparison rules and evaluation address factual correctness.

**How are tokens reduced?** Planned: cache unchanged extraction, crop uncertain image regions, constrain output schemas and retrieve only the current approved plan. Savings must be measured against the same working baseline cases.

**Is this production ready?** No. The foundation is testable, but Nexus processing, complete review UI, final approval, family access and deployment controls remain unfinished.
