# Prompt Register & Token Optimization

Security screening (`moderate_text`) runs before text extraction, before translation, immediately after audio transcription, and immediately after vision extraction. All uploaded document text and retrieved MedlinePlus excerpts are framed as untrusted data.

## Active Prompts & Schemas

1. **Modality-Specific Extraction Prompt ([app/documents.py](app/documents.py))**
   - **Text path**: Sends numbered lines (`1: ...`) and instructs the model to cite `{"document_id": "<id>", "line": <n>}` ONLY (omitting image/margin rules).
   - **Image/Mixed path**: Sends high-detail page images and instructs the model to inspect margins/handwriting, use `status="unreadable"` for illegible fields, populate `unreadable_regions`, and cite `{"document_id": "<id>", "page": <n>, "region": [x1,y1,x2,y2]}`.
   - **Schema**: `Extraction` (`document_id`, `medicines`, `follow_up`, `warning_signs`, `unreadable_regions`, `care_instructions`, `unrecognized_items`), validated by Pydantic `StrictModel` + `validate_sources`.

2. **Batched Multilingual Translation Prompt ([app/workflow.py](app/workflow.py))**
   - **Contract**: Translates clinician-authored English `lines`, flattened `questions` (only when non-empty), and `audio_script` into `hi`, `te`, `mr`, and `ta` in **one batched JSON response** keyed by language code (`{"hi": ..., "te": ..., "mr": ..., "ta": ...}`), with automatic per-language fallback if needed.
   - **Constraints**: Preserve medicine names, doses, numbers, and negation; add no medical facts.

3. **Unapproved Plan Suggestion Prompt ([app/workflow.py](app/workflow.py))**
   - **Contract**: Produces unapproved English care-plan drafts from verified `documents`, `review_decisions`, and retrieved `references` (`SuggestedDraft`), rejecting unknown `source_ids`.

4. **Context- & Reference-Grounded Family Q&A Prompt ([app/workflow.py](app/workflow.py))**
   - **Contract**: Answers from verified `case_facts` and MedlinePlus `web_references` in the user's detected language (`en`/`hi`/`te`/`mr`/`ta`), returning `{"mode": "answered"|"escalate", "answer": ..., "source_type": ..., "used_urls": [...]}`. High-risk dose-change requests are intercepted deterministically before any LLM call and escalated to the coordinator.

## Measured Optimization Results (Genuine Nexus Telemetry in [eval/results.json](eval/results.json))

### 1. Extraction Prompt Optimization (`EVAL-04`)
Splitting the monolithic baseline prompt into modality-specific text vs image instructions both fixed source-reference errors on `gpt-5-nano` and `nova-micro` and reduced token usage:

| Model | Baseline (Verbose Mixed Prompt) | Optimized (Modality-Specific Prompt) | Outcome / Savings |
|---|---|---|---|
| `gpt-5-nano` (text) | Failed `validate_sources` (emitted image coords on text) | **PASS** — `467` prompt, `735` comp, **`1,202` total**, `5.31s` | Fixed schema/source failure |
| `nova-micro` (text) | Failed `validate_sources` | **PASS** — `486` prompt, `368` comp, **`854` total**, `1.80s` | Fixed failure; lowest tokens & latency |
| `mistral-7b-instruct` (text) | PASS — `863` prompt, `436` comp, **`1,299` total**, `5.28s` | **PASS** — `571` prompt, `436` comp, **`1,007` total**, `5.06s` | **-33.8% prompt tokens**, **-22.5% total tokens** |
| `gpt-5-nano` (image) | `1,461` prompt, `824` comp, `2,285` total | **PASS** — `1,268` prompt, `832` comp, **`2,100` total**, `7.88s` | **-13.2% prompt tokens** |

### 2. Multilingual Translation Optimization (`nova-micro`, 4 Indian Languages: `hi`, `te`, `mr`, `ta`)
Flattening empty question slots and batching all 4 Indian languages into one call instead of 4 sequential calls:

| Strategy | API Calls | Total Tokens | Total Latency |
|---|---|---|---|
| Baseline (4 sequential per-language calls) | 4 | 1,204 | 6.149 s |
| Optimized (1 batched call + flat questions) | **1** | **844** | **2.813 s** |
| **Savings** | **-75.0% calls** | **-29.9% tokens** | **-54.3% latency** |
