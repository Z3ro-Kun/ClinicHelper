"""Deterministic medication interaction reference lookup and daily timetable builder.

All lookups are rule-based against the supplied 25-row reference table; no AI memory is used.
"""
import re
from app.reconciliation import normalize

# 25-row reference table of common discharge medication interactions & food/precaution notes.
INTERACTION_TABLE: tuple[dict, ...] = (
    {'id': 'INT-01', 'a': 'metoprolol', 'b': 'verapamil', 'severity': 'high', 'note': 'Combined beta-blocker and non-DHP calcium channel blocker may cause slow heart rate or low blood pressure.'},
    {'id': 'INT-02', 'a': 'metoprolol', 'b': 'diltiazem', 'severity': 'high', 'note': 'Additive AV-nodal slowing and hypotension risk; verify heart-rate monitoring parameters.'},
    {'id': 'INT-03', 'a': 'metoprolol', 'b': 'amlodipine', 'severity': 'moderate', 'note': 'Additive blood-pressure lowering effect; monitor for dizziness on standing.'},
    {'id': 'INT-04', 'a': 'atenolol', 'b': 'verapamil', 'severity': 'high', 'note': 'Risk of severe bradycardia and heart block; confirm cardiology clearance.'},
    {'id': 'INT-05', 'a': 'warfarin', 'b': 'aspirin', 'severity': 'high', 'note': 'Increased bleeding risk when anticoagulant is combined with antiplatelet therapy.'},
    {'id': 'INT-06', 'a': 'warfarin', 'b': 'ibuprofen', 'severity': 'high', 'note': 'NSAIDs significantly raise gastrointestinal and systemic bleeding risk with warfarin.'},
    {'id': 'INT-07', 'a': 'warfarin', 'b': 'paracetamol', 'severity': 'moderate', 'note': 'Repeated high-dose paracetamol can increase INR; confirm safe maximum daily dose.'},
    {'id': 'INT-08', 'a': 'warfarin', 'b': 'atorvastatin', 'severity': 'moderate', 'note': 'May modestly alter INR; verify scheduled coagulation follow-up.'},
    {'id': 'INT-09', 'a': 'clopidogrel', 'b': 'omeprazole', 'severity': 'high', 'note': 'Omeprazole can reduce clopidogrel activation; clinicians often prefer pantoprazole if a PPI is needed.'},
    {'id': 'INT-10', 'a': 'clopidogrel', 'b': 'aspirin', 'severity': 'moderate', 'note': 'Dual antiplatelet therapy increases bleeding risk; confirm intended duration.'},
    {'id': 'INT-11', 'a': 'aspirin', 'b': 'ibuprofen', 'severity': 'high', 'note': 'Ibuprofen can blunt aspirin antiplatelet effect and raise GI bleeding risk.'},
    {'id': 'INT-12', 'a': 'lisinopril', 'b': 'ibuprofen', 'severity': 'high', 'note': 'ACE inhibitor plus NSAID increases risk of kidney injury and reduced blood-pressure control.'},
    {'id': 'INT-13', 'a': 'lisinopril', 'b': 'spironolactone', 'severity': 'high', 'note': 'Combined RAAS blockade raises risk of high potassium (hyperkalemia); verify lab follow-up.'},
    {'id': 'INT-14', 'a': 'losartan', 'b': 'spironolactone', 'severity': 'high', 'note': 'Risk of elevated serum potassium; confirm potassium monitoring.'},
    {'id': 'INT-15', 'a': 'losartan', 'b': 'ibuprofen', 'severity': 'high', 'note': 'ARB plus NSAID may impair kidney function and raise blood pressure.'},
    {'id': 'INT-16', 'a': 'furosemide', 'b': 'digoxin', 'severity': 'high', 'note': 'Loop-diuretic potassium loss increases risk of digoxin toxicity.'},
    {'id': 'INT-17', 'a': 'furosemide', 'b': 'lisinopril', 'severity': 'moderate', 'note': 'First-dose hypotension or kidney/electrolyte shifts possible; monitor blood pressure.'},
    {'id': 'INT-18', 'a': 'atorvastatin', 'b': 'clarithromycin', 'severity': 'high', 'note': 'CYP3A4 inhibition increases statin levels and muscle-toxicity risk.'},
    {'id': 'INT-19', 'a': 'simvastatin', 'b': 'amlodipine', 'severity': 'moderate', 'note': 'Amlodipine raises simvastatin exposure; verify dose limits (typically <=20 mg/day).'},
    {'id': 'INT-20', 'a': 'metformin', 'b': 'furosemide', 'severity': 'moderate', 'note': 'Monitor kidney function and hydration status closely.'},
    {'id': 'INT-21', 'a': 'glimepiride', 'b': 'metformin', 'severity': 'moderate', 'note': 'Additive blood-sugar lowering; review hypoglycemia warning signs and meal timing.'},
    {'id': 'INT-22', 'a': 'ciprofloxacin', 'b': 'calcium', 'severity': 'moderate', 'note': 'Calcium/antacids block ciprofloxacin absorption; separate doses by at least 2–4 hours.'},
    {'id': 'INT-23', 'a': 'azithromycin', 'b': 'amiodarone', 'severity': 'high', 'note': 'Additive QT-prolongation arrhythmia risk; confirm prescriber review.'},
    {'id': 'INT-24', 'a': 'paracetamol', 'b': 'diclofenac', 'severity': 'moderate', 'note': 'Verify combined analgesic plan and avoid exceeding maximum daily acetaminophen limits.'},
    {'id': 'INT-25', 'a': 'pantoprazole', 'b': 'iron', 'severity': 'low', 'note': 'Reduced stomach acid may slightly reduce oral iron absorption; separate timing if advised.'},
)

_ALIASES = {
    'acetaminophen': 'paracetamol',
    'crocin': 'paracetamol',
    'dolo': 'paracetamol',
    'ecosprin': 'aspirin',
    'lasix': 'furosemide',
    'brufen': 'ibuprofen',
}


def _canonical_drug(name: str) -> str:
    tokens = re.findall(r'[a-z]+', normalize(name))
    for tok in tokens:
        if tok in _ALIASES:
            return _ALIASES[tok]
    return tokens[0] if tokens else ''


def lookup_interactions(case: dict) -> list[dict]:
    """Check verified/extracted medicine names against the 25-row reference table."""
    names = []
    seen = set()
    for doc_key in ('summary', 'prescription'):
        doc = case.get('input', {}).get(doc_key, {})
        for med in doc.get('medicines', []):
            raw_name = (med.get('name') or {}).get('value')
            if not raw_name:
                continue
            canon = _canonical_drug(raw_name)
            if canon and canon not in seen:
                seen.add(canon)
                names.append((canon, raw_name))
    for flag in case.get('flags', []):
        dec = flag.get('decision') or {}
        if flag.get('status') == 'resolved' and dec.get('action') == 'verified_value' and dec.get('value'):
            if 'medicines' in flag.get('path', '') and (flag['path'].endswith('.name') or flag['path'].count('.') == 1):
                canon = _canonical_drug(dec['value'])
                if canon and canon not in seen:
                    seen.add(canon)
                    names.append((canon, dec['value']))
    found = []
    canon_set = {c for c, _ in names}
    display_by_canon = dict(names)
    for row in INTERACTION_TABLE:
        if row['a'] in canon_set and row['b'] in canon_set:
            found.append({
                'id': row['id'],
                'medicines': [display_by_canon[row['a']], display_by_canon[row['b']]],
                'severity': row['severity'],
                'note': row['note'],
                'source': 'ClinicHelper 25-row reference table',
            })
    return found


_TIMETABLE_LABELS = {
    'en': {'morning': 'Morning', 'afternoon': 'Afternoon', 'evening': 'Evening', 'night': 'Night', 'as_directed': 'As directed', 'after_meals': 'After meals', 'before_meals': 'Before meals'},
    'hi': {'morning': 'सुबह', 'afternoon': 'दोपहर', 'evening': 'शाम', 'night': 'रात', 'as_directed': 'निर्देशानुसार', 'after_meals': 'भोजन के बाद', 'before_meals': 'भोजन से पहले'},
    'te': {'morning': 'ఉదయం', 'afternoon': 'మధ్యాహ్నం', 'evening': 'సాయంత్రం', 'night': 'రాత్రి', 'as_directed': 'సూచించిన విధంగా', 'after_meals': 'భోజనం తర్వాత', 'before_meals': 'భోజనానికి ముందు'},
    'mr': {'morning': 'सकाळ', 'afternoon': 'दुपार', 'evening': 'संध्याकाळ', 'night': 'रात्र', 'as_directed': 'सूचनेनुसार', 'after_meals': 'जेवणानंतर', 'before_meals': 'जेवणापूर्वी'},
    'ta': {'morning': 'காலை', 'afternoon': 'மதியம்', 'evening': 'மாலை', 'night': 'இரவு', 'as_directed': 'அறிவுறுத்தலின்படி', 'after_meals': 'உணவுக்குப் பின்', 'before_meals': 'உணவுக்கு முன்'},
}


def build_timetable(case: dict, language: str = 'en') -> list[dict]:
    """Build a deterministic daily medicine timetable from verified case medicines."""
    labels = _TIMETABLE_LABELS.get(language, _TIMETABLE_LABELS['en'])
    decisions = {f['path']: f['decision'] for f in case.get('flags', []) if f.get('status') == 'resolved' and f.get('decision')}
    rows = []
    seen = set()
    for doc_key in ('prescription', 'summary'):
        doc = case.get('input', {}).get(doc_key, {})
        for med in doc.get('medicines', []):
            name = (med.get('name') or {}).get('value')
            if not name:
                continue
            key = normalize(name)
            if key in seen:
                continue
            seen.add(key)
            dose = (med.get('dose') or {}).get('value') or ''
            freq = (med.get('frequency') or {}).get('value') or ''
            dur = (med.get('duration') or {}).get('value') or ''
            for attr, cur in (('dose', dose), ('frequency', freq), ('duration', dur)):
                dec = decisions.get(f'medicines.{key}.{attr}')
                if dec and dec.get('action') == 'verified_value' and dec.get('value'):
                    if attr == 'dose':
                        dose = dec['value']
                    elif attr == 'frequency':
                        freq = dec['value']
                    else:
                        dur = dec['value']
            low = normalize(freq)
            slots = []
            if any(k in low for k in ('twice', 'bd', 'bid', 'two times', 'morning and night', 'morning & night', '1-0-1')):
                slots = [labels['morning'], labels['night']]
            elif any(k in low for k in ('thrice', 'three times', 'tid', 'tds', '1-1-1', '8 hour')):
                slots = [labels['morning'], labels['afternoon'], labels['night']]
            elif any(k in low for k in ('four times', 'qid', '6 hour', '1-1-1-1')):
                slots = [labels['morning'], labels['afternoon'], labels['evening'], labels['night']]
            elif any(k in low for k in ('night', 'bedtime', 'hs', '0-0-1', 'evening')):
                slots = [labels['night']]
            elif any(k in low for k in ('once', 'od', 'daily', 'morning', '1-0-0')):
                slots = [labels['morning']]
            else:
                slots = [labels['as_directed']]
            meal = ''
            if 'after' in low or 'food' in low or 'meal' in low:
                meal = labels['after_meals']
            elif 'before' in low or 'empty stomach' in low:
                meal = labels['before_meals']
            rows.append({
                'medicine': name,
                'dose': dose or '-',
                'frequency': freq or labels['as_directed'],
                'duration': dur or '-',
                'slots': slots,
                'meal_note': meal,
            })
    return rows
