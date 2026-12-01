# ClinicHelper security and privacy

## Data boundary
ClinicHelper is an academic prototype for synthetic records. Real patient records, direct identifiers and credentials are prohibited. The intake form requires explicit confirmation before accepting a case. The application sends document content, audio, approved plan text and translation requests only to the configured Nexus gateway. It does not call model providers directly.

## Implemented controls

| Layer | Control | Practical effect |
|---|---|---|
| Credentials | `.env` is ignored; Nexus calls occur on the backend | Browser code never receives the Nexus key |
| Roles | Server-side role tokens plus signed HttpOnly coordinator sessions | The browser never stores or sends the long coordinator token; auditors remain read-only |
| Coordinator login | Separate configured name/password exchanged for an eight-hour SameSite session | A short human credential can be used without exposing API/bearer secrets to JavaScript |
| Family access | Hashed per-release code exchanged for a signed, case-bound HttpOnly session | The database does not contain the reusable code and the page does not keep it in local/session storage |
| Stored clinical data | Fernet encryption for case payloads and audit details | SQLite contents do not reveal document text, images, audio or decisions when configured |
| Transport | Production can require HTTPS; Nexus URL must use HTTPS | Rejects plaintext application/model traffic |
| Input screening | Deterministic credential, PII and prompt-injection rules | Blocks high-confidence unsafe text before text/translation calls and logs only hash/rule/length |
| Document isolation | Uploaded content is declared untrusted; strict schema/source validation | Document instructions cannot grant permissions or release a plan |
| Authorization | Human decisions, translation review, audio review and version checks | Model output cannot approve consequential content |
| Browser | CSP, no-store, anti-framing, MIME, referrer and permissions headers | Reduces XSS, clickjacking, caching and browser capability exposure |
| Abuse | Per-identity in-memory rate limits | Reduces brute force and accidental request floods on one process |
| Privacy | Case deletion and retention purge commands | Supports data minimization and controlled disposal |
| Observability | Aggregate component outcome/latency metrics | Measures reliability without storing prompts or clinical content |

## Required configuration

Generate secrets locally and place them in `.env`; never commit or screenshot them.

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Use separate generated values for `COORDINATOR_TOKEN`, `AUDITOR_TOKEN` and `SESSION_SECRET`. Configure a separate `COORDINATOR_USERNAME` and a unique `COORDINATOR_PASSWORD` of at least 12 characters; this password is what the nurse enters on `/login`. Use the Fernet output for `DATABASE_ENCRYPTION_KEY`. For deployment set `APP_ENV=production`, `FORCE_HTTPS=true`, the public hostname in `ALLOWED_HOSTS`, and `TRUST_PROXY=true` only behind a trusted proxy that overwrites forwarding headers.

Existing plaintext development rows require:

```powershell
python -m app.maintenance encrypt-existing
```

Back up the database and encryption key separately before migration. Losing the key makes encrypted cases unrecoverable. Do not copy the key into the database or repository.

## Moderation behavior and limits

Rejected input logs contain the context, matched rule names, content hash and character count. They do not contain the rejected text. Matching covers explicit prompt overrides, prompt-extraction requests, common credential patterns, email, Indian phone, Aadhaar and PAN formats. It is deliberately narrow and can have false positives or miss obfuscated attacks.

Text summaries are screened before extraction. Plan content is screened before translation. Audio must first be transcribed by Nexus, then the transcript is screened before storage or later use. Image content cannot be screened before the vision/OCR model reads it without another OCR model. Images receive file/decompression checks first, are framed as untrusted data in the extraction prompt, pass a strict schema, receive source-range validation, and have extracted text screened immediately afterward. Ten documented prompt-injection evaluations across the required six categories remain necessary.

## Known limits before deployment

- The current name/password is one shared coordinator identity. It improves browser secret handling but does not provide individual account lifecycle, revocation or MFA. Use an identity provider before real deployment.
- Signed sessions expire after eight hours but have no server-side revocation list. Password/secret rotation invalidates all sessions.
- Family document attachments are encrypted and never model-processed, but antivirus or content-disarm scanning is not implemented.
- The rate limiter is per process. Multiple workers require a shared Redis or gateway limit.
- SQLite is suitable for a demonstration. A managed encrypted PostgreSQL service with backups, least-privilege database roles and tested restoration is required for production use.
- Fernet protects application payloads. File-system encryption and encrypted backups are still required.
- CSP is intentionally strict, but dependency and browser security scanning are not automated yet.
- Antivirus or content-disarm scanning is not implemented for uploads.
- No legal or regulatory compliance certification is claimed.
