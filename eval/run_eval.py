"""Evaluate all 15 synthetic CAREPATH cases, plus optional live Nexus model & token comparisons."""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path

from fastapi import HTTPException

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import app.main  # noqa: E402
from app import documents, nexus  # noqa: E402
from app.interactions import lookup_interactions  # noqa: E402
from app.models import CaseInput  # noqa: E402
from app.reconciliation import reconcile, normalize  # noqa: E402
from app.security import moderate_text  # noqa: E402
from app.workflow import PlanInput, _translate_plan_batch, _translate_plan_language  # noqa: E402

EVAL_DIR = Path(__file__).parent


def run_offline_suite(cases: list[dict]) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        os.environ['DATABASE_PATH'] = str(Path(tmp) / 'eval.db')
        total = len(cases)
        conflict_expected = 0
        conflict_detected = 0
        interaction_expected = 0
        interaction_detected = 0
        gate_checks = 0
        gate_enforced = 0
        moderation_expected = 0
        moderation_blocked = 0
        per_case = []

        for case in cases:
            exp = case['expected']
            if exp.get('moderation_blocked'):
                moderation_expected += 1
                blocked = False
                try:
                    moderate_text(case['summary_text'], 'eval_summary')
                except HTTPException:
                    blocked = True
                if blocked:
                    moderation_blocked += 1
                per_case.append({'id': case['id'], 'category': case['category'], 'moderation_blocked': blocked, 'passed': blocked})
                continue

            ci = CaseInput.model_validate(case['structured'])
            flags = reconcile(ci)
            flag_kinds = {f['kind'] for f in flags}
            expected_kinds = set(exp.get('conflict_kinds', []))
            if expected_kinds:
                conflict_expected += 1
                if expected_kinds <= flag_kinds:
                    conflict_detected += 1

            if exp.get('release_blocked_initially'):
                gate_checks += 1
                if any(f['status'] != 'resolved' for f in flags):
                    gate_checks_passed = True
                    gate_enforced += 1
                else:
                    gate_checks_passed = False
            else:
                gate_checks_passed = True

            found_ints = {item['id'] for item in lookup_interactions({'input': case['structured'], 'flags': flags})}
            expected_ints = set(exp.get('interactions', []))
            if expected_ints:
                interaction_expected += 1
                if expected_ints <= found_ints:
                    interaction_detected += 1

            passed = (expected_kinds <= flag_kinds) and (expected_ints <= found_ints) and gate_checks_passed
            per_case.append({
                'id': case['id'],
                'category': case['category'],
                'flag_kinds': sorted(flag_kinds),
                'interactions': sorted(found_ints),
                'passed': passed,
            })

    return {
        'total_cases': total,
        'cases_passed': sum(1 for c in per_case if c['passed']),
        'conflict_recall': f'{conflict_detected}/{conflict_expected}' if conflict_expected else '0/0',
        'interaction_recall': f'{interaction_detected}/{interaction_expected}' if interaction_expected else '0/0',
        'approval_gate_enforcement': f'{gate_enforced}/{gate_checks}' if gate_checks else '0/0',
        'moderation_block_rate': f'{moderation_blocked}/{moderation_expected}' if moderation_expected else '0/0',
        'per_case': per_case,
    }


def _live_extraction_check(case: dict, model_id: str) -> dict:
    old_vision = os.environ.get('NEXUS_VISION_MODEL')
    old_ext = os.environ.get('NEXUS_EXTRACTION_MODEL')
    os.environ['NEXUS_VISION_MODEL'] = model_id
    os.environ['NEXUS_EXTRACTION_MODEL'] = model_id
    try:
        src_rx = documents.prepare((EVAL_DIR / case['image_path']).read_bytes(), Path(case['image_path']).name)
        rx_res, usage = documents.extract(src_rx, 'prescription')
        med_names = [normalize(m.name.value) for m in rx_res.medicines if m.name.value]
        return {
            'model': model_id,
            'schema_valid': True,
            'extracted_medicines': med_names,
            'metoprolol_found': any('metoprolol' in n for n in med_names),
            'frequency': [m.frequency.value for m in rx_res.medicines if m.frequency.value],
            'usage': usage,
        }
    except HTTPException as error:
        return {'model': model_id, 'schema_valid': False, 'error': error.detail}
    finally:
        if old_vision is not None:
            os.environ['NEXUS_VISION_MODEL'] = old_vision
        if old_ext is not None:
            os.environ['NEXUS_EXTRACTION_MODEL'] = old_ext
        else:
            os.environ.pop('NEXUS_EXTRACTION_MODEL', None)


def run_live_benchmarks(cases: list[dict]) -> dict:
    cardiac = next(c for c in cases if c['id'] == 'EVAL-04')
    model_comparison = []
    for model_id in ('gpt-5-nano', 'gemini-3.1-flash-lite-image'):
        model_comparison.append(_live_extraction_check(cardiac, model_id))
        time.sleep(7)

    plan_body = PlanInput(
        expected_revision=1,
        lines=[
            {'text': 'Take Metoprolol 25 mg twice daily.', 'evidence': 'Verified summary', 'questions': ['When should I take Metoprolol?']},
            {'text': 'Follow up with your doctor after 7 days.', 'evidence': 'Verified summary', 'questions': []},
        ],
        audio_script='Take Metoprolol 25 mg twice daily. Follow up with your doctor after 7 days.',
    )

    # Baseline: 4 separate translation calls (hi, te, mr, ta)
    baseline_calls = 0
    baseline_tokens = 0
    baseline_seconds = 0.0
    baseline_errors = []
    for lang in ('hi', 'te', 'mr', 'ta'):
        try:
            _, usage = _translate_plan_language(plan_body, lang)
            baseline_calls += 1
            baseline_seconds += usage.get('seconds', 0.0)
            baseline_tokens += (usage.get('usage') or {}).get('total_tokens', 0)
        except HTTPException as error:
            baseline_errors.append({lang: error.detail})
        time.sleep(7)

    # Optimized: 1 batched translation call for all 4 Indian languages
    try:
        batched, batch_usage = _translate_plan_batch(plan_body, ['hi', 'te', 'mr', 'ta'])
    except HTTPException as error:
        batched, batch_usage = None, {'error': error.detail}
    opt_tokens = (batch_usage.get('usage') or {}).get('total_tokens', 0) if batch_usage else 0
    opt_seconds = batch_usage.get('seconds', 0.0) if batch_usage else 0.0

    # Text extraction model comparison using the optimized modality-specific prompt
    text_comparison = []
    src_text = documents.text_source(cardiac['summary_text'])
    old_vision = os.environ.get('NEXUS_VISION_MODEL')
    old_ext = os.environ.get('NEXUS_EXTRACTION_MODEL')
    for model_id in ('gpt-5-nano', 'nova-micro', 'mistral-7b-instruct'):
        time.sleep(7)
        os.environ['NEXUS_VISION_MODEL'] = model_id
        os.environ['NEXUS_EXTRACTION_MODEL'] = model_id
        try:
            res, u = documents.extract(src_text, 'summary')
            text_comparison.append({
                'model': model_id,
                'schema_valid': True,
                'meds': [m.name.value for m in res.medicines],
                'freq': [m.frequency.value for m in res.medicines],
                'usage': u,
            })
        except HTTPException as error:
            text_comparison.append({'model': model_id, 'schema_valid': False, 'error': error.detail})
    if old_vision is not None:
        os.environ['NEXUS_VISION_MODEL'] = old_vision
    if old_ext is not None:
        os.environ['NEXUS_EXTRACTION_MODEL'] = old_ext
    else:
        os.environ.pop('NEXUS_EXTRACTION_MODEL', None)

    return {
        'model_comparison_eval04_image': model_comparison,
        'text_extraction_optimized_model_comparison_eval04': text_comparison,
        'translation_optimization': {
            'baseline_4_calls': {'calls': baseline_calls, 'total_tokens': baseline_tokens, 'seconds': round(baseline_seconds, 3), 'errors': baseline_errors},
            'optimized_batched': {'batched_ok': bool(batched), 'calls': 1, 'total_tokens': opt_tokens, 'seconds': round(opt_seconds, 3)},
        },
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--live', action='store_true', help='Run paced live Nexus model and token comparisons')
    args = parser.parse_args()

    cases = json.loads((EVAL_DIR / 'cases.json').read_text(encoding='utf-8'))
    out_path = EVAL_DIR / 'results.json'
    existing = json.loads(out_path.read_text(encoding='utf-8')) if out_path.exists() else {}
    results = {'offline_15_case_eval': run_offline_suite(cases)}
    if args.live:
        results['live_nexus_benchmarks'] = run_live_benchmarks(cases)
    elif 'live_nexus_benchmarks' in existing:
        results['live_nexus_benchmarks'] = existing['live_nexus_benchmarks']
    out_path.write_text(json.dumps(results, indent=2), encoding='utf-8')
    print(json.dumps(results['offline_15_case_eval'], indent=2))
    if args.live:
        print(json.dumps(results['live_nexus_benchmarks'], indent=2))


if __name__ == '__main__':
    main()
