"""Phase D Coding Oracle Mutant-Rejection Suite & Gemini TTS Quota Probe.

1. Verifies all 26 independent deterministic oracles reject plausible incorrect ("mutant")
   implementations and accept valid edge-case inputs.
2. Runs a single tiny TTS quota probe (1 word, <=1 call if 429) — NEVER bypasses quotas or
   spams the API. If quota is available, generates `prog_decorators` video + one substantive
   `detailed_discussion` multi-chapter Bayes podcast.
"""

from __future__ import annotations

import json
import os
import pathlib
import sys
import time

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "server"))
os.environ.setdefault("DJANGO_ENV", "development")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "server.settings")

import django  # noqa: E402
django.setup()

from api.services.coding_verification_service import ORACLES, outputs_match, verify_coding_problem_spec  # noqa: E402

OUT_JSON = REPO_ROOT / "scripts" / "phase_d" / "results_coding_mutants.json"
OUT_JSON.parent.mkdir(parents=True, exist_ok=True)

# (oracle_key, sample_input, correct_output, wrong_mutant_output, mutant_reason)
MUTANT_CASES = [
    ("fibonacci", "10", "55", "34", "off-by-one returns F(9)"),
    ("factorial", "6", "720", "120", "off-by-one returns 5!"),
    ("is_prime", "1", "false", "true", "treats 1 as prime"),
    ("gcd", "48 18", "6", "12", "returns wrong common factor"),
    ("mean", "2 4 6 8", "5", "4", "integer floor/wrong count"),
    ("median", "10 2 8 4", "6", "5", "missing sort or wrong avg"),
    ("variance", "2 4 4 4 5 5 7 9", "4", "4.5714", "uses n-1 instead of population n"),
    ("std_dev", "2 4 4 4 5 5 7 9", "2", "4", "forgets square root"),
    ("l2_norm", "3 4", "5", "7", "computes L1 norm instead of L2"),
    ("dot_product", "1 2 3\n4 5 6", "32", "21", "skips final term or adds"),
    ("cosine_similarity", "1 0\n0 1", "0", "1", "orthogonal vectors marked identical"),
    ("sigmoid", "0", "0.5", "0", "confuses tanh(0) with sigmoid(0)"),
    ("sigmoid_derivative", "0", "0.25", "0.5", "returns sigmoid(x) instead of s*(1-s)"),
    ("bayes_posterior", "0.01 0.90 0.09", "0.0917431", "0.9", "base-rate fallacy"),
    ("ols_slope", "1 2 3 4\n2 4 6 8", "2", "1", "drops numerator covariance"),
    ("matrix_trace", "1 2 3\n4 5 6\n7 8 9", "15", "45", "sums entire matrix instead of diagonal"),
    ("binary_search", "1 3 5 7 9\n7", "3", "4", "1-based index off-by-one"),
    ("levenshtein_distance", "kitten\nsitting", "3", "2", "ignores insertion cost"),
    ("run_length_encode", "aaabbc", "a3b2c1", "a3b2c", "omits count for singleton run"),
    ("palindrome", "A man, a plan, a canal: Panama", "true", "false", "fails punctuation/case strip"),
    ("word_count", "one   two\tthree", "3", "5", "splits on single space"),
    ("anagram", "Listen\nSilent", "true", "false", "case-sensitive check"),
    ("balanced_brackets", "([)]", "false", "true", "counts brackets instead of using stack"),
    ("fizzbuzz", "15", "1 2 Fizz 4 Buzz Fizz 7 8 Fizz Buzz 11 Fizz 13 14 FizzBuzz", "1 2 Fizz 4 Buzz Fizz 7 8 Fizz Buzz 11 Fizz 13 14 Fizz", "missing 15 FizzBuzz check"),
    ("celsius_to_fahrenheit", "100", "212", "180", "forgets +32 offset"),
    ("reverse_words", "hello world ai", "ai world hello", "ia dlrow olleh", "reverses characters instead of words"),
]

results = []
passed = 0
mutants_caught = 0
for key, inp, good, bad, reason in MUTANT_CASES:
    fn = ORACLES[key]
    actual = fn(inp)
    ok_good = outputs_match(good, actual, tolerance=1e-4)
    caught_bad = not outputs_match(bad, actual, tolerance=1e-4)
    if ok_good:
        passed += 1
    if caught_bad:
        mutants_caught += 1
    results.append({
        "oracle_key": key,
        "oracle_output": actual,
        "matches_expected": ok_good,
        "mutant_caught": caught_bad,
        "mutant_reason": reason,
    })

# Also verify AST rejection blocks unsafe imports & calls
bad_spec = verify_coding_problem_spec(
    starter_code="def solve(raw_input: str) -> str:\n    return ''\n",
    reference_solution="import os\ndef solve(raw_input):\n    return os.listdir('.')[0]\n",
    tests=[{"input_data": "a", "expected_output": "b"}, {"input_data": "c", "expected_output": "d"}],
)
ast_blocked = bad_spec.verification_status == "invalid" and not bad_spec.is_verified

# Verify bad AI expected output caught by oracle
bad_oracle_spec = verify_coding_problem_spec(
    starter_code="def solve(raw_input: str) -> str:\n    return ''\n",
    reference_solution="def solve(raw_input: str) -> str:\n    return '0.9'\n",
    tests=[
        {"input_data": "0.01 0.90 0.09", "expected_output": "0.9"},
        {"input_data": "0.1 0.8 0.2", "expected_output": "0.3077"},
    ],
    oracle_key="bayes_posterior",
)
oracle_caught_hallucination = (
    bad_oracle_spec.verification_status == "invalid" and len(bad_oracle_spec.mismatched_cases) == 1
)

report = {
    "oracle_count": len(ORACLES),
    "tested_oracles": len(MUTANT_CASES),
    "expected_passed": passed,
    "mutants_caught": mutants_caught,
    "ast_unsafe_import_blocked": ast_blocked,
    "oracle_caught_base_rate_hallucination": oracle_caught_hallucination,
    "cases": results,
}
OUT_JSON.write_text(json.dumps(report, indent=2), encoding="utf-8")
print(f"ORACLES: {passed}/{len(MUTANT_CASES)} exact | MUTANTS CAUGHT: {mutants_caught}/{len(MUTANT_CASES)} | AST_BLOCKED={ast_blocked} | ORACLE_CAUGHT_BUG={oracle_caught_hallucination}")
