# Ethical and responsible-use boundaries

ClinicHelper assists continuity of care; it does not diagnose, prescribe, choose between conflicting orders or replace a clinician. A coordinator must verify extracted evidence, resolve every discrepancy, review the translated text, listen to the generated audio and approve the exact version released to the family.

The application preserves missing and unreadable information instead of filling it. Medication conflicts and unresolved review items block release. Additional diet, activity, environmental and lifestyle instructions remain source-backed and require review. Unsupported family questions receive a fixed ask-your-doctor-or-nurse response and enter the coordinator queue. Exact approved question variants may retrieve approved case-specific wording; the model does not generate medical answers from memory.

Translation creates a risk of altered dosage, negation or urgency. The UI therefore exposes editable translated lines, questions and script before audio generation. A reviewer competent in the target language must approve them. An audio-duration check proves only length, not clinical or linguistic correctness.

Synthetic records are mandatory for development and evaluation. Demographic characteristics should not be used to infer treatment. Test cases should include both Hindi and Telugu language quality, different handwriting quality, older adults, low literacy, unclear audio and accessibility needs without using stereotypes. Report extraction failures and security failures honestly.

Human review can also fail through fatigue, authority ambiguity or rubber-stamping. The system records evidence and reasons, rejects stale decisions, invalidates approval after clinical changes and separates audit access. The project should measure correction rates and unsupported claims, and should not claim reduced readmissions or callbacks without a clinical study.
