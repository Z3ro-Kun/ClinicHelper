# Operations, integrations and maintenance

## Integration register

| Integration | Endpoint/contract | Authentication | Data | Failure behavior | Owner |
|---|---|---|---|---|---|
| Nexus chat/vision/translation | `NEXUS_BASE_URL` + `NEXUS_CHAT_PATH` | Backend bearer key | Synthetic document/approved plan content | Timeout/HTTP/schema failure stops workflow; no fallback provider | Project team / Nexus administrator |
| Nexus transcription | `NEXUS_TRANSCRIPTION_PATH`, multipart audio | Backend bearer key | Synthetic spoken question | Failure requests another recording | Project team / Nexus administrator |
| Nexus TTS | `NEXUS_TTS_PATH`, WAV expected | Backend bearer key | Approved translated script | Invalid audio or duration blocks release | Project team / Nexus administrator |
| SQLite demonstration DB | Local configured path | OS/application access | Encrypted case and audit payloads | Transaction rollback; fail closed on missing/wrong key | Project team |
| Browser frontend | Same-origin FastAPI API | Coordinator/auditor/family bearer token | Role-scoped views | Unauthorized requests rejected | Project team |

No webhook, Google Sheet, vector index or external enrichment integration is currently needed. Adding unused connections would expand the attack surface.

## Deployment checklist

1. Install pinned requirements and run `python -m pytest -q`.
2. Generate distinct role tokens and a Fernet database key; store them in the hosting secret manager.
3. Set production mode, HTTPS enforcement and the exact allowed host. Terminate TLS at a trusted proxy or platform.
4. Use a managed encrypted database for a real deployment. Give the application only required CRUD permissions and reporting jobs read-only aggregate access.
5. Run the 15-case evaluation, 10 injection tests and live Nexus smoke test. Preserve genuine screenshots and usage evidence.
6. Configure encrypted backups and perform a restoration test before launch.
7. Size concurrency from measured Nexus latency and expected peak demonstrations. Use bounded workers and platform autoscaling; do not guess a capacity claim.

## Monitoring and alert thresholds

`GET /operations/metrics` returns aggregate counts and average latency to coordinator/auditor roles. It contains no prompts or patient text. Monitor Nexus success/error outcomes, latency, correction rate from audit events, pending questions and family ratings. Suggested initial alerts: any sustained authentication/provider failure, 5xx rate above 5% for five minutes, p95 model latency above the demonstrated timeout budget, or a material drop in field accuracy/conflict recall on the fixed evaluation set.

Metrics are local in SQLite and do not send alerts themselves. Deployment must connect aggregate metrics to the chosen platform monitor. Maintain a named responder and record each incident, impact, cause and corrective action.

## Runbooks

**Nexus 401:** confirm the Nexus project/provider credential with the administrator; rotate the upstream credential without changing browser code. **Nexus 402:** replenish the provider/project credits. **Nexus 429:** pause/retry later and check limits; do not bypass Nexus. **Invalid structured output:** keep the case unreleased, retry once manually, then record the failure in evaluation evidence. **Encryption-key failure:** stop writes, restore the correct key from the secret manager; do not initialize a new key over existing data.

Rotate Nexus and role credentials after suspected exposure and on the institution's defined schedule. Update the secret manager, restart instances, verify health and revoke the old credential. Encryption-key rotation requires a backed-up, tested data migration and is not automated by this prototype.

## Retention and review

Run `python -m app.maintenance purge-expired --days 30` according to the approved retention policy. The command deletes expired case rows and their case audit records. A case-specific API deletion also exists with explicit confirmation and revision checking. Retain only aggregate nonclinical metrics needed for evaluation.

Review permissions, secrets, backups, retention, dependencies, Nexus routes, prompt-injection results and model evaluation at least quarterly and before every public deployment. Record the reviewer, findings, remediation owner and completion date.

## Cost strategy

The application already avoids generative follow-up answers and reuses only exact coordinator-approved case-specific answers. It stores Nexus usage when supplied. Semantic caching across cases is intentionally excluded: approximate similarity could expose one family's information or reuse an instruction in the wrong clinical context. Safe future optimization includes hashing unchanged document versions, caching only within the same encrypted case/revision and invalidating the cache after any correction.
