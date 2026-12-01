# AI development record

Security milestone: added application controls and tests for encryption, moderation, roles, rate limits, secure headers, metrics and retention. AI assistance initially caused the live Nexus smoke-test file (`test_nexus_models.py`) to be collected by pytest because its functions used the `test_` prefix. This attempted live network calls and exposed request diagnostics in the local test output. Corrected it by marking the module as an opt-in smoke test (`__test__ = False`); offline pytest no longer calls Nexus. This is an example of why test isolation and secret-safe error handling must be reviewed rather than assumed.

Document/family milestone: implemented Nexus adapters with configurable paths, upload processing, coordinator corrections, translated-plan and audio approval, family tokens and question handling. Network verification failed at DNS resolution, and PDF dependency installation failed for the same environmental reason. Tests use mocked service responses and must not be represented as live Nexus success. Fixed an implementation issue where strict tuple-based image regions could reject JSON array input by using a length-validated list. Also corrected an attempted file replacement patch that was rejected before applying.

12 November 2026: ChatGPT/Codex assisted architecture discussion and authored the initial Python backend, strict schemas, comparison logic, tests and documentation. The user required separate missing/unreadable flags, human review of illegible material, coordinator escalation for unsupported questions, and Pydantic validation.

Corrections identified during design:
1. Initial architecture did not explicitly retain regions that failed extraction entirely. Added standalone unreadable_regions.
2. Initial fallback risked ending at an instruction to ask a clinician. Added a planned tracked question queue with approved response delivery.
3. Generic clinical defaults could invent treatment details. Required explicit null/status for unknown fields.

These are design corrections, not fabricated runtime failures. Development token/cost telemetry is not available in this workspace. Record actual model usage, future errors and their fixes as implementation proceeds. No Nexus token evidence exists yet. Relevant conversation export/link can be added by the team; no URL has been invented.
