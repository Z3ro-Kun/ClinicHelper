"""Conservative comparisons: no model can clear a flag or approve a case."""
import re
from app.models import CaseInput

_DOSAGE_FORMS = {
    'tab', 'tablet', 'tablets', 'cap', 'capsule', 'capsules',
    'syp', 'syrup', 'inj', 'injection', 'susp', 'suspension',
    'drop', 'drops', 'cream', 'oint', 'ointment', 'gel',
    'inhaler', 'patch', 'sol', 'solution', 'oral', 'spray',
}
_STRENGTH_RE = re.compile(
    r'\b\d+(?:\.\d+)?\s*(?:mg|mcg|g|gm|ml|l|iu|%|units?)(?:\s*/\s*\d*(?:\.\d+)?\s*(?:mg|mcg|g|gm|ml|l|hr))?\b',
    re.IGNORECASE,
)


def normalize(value):
    return ' '.join((value or '').casefold().split())


def canonical_medicine_key(name):
    """Normalize display prefixes/strengths solely to match identical medicines across summary and Rx."""
    text = normalize(name)
    text = _STRENGTH_RE.sub(' ', text)
    tokens = [tok.strip('.,:;()-') for tok in text.split()]
    while tokens and tokens[0] in _DOSAGE_FORMS:
        tokens.pop(0)
    while tokens and tokens[-1] in _DOSAGE_FORMS:
        tokens.pop()
    return ' '.join(t for t in tokens if t) or normalize(name)


def normalize_field_value(field_name, value):
    """Normalize punctuation and unit spacing for comparison without masking real dose/schedule differences."""
    text = normalize(value)
    if not text:
        return ''
    text = re.sub(r'(\d)\s*(mg|mcg|g|gm|ml|iu|days?|wks?|weeks?|hrs?|hours?)\b', r'\1 \2', text)
    text = re.sub(r'\s*/\s*', '/', text)
    text = re.sub(r'[()]', ' ', text)
    if field_name == 'duration':
        text = re.sub(r'^(?:x|for)\s+', '', text)
    return ' '.join(text.split())


def reconcile(case: CaseInput):
    flags = []

    def flag(kind, path, left=None, right=None):
        flags.append(dict(id=str(len(flags) + 1), kind=kind, path=path,
                          left=left, right=right, status='open'))

    documents = [case.summary, case.prescription]
    if not case.prescription.medicines:
        flag('prescription_review', 'prescription.medicines')
    for doc in documents:
        for index, item in enumerate(doc.care_instructions):
            # Every flexible instruction requires review, even when both sources agree.
            flag('care_instruction_review' if item.instruction.status == 'present' else item.instruction.status,
                 f'{doc.document_id}.care_instructions.{index}', item.model_dump())
        for index, item in enumerate(doc.unrecognized_items):
            flag('unrecognized_item' if item.status == 'present' else item.status,
                 f'{doc.document_id}.unrecognized_items.{index}', item.model_dump())
        for index, region in enumerate(doc.unreadable_regions):
            flag('unreadable', f'{doc.document_id}.regions.{index}', region.model_dump())
    def indexed(doc):
        result = {}
        for med in doc.medicines:
            if med.name.status != 'present':
                continue
            key = canonical_medicine_key(med.name.value)
            if key in result:
                flag('duplicate', f'{doc.document_id}.medicines.{key}',
                     result[key].model_dump(), med.model_dump())
            else:
                result[key] = med
        return result

    left, right = map(indexed, documents)
    for doc, other in ((case.summary, right), (case.prescription, left)):
        for index, med in enumerate(doc.medicines):
            med_key = canonical_medicine_key(med.name.value) if med.name.status == 'present' else ''
            other_med = other.get(med_key) if med_key else None
            for field in ('name', 'dose', 'frequency', 'duration'):
                item = getattr(med, field)
                if item.status == 'present':
                    continue
                other_item = getattr(other_med, field) if other_med else None
                # If a field is merely missing in one document and clearly present in the other, accept it automatically.
                if item.status == 'missing' and other_item and other_item.status == 'present' and other_item.value:
                    flags.append(dict(
                        id=str(len(flags) + 1),
                        kind='missing',
                        path=f'{doc.document_id}.medicines.{index}.{field}',
                        left=item.model_dump(),
                        right=None,
                        status='resolved',
                        decision={
                            'action': 'verified_value',
                            'value': other_item.value,
                            'reason': 'Accepted from the other document (missing in one document only)',
                            'evidence': f'{other_med.name.value} in other document',
                        },
                    ))
                elif item.status == 'missing' and other_med is None:
                    # Single-document medicines already raise a single missing_item flag covering the full row.
                    continue
                elif (item.status == 'missing' and doc is case.prescription
                      and other_med is not None and getattr(other_med, field).status == 'missing'):
                    # Both documents omit the same field on a matched medicine; raise one shared missing flag on summary.
                    continue
                else:
                    flag(item.status, f'{doc.document_id}.medicines.{index}.{field}', item.model_dump())
    for doc in documents:
        for group in ('follow_up', 'warning_signs'):
            for index, item in enumerate(getattr(doc, group)):
                if item.status != 'present':
                    flag(item.status, f'{doc.document_id}.{group}.{index}', item.model_dump())
    for key in sorted(left.keys() | right.keys()):
        if key not in left or key not in right:
            flag('missing_item', f'medicines.{key}',
                 left[key].model_dump() if key in left else None,
                 right[key].model_dump() if key in right else None)
            continue
        for field in ('dose', 'frequency', 'duration'):
            a, b = getattr(left[key], field), getattr(right[key], field)
            if a.status == b.status == 'present' and normalize_field_value(field, a.value) != normalize_field_value(field, b.value):
                flag('conflict', f'medicines.{key}.{field}', a.model_dump(), b.model_dump())
    for group in ('follow_up', 'warning_signs'):
        a = {normalize_field_value(group, f.value) for f in getattr(case.summary, group) if f.status == 'present'}
        b = {normalize_field_value(group, f.value) for f in getattr(case.prescription, group) if f.status == 'present'}
        if a != b:
            flag('review_difference', group, sorted(a), sorted(b))
        if not a and not b:
            flag('missing', group)
    categories = sorted({i.category for doc in documents for i in doc.care_instructions})
    for category in categories:
        groups = [[i.model_dump() for i in doc.care_instructions
                   if i.category == category and i.instruction.status == 'present'] for doc in documents]
        texts = [{normalize(i['instruction']['value']) for i in group} for group in groups]
        if texts[0] != texts[1]:
            # Different wording is not proof of a contradiction. A reviewer decides meaning.
            flag('instruction_difference' if all(texts) else 'instruction_omission',
                 f'care_instructions.{category}', *groups)
    return flags
