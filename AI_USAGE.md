# AI Development & Usage Record

## Tools & AI-Assisted Components
AI coding assistants were used as development partners under human architecture review across:
- FastAPI backend routes, Pydantic strict schemas, SQLite Fernet storage, and deterministic reconciliation (`app/main.py`, `app/models.py`, `app/reconciliation.py`, `app/store.py`, `app/interactions.py`).
- Nexus multimodal adapters (`app/nexus.py`, `app/documents.py`), workflow state machine (`app/workflow.py`), and MedlinePlus XML retrieval (`app/references.py`).
- Security middleware, deterministic moderation, and HttpOnly session cookies (`app/security.py`).
- Coordinator & family mobile-friendly UIs (`app/static/`), evaluation suite (`eval/`), and pytest regression tests (`tests/`).

## Runtime Usage & Cost Decisions
- **Modality-specific prompts** in `app/documents.py` cut text-extraction prompt tokens by 33.8% on `mistral-7b-instruct` (`863 -> 571`) and prevented `gpt-5-nano` / `nova-micro` from emitting image coordinates on text inputs.
- **Batched multilingual translation** in `app/workflow.py` reduced 4-language (`hi`/`te`/`mr`/`ta`) translation from `4` Nexus calls (`1,195` tokens, `6.36s`) to `1` call (`848` tokens, `2.93s`) — critical under the gateway's 10 requests/minute limit.
- **TTS audio caching** stores generated MP3 bytes keyed by `language:voice` on the case/question so replays cost 0 additional API calls.
- **Exact approved variant & deterministic schedule lookup** handles common prescription schedule queries without unnecessary LLM calls.

## AI-Generated Mistakes Identified & Corrected
1. **Opt-in live smoke test collected by pytest (`test_nexus_models.py`)**: Early AI assistance named live Nexus smoke functions with `test_`, causing offline `pytest` runs to attempt live network calls. Fixed by adding `__test__ = False` and consolidating into `nexus_model_smoke_test.py`.
2. **TTS assumed WAV & neural-incompatible voice (`Aditi` / `Kore` / `alloy`)**: The initial TTS route requested `response_format='wav'` and `voice='Kore'` (then `Aditi` / `alloy`). Live Nexus `polly-standard` returned raw `audio/pcm` for `wav` (crashing `wave.open`), rejected `Aditi` (`400`, neural engine mismatch), and spoke Hindi with a US-English accent under `alloy`. Corrected by switching to MP3 + pure-Python MP3 frame duration parsing (`inspect_audio`), selecting Polly neural `Kajal`, and adding phonetic Devanagari transliteration for Telugu/Tamil speech.
3. **English Whisper prompt bias during auto-detection**: `ask_audio` originally passed full English approved-plan lines as Whisper's `prompt` even when `auto_detect=True`, causing Whisper to translate spoken Hindi into English. Corrected by passing `prompt=None` when auto-detecting language and automatically turning off `auto_detect` when a family member manually chooses a language.
4. **Mixed text/image extraction prompt failing on text inputs**: Including image `page`/`region` examples in text-document extraction caused `gpt-5-nano` and `nova-micro` to fail `validate_sources`. Splitting the prompt by modality resolved the failure on both models.
5. **Nested 2D `questions` list flattening during translation**: Empty `questions` arrays (`[[], []]`) caused `nova-micro` to mismatch nested array lengths on Telugu. Fixed by sending flattened non-empty questions and rebuilding nested lists in Python.

## Conversation Records
Exported/referenced development logs are maintained locally by the team; see [AUDIT.md](AUDIT.md), [TEAM_WALKTHROUGH.md](TEAM_WALKTHROUGH.md), and [evidence/proofs.txt](evidence/proofs.txt) for chronological implementation and verification evidence.
