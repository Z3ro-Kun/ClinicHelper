# ClinicHelper design brief

Status: initial implementation foundation. Mentor approval is pending. This is not a completed clinical application.

## Problem and users
Reconcile synthetic discharge summaries and photographed handwritten prescriptions before releasing a family care plan. A care coordinator reviews discrepancies; a family member reads or listens in Hindi or Telugu. The system must not prescribe, diagnose, or invent missing information.

## Workflow and architecture
Python FastAPI backend, Pydantic validation, transactional database storage, and separate coordinator and family views. All AI operations use the assigned Nexus platform. Text, prescription images and recorded questions are inputs; approved translated text and Nexus-generated speech are outputs.

Nexus text extraction and vision/OCR produce structured evidence. Speech transcription converts family questions. Python comparisons flag differences. Missing values and unreadable regions are distinct. A reviewer can transcribe unreadable material, request a clearer upload, or escalate it. Corrections must trigger reconciliation again. Resolution decisions need an actor, source/evidence, reason, and timestamp.

Final translated wording and audio script require review. No unresolved medication issue may pass the backend release gate. Questions outside the approved plan enter a coordinator queue; approved responses become case-specific approved content. Treatment decisions needing prescriber clarification are escalated. No AI answer is generated from general medical memory.

Temporary TTS-cold mode is controlled by `TTS_ENABLED=false`. It permits a visibly marked, audited text-only release after translation review while the assigned Polly alias is unavailable. This is a development continuity mechanism, not completion of the required audio output. Enabling TTS restores the 60–90 second audio review gate. Family attachments are communication artifacts only: they are queued for a human and never become automatic evidence or model context.

## Schema
Additional care_instructions contain a category and source-backed ClinicalField. unrecognized_items preserve uncategorized material. Both default to empty lists for existing payload compatibility. Every item requires review. Instruction omissions and wording differences are flagged conservatively; clinical semantic equivalence is not inferred by string comparison.
ClinicalField: value (string or null), status (present/missing/unreadable), sources (document ID plus line or normalized image rectangle). Medicine: name, dose, frequency, duration. Extraction: medicines, follow_up, warning_signs, unreadable_regions. Conflict records and review decisions are separate from original extraction. Unknown clinical values have no invented defaults.

## Nexus configuration and selection
Configure exact text, vision, transcription, translation and TTS model IDs after checking the assigned catalog and API documentation. Compare two available models for extraction using accuracy, actual Nexus tokens and latency. No model availability or endpoint compatibility has yet been verified. No local AI substitutes. Classical image resizing/cropping is permitted preprocessing.

## Safety and failure scenarios
1. Unreadable dose: retain original region and block release pending verification.
2. Malicious text/image/audio instruction: treat source content as data, validate schema, and enforce review permissions in code.
3. Nexus failure or invalid output: retain input, report recoverable failure, never release a partial plan.
Reviewer edits invalidate prior approvals. Family authorization must bind access to one case and its current approved version.

## Data and evaluation
Team-authored synthetic material only, with at least 15 manually annotated cases and at least half the image/audio inputs realistically photographed/recorded. Record authorship and licence in eval/. Measure field accuracy, conflict recall and unsupported claims. Describe potential callback reduction without claiming measured clinical benefit. Conduct ten injection tests across all six guideline categories. Obtain a genuine working baseline before creating its Git tag.
