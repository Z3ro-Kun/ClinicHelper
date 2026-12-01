# ClinicHelper Evaluation Suite (15 Synthetic Cases)

- `generate_cases.py` builds 15 synthetic CAREPATH cases (`cases.json`) and 9 synthetic prescription PNGs (`images/eval-*.png`), covering normal cases, planted frequency/dose/duration/follow-up conflicts, missing/unreadable handwriting, 25-row interaction alerts, and an adversarial prompt-injection summary.
- `run_eval.py` evaluates all 15 cases deterministically and (`--live`) runs paced Nexus model and token-optimization benchmarks (`results.json`).
- `run_injection_tests.py` runs 12 prompt-injection and domain-safety tests across all 6 required categories A–F (`injection_results.json`).
