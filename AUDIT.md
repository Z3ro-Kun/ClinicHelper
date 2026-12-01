# ClinicHelper implementation audit - updated 22 November 2026

## Draft validation and save position (23 November)

A synthetic live Nexus call reproduced the care-plan failure: the model returned saved document IDs (`summary`, `slip`) in `source_ids`, which had been reserved for external references. Known saved-document IDs are now recognized as local evidence and excluded from web citation IDs; unknown sources still reject the draft. The prompt gives an explicit JSON example. Suggestions use their own schema instead of the translation request schema: an audio script is optional and the app builds the eventual summary from selected instructions. Validation errors report field paths/types without patient content. One live synthetic call was made; local regression tests replay its document-citation behavior without additional paid calls.

Saving within the current workflow step no longer triggers navigation scrolling. The page restores its prior scroll position after rendering the updated case; changing workflow steps still scrolls to the top. JavaScript syntax checks passed; browser layout behavior has not been verified interactively.

## Trusted health-topic retrieval (23 November, follow-up)

Added authenticated, revision-checked search using the official MedlinePlus health-topic XML API. The coordinator enters a condition or medicine topic without patient details after saving and reviewing the case. Only HTTPS medlineplus.gov results are accepted; redirects, XML entities, oversized responses and malformed XML fail closed. Excerpts, URLs and retrieval timestamps are saved with the case. The model receives these excerpts with the reviewed case, and may propose non-medication care instructions with reference IDs. Unknown citation IDs reject the draft; valid IDs are converted to source URLs by code. All suggestions remain unapproved until selected and translated/reviewed by the coordinator. Raw draft and retrieved references are preserved in the audit. Citation membership does not prove that a suggestion is supported: the coordinator must check that it follows the source and applies to the patient.

This searches MedlinePlus health topics, not the whole web or a comprehensive drug database. No result for a drug is a normal outcome. Source retrieval is an external dependency and returns a visible error when unavailable. No Nexus calls were made during this continuation. Browser-level testing remains outstanding.

## Workflow simplification (23 November)

The coordinator UI now uses separate steps for structured case details, review, family plan and questions. Symptoms, documented diagnosis, discharge medicines, follow-up, warning signs and other advice have separate fields. These are composed into labeled source lines for the existing extraction route; they are not yet a separate structured intake API. Ordinary review cards use Correct / Needs correction with an optional replacement and automatically record the coordinator action and saved evidence path. Actual disagreements still require clarification; unreadable writing cannot be confirmed by clicking Correct. Empty-prescription review retains its explicit manual check.

Case ID is displayed after saving. Family access code is still issued only at final release of a reviewed translated plan, not after information checking. Added a model draft endpoint gated on resolved review items, which includes saved evidence and coordinator decisions and returns unapproved suggestions. The coordinator selects checked instructions before translation. Trusted-source web retrieval/common-care enrichment is not implemented; suggestions explicitly exclude model-memory advice. Browser interaction and live suggestion quality remain unverified.

## Nurse review and missed handwriting (22 November)

- A saved prescription photograph was routed to the vision model but returned an empty medicines array. A valid JSON response did not prove that the photograph contained no medication. No additional request with the saved photograph was made; nothing was guessed from the handwriting.
- Every prescription with zero extracted medicines now creates a blocking `prescription_review` item. Existing saved cases with a prescription image and zero medicines gain the blocker on the next case read. This invalidates any existing release until rechecked. The reviewer can record a sourced finding that no medicines are present only after inspecting the document, or add the medicines manually and resolve subsequent comparison flags.
- Replaced JSON as the nurse's editing surface with document cards, medicine fields, readable status choices, source line/image choices, other notes and care advice. The review queue translates flag paths into plain explanations and opens the original image and editor automatically for empty prescription results. Nurses can enlarge an image to inspect handwriting. The technical audit remains available in a collapsed panel.
- Manual corrections now verify referenced document IDs and line/page bounds against the saved originals before writing. The API keeps structured Pydantic data and recalculates flags after correction, so a new medication cannot bypass reconciliation. The original image is shown for human verification.
- Vision prompt now asks the model to inspect handwriting throughout each page and label partly unreadable medicine rows instead of silently discarding them; images use high detail. This is a prompting improvement, not a measured handwriting extraction guarantee. The local integration tests cover the empty-result blocker, saved-case migration, source validation, nurse corrections, and release blocking. No browser interaction test or new live image extraction was performed.

Scope: source review of Python routes, validation models, reconciliation, Nexus adapter, document handling, persistence, security, maintenance and coordinator/family frontend. Automated tests exercise local behavior with mocked model responses. This is not clinical validation or a penetration test.

## Requirement coverage

| Requirement | Finding |
|---|---|
| Text/image/audio intake | Implemented; family microphone questions require an already released plan. Pre-release family intake is missing. |
| Medicines, follow-up, warnings with evidence | Strict Pydantic envelope and source bounds checks exist. Actual extraction reliability is not established. |
| Flexible instructions | Diet/activity/environment/other instructions preserved and flagged for review. |
| Missing versus unreadable | Distinct statuses and standalone unreadable regions exist. |
| Deterministic comparison | Present; literal normalization can overflag equivalent names/frequencies and miss semantic matching. |
| Human resolution and audit | Present. Decisions are logged; final plan is manually authored, not mechanically derived from decisions. |
| Block unresolved medication conflicts | Present; all unresolved flags block plan creation and release. |
| Approved family text | Present with version-bound access. |
| Hindi/Telugu translation | Adapter and review exist; language quality and numerical fidelity need evaluation. |
| 60–90 second speech | Deliberately disabled. Provider alloy request works and returns MP3; application audio path still expects WAV. Do not simply enable the feature flag. |
| Approved-only Q&A | Exact approved variants only; unknown questions go to coordinator. |
| Spoken medicine clarification | Language/context hints exist; transcript confirmation and retained original recording are missing. |
| Reference interaction table | Missing; no supplied 20-row reference table present. No model-memory substitution. |
| Question log | Implemented; family can explicitly refresh replies. |
| Medicine timetable | Missing. |
| 15 synthetic pairs / handwritten photographs | Not provided as a complete evaluation set. |
| Accuracy, conflict recall, unsupported-claim measurements | Not implemented as a complete evaluated benchmark. Test counts are not these metrics. |

## Confirmed defects corrected during audit

- Old human answers could be reused after a new plan: answers now carry approval IDs and plan invalidation clears old answers.
- Family sessions now bind to the release credential hash; replacing the credential revokes old access.
- Text approval now removes old audio and duration so the new text cannot be accompanied by stale speech.
- Reviewed translation input is screened and text review checks question-list cardinality.
- Non-ASCII login credentials previously caused compare_digest TypeError; UTF-8 comparison supports them.
- Whitespace-only family questions now fail validation.
- The microphone Permissions-Policy header had an invalid separator; corrected.
- Explicit CSS display rules could override hidden elements; added a hidden override.
- Family chat had no reply refresh control; added an explicit control with no AI calls.
- Removed the unfinished test placeholder and added approval invalidation/session regression coverage.

## Outstanding risks and defects

1. Intake is all-or-nothing: a successful first extraction is lost when the second fails; retry spends credits again. Persisting a reviewable intake job with per-document results is required.
2. DOCX reader extracts body text only; embedded images, headers and other material can be omitted. Convert visually complex Word documents to PDF until coverage detection is implemented.
3. Correction endpoint validates schema but does not recheck references against original document bounds.
4. Session logout only deletes the browser cookie, not replayable signed sessions; passwords are a shared environment credential. Individual identities, session revocation and credential rotation need work.
5. Login rate limits are general process-local limits; production needs dedicated brute-force controls and shared limiting.
6. Raw recording is discarded after transcription; errors in medication names cannot be reviewed by listening. Recording timers and concurrency also need browser tests.
7. JSON parsing accepts a first object amid prose, without proving it is the unique intended object. Strict JSON/structured output support must be confirmed per Nexus alias.
8. Browser rendering, microphone permissions, mobile layout and accessibility have not been exercised in an actual browser during this audit.
9. Earlier README/team notes contain historical claims that conflict with current state; this audit takes precedence for outstanding items.
10. The synthetic-only application is not ready for real patient data or production use. Encrypted payloads are conditional on DATABASE_ENCRYPTION_KEY; no malware scanning or independently verified deployment controls exist.

## Provider probe

### Extraction repair, November 20 (supersedes the earlier blocker report below)

- Captured a synthetic Mistral response to `Viral fever with throat ache.`: it returned warning_signs as plain strings `fever` and `throat ache`. This was both a structural error and incorrect classification, not an empty upload problem. We did not coerce these strings into approved warning signs.
- Text extraction now uses NEXUS_EXTRACTION_MODEL when explicitly configured, otherwise NEXUS_VISION_MODEL (currently gpt-5-nano). General NEXUS_TEXT_MODEL is unchanged. All calls still use Nexus. This deliberately prioritizes extraction reliability over using the smaller text model.
- Replaced verbose JSON-schema metadata in the prompt with an explicit output instance and rules for empty collections, descriptive statements, and modality-specific evidence. Strict clinical field and source validation remains enabled. No automatic retry or guessed missing clinical values.
- Live gpt-5-nano extraction of the exact reported summary succeeded: empty medicines/warnings, source-backed descriptive statement. A synthetic prescription image also passed schema/source validation and extracted dose/frequency/duration/follow-up. Its model-produced boxes copied the example, so the final prompt uses an honest whole-image fallback and discourages duplicated material. These live checks do not prove fine-grained localization accuracy; coordinator evidence review is still required.
- DOCX embedded raster images now travel with extracted body text to the vision model. Both are displayed for review; source references distinguish text lines from numbered embedded images (not physical Word pages). Unsupported embedded image encodings fail visibly. PDF pages were already rendered for vision. DOCX layout, headers, and drawing shapes are not fully reconstructed.
- Added regression tests for the reported summary, text/image routing, mixed DOCX content, PDF rendering, invalid mixed source locations, missing-key rejection, and authenticated multipart intake with no summary file.
- Five live extraction requests were used in this repair: two Mistral diagnostics, one successful GPT summary, one rejected image response, and one successful image response. No patient records were sent. The later prompt refinements were checked locally, not with additional paid requests.
- The global Python environment lacked PyMuPDF and denied user-site installation. Created `.venv` with access to existing system packages and installed the project's `PyMuPDF>=1.25,<2` dependency there. Start with `.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload` to use that PDF-capable environment. This development environment inherits installed packages; production should install requirements into a clean environment.

One synthetic text extraction through the actual documents.extract path returned parseable JSON but failed schema/source validation. Therefore the original intake blocker is NOT resolved. Added field-path/type-only validation diagnostics; no document text is logged and no automatic retry occurs. No second extraction call was made to speculate at a fix.

One short English request with model=polly-standard, voice=alloy and input only returned HTTP success, content-type audio/mpeg and 19,916 bytes. This verifies connectivity and audio bytes, not intelligibility, Indian-language support, duration or clinical pronunciation. The script test_polly_provider.py reproduces the provider request and does not call other models.
