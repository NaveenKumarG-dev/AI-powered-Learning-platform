"""Multi-Layer Coding Problem Verification & Independent Oracle Engine (Phase C: PQA-03).

SECURITY CONTRACT:
- NEVER executes untrusted AI-generated Python code on the backend host OS.
- Layer 1 (Static AST Safety & Contract Validation): checks syntax, `def solve(raw_input)`,
  disallowed imports/calls (`os`, `sys`, `subprocess`, `socket`, `open`, `eval`, `exec`, etc.),
  and structural test-case diversity/edge-case checks.
- Layer 2 (Independent Deterministic Oracles): for canonical mathematical & algorithmic tasks,
  computes expected outputs INDEPENDENTLY using trusted Python stdlib functions — rejecting
  hallucinated LLM expected outputs (with float tolerance) even when the LLM's own reference
  solution shares the same bug!
- Layer 3 (Isolated Docker Sandbox, when enabled & daemon live): runs reference solution +
  mutation tests (verifies trivial wrong solutions fail!) strictly inside Docker container.
"""

from __future__ import annotations

import ast
import math
import re
from dataclasses import dataclass, field
from typing import Any, Callable

FORBIDDEN_IMPORTS = frozenset({
    'os', 'sys', 'subprocess', 'socket', 'socketserver', 'shutil', 'pathlib', 'ctypes',
    'urllib', 'http', 'requests', 'ftplib', 'smtplib', 'ssl', 'xmlrpc', 'webbrowser',
    'multiprocessing', 'threading', 'signal', 'importlib', 'pickle', 'marshal',
    'tempfile', 'builtins', 'io', 'codecs', 'runpy', 'inspect', 'types', 'gc',
    'shlex', 'pty', 'resource', 'fcntl', 'posix', 'nt', 'winreg', 'sqlite3',
    'venv', 'zipimport', 'pkgutil', 'atexit',
})
FORBIDDEN_CALLS = frozenset({'eval', 'exec', 'compile', 'open', '__import__', 'input', 'globals', 'locals'})
FORBIDDEN_ATTR_CALLS = frozenset({'open', 'system', 'popen', 'eval', 'exec', 'compile', 'run_path', 'run_module', 'Popen'})


@dataclass
class VerificationResult:
    verification_status: str  # 'verified' | 'oracle_verified' | 'static_checked' | 'invalid' | 'unverified'
    is_verified: bool
    notes: str
    static_ok: bool
    oracle_matched: str = ''
    checked_cases: int = 0
    mismatched_cases: list[dict[str, Any]] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)


def _extract_nums(raw: str) -> list[float]:
    return [float(x) for x in re.findall(r'-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?', raw or '')]


def _fmt_num(val: float) -> str:
    if abs(val - round(val)) < 1e-9:
        return str(int(round(val)))
    return f'{val:.6g}'


# ── Trusted Independent Mathematical & Algorithmic Oracles ────────────────────

def _oracle_fibonacci(raw: str) -> str:
    n = int(_extract_nums(raw)[0])
    a, b = 0, 1
    for _ in range(max(0, n)):
        a, b = b, a + b
    return str(a)


def _oracle_factorial(raw: str) -> str:
    n = int(_extract_nums(raw)[0])
    return str(math.factorial(max(0, min(n, 200))))


def _oracle_is_prime(raw: str) -> str:
    n = int(_extract_nums(raw)[0])
    if n < 2:
        return 'false'
    for d in range(2, math.isqrt(n) + 1):
        if n % d == 0:
            return 'false'
    return 'true'


def _oracle_gcd(raw: str) -> str:
    nums = [int(x) for x in _extract_nums(raw)]
    return str(math.gcd(nums[0], nums[1]))


def _oracle_mean(raw: str) -> str:
    nums = _extract_nums(raw)
    return _fmt_num(sum(nums) / len(nums))


def _oracle_median(raw: str) -> str:
    nums = sorted(_extract_nums(raw))
    m = len(nums) // 2
    if len(nums) % 2 == 1:
        return _fmt_num(nums[m])
    return _fmt_num((nums[m - 1] + nums[m]) / 2.0)


def _oracle_variance(raw: str) -> str:
    nums = _extract_nums(raw)
    mu = sum(nums) / len(nums)
    return _fmt_num(sum((x - mu) ** 2 for x in nums) / len(nums))


def _oracle_l2_norm(raw: str) -> str:
    nums = _extract_nums(raw)
    return _fmt_num(math.sqrt(sum(x * x for x in nums)))


def _oracle_dot_product(raw: str) -> str:
    lines = [ln.strip() for ln in (raw or '').strip().splitlines() if ln.strip()]
    a, b = _extract_nums(lines[0]), _extract_nums(lines[1])
    return _fmt_num(sum(x * y for x, y in zip(a, b, strict=True)))


def _oracle_cosine_similarity(raw: str) -> str:
    lines = [ln.strip() for ln in (raw or '').strip().splitlines() if ln.strip()]
    a, b = _extract_nums(lines[0]), _extract_nums(lines[1])
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return '0'
    return _fmt_num(sum(x * y for x, y in zip(a, b, strict=True)) / (na * nb))


def _oracle_sigmoid(raw: str) -> str:
    x = _extract_nums(raw)[0]
    return _fmt_num(1.0 / (1.0 + math.exp(-max(-50.0, min(50.0, x)))))


def _oracle_bayes_posterior(raw: str) -> str:
    # Expects: prior, sensitivity (P(E|H)), false_positive_rate (P(E|~H))
    prior, sens, fpr = _extract_nums(raw)[:3]
    denom = sens * prior + fpr * (1.0 - prior)
    return _fmt_num((sens * prior) / denom if denom > 0 else 0.0)


def _oracle_ols_slope(raw: str) -> str:
    lines = [ln.strip() for ln in (raw or '').strip().splitlines() if ln.strip()]
    xs, ys = _extract_nums(lines[0]), _extract_nums(lines[1])
    if len(xs) < 2 or len(xs) != len(ys):
        raise ValueError('ols_slope requires at least 2 paired (x, y) observations.')
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True))
    den = sum((x - mx) ** 2 for x in xs)
    if den == 0:
        raise ValueError('ols_slope is undefined for vertical lines (zero x-variance).')
    return _fmt_num(num / den)


def _oracle_palindrome(raw: str) -> str:
    s = re.sub(r'[^a-z0-9]', '', (raw or '').lower())
    return 'true' if s == s[::-1] else 'false'


def _oracle_word_count(raw: str) -> str:
    return str(len((raw or '').split()))


def _oracle_anagram(raw: str) -> str:
    lines = [ln.strip() for ln in (raw or '').strip().splitlines() if ln.strip()]
    a = sorted(re.sub(r'[^a-z0-9]', '', lines[0].lower()))
    b = sorted(re.sub(r'[^a-z0-9]', '', lines[1].lower()))
    return 'true' if a == b else 'false'


def _oracle_balanced_brackets(raw: str) -> str:
    stack: list[str] = []
    pairs = {')': '(', ']': '[', '}': '{'}
    for ch in raw or '':
        if ch in '([{':
            stack.append(ch)
        elif ch in pairs:
            if not stack or stack.pop() != pairs[ch]:
                return 'false'
    return 'true' if not stack else 'false'


def _oracle_fizzbuzz(raw: str) -> str:
    n = int(_extract_nums(raw)[0])
    out = []
    for i in range(1, n + 1):
        if i % 15 == 0:
            out.append('FizzBuzz')
        elif i % 3 == 0:
            out.append('Fizz')
        elif i % 5 == 0:
            out.append('Buzz')
        else:
            out.append(str(i))
    return ' '.join(out)


def _oracle_celsius_to_fahrenheit(raw: str) -> str:
    c = _extract_nums(raw)[0]
    return _fmt_num(c * 9.0 / 5.0 + 32.0)


def _oracle_reverse_words(raw: str) -> str:
    return ' '.join(reversed((raw or '').split()))


def _oracle_binary_search(raw: str) -> str:
    # Line 1: sorted integers; Line 2: target integer. Returns 0-based index or -1.
    lines = [ln.strip() for ln in (raw or '').strip().splitlines() if ln.strip()]
    arr = [int(x) for x in _extract_nums(lines[0])]
    target = int(_extract_nums(lines[1])[0])
    lo, hi = 0, len(arr) - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        if arr[mid] == target:
            return str(mid)
        if arr[mid] < target:
            lo = mid + 1
        else:
            hi = mid - 1
    return '-1'


def _oracle_matrix_trace(raw: str) -> str:
    # Rows separated by newlines or semicolons; requires a non-empty square matrix (IND-11).
    rows_raw = [r.strip() for r in re.split(r'[\n;]+', (raw or '').strip()) if r.strip()]
    rows = [_extract_nums(r) for r in rows_raw]
    if not rows or any(len(r) != len(rows) for r in rows):
        raise ValueError('matrix_trace requires a non-empty square matrix (rows == cols).')
    return _fmt_num(sum(rows[i][i] for i in range(len(rows))))


def _oracle_std_dev(raw: str) -> str:
    """Population standard deviation (ddof=0, divides by N)."""
    nums = _extract_nums(raw)
    if not nums:
        raise ValueError('std_dev requires at least one numeric value.')
    mu = sum(nums) / len(nums)
    return _fmt_num(math.sqrt(sum((x - mu) ** 2 for x in nums) / len(nums)))


def _oracle_sample_std_dev(raw: str) -> str:
    """Sample standard deviation (ddof=1, Bessel-corrected, divides by n-1)."""
    nums = _extract_nums(raw)
    if len(nums) < 2:
        raise ValueError('sample_std_dev requires at least 2 numeric values.')
    mu = sum(nums) / len(nums)
    return _fmt_num(math.sqrt(sum((x - mu) ** 2 for x in nums) / (len(nums) - 1)))


def _oracle_levenshtein_distance(raw: str) -> str:
    lines = (raw or '').strip().splitlines()
    a = lines[0].strip() if len(lines) > 0 else ''
    b = lines[1].strip() if len(lines) > 1 else ''
    dp = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        prev, dp[0] = dp[0], i
        for j, cb in enumerate(b, start=1):
            cost = 0 if ca == cb else 1
            cur = min(dp[j] + 1, dp[j - 1] + 1, prev + cost)
            prev, dp[j] = dp[j], cur
    return str(dp[-1])


def _oracle_run_length_encode(raw: str) -> str:
    s = (raw or '').strip()
    if not s:
        return ''
    out = []
    cur, count = s[0], 1
    for ch in s[1:]:
        if ch == cur:
            count += 1
        else:
            out.append(f'{cur}{count}')
            cur, count = ch, 1
    out.append(f'{cur}{count}')
    return ''.join(out)


def _oracle_sigmoid_derivative(raw: str) -> str:
    x = _extract_nums(raw)[0]
    s = 1.0 / (1.0 + math.exp(-max(-50.0, min(50.0, x))))
    return _fmt_num(s * (1.0 - s))


ORACLES: dict[str, Callable[[str], str]] = {
    'fibonacci': _oracle_fibonacci,
    'factorial': _oracle_factorial,
    'is_prime': _oracle_is_prime,
    'gcd': _oracle_gcd,
    'mean': _oracle_mean,
    'median': _oracle_median,
    'variance': _oracle_variance,
    'std_dev': _oracle_std_dev,
    'sample_std_dev': _oracle_sample_std_dev,
    'l2_norm': _oracle_l2_norm,
    'dot_product': _oracle_dot_product,
    'cosine_similarity': _oracle_cosine_similarity,
    'sigmoid': _oracle_sigmoid,
    'sigmoid_derivative': _oracle_sigmoid_derivative,
    'bayes_posterior': _oracle_bayes_posterior,
    'ols_slope': _oracle_ols_slope,
    'matrix_trace': _oracle_matrix_trace,
    'binary_search': _oracle_binary_search,
    'levenshtein_distance': _oracle_levenshtein_distance,
    'run_length_encode': _oracle_run_length_encode,
    'palindrome': _oracle_palindrome,
    'word_count': _oracle_word_count,
    'anagram': _oracle_anagram,
    'balanced_brackets': _oracle_balanced_brackets,
    'fizzbuzz': _oracle_fizzbuzz,
    'celsius_to_fahrenheit': _oracle_celsius_to_fahrenheit,
    'reverse_words': _oracle_reverse_words,
}


def outputs_match(expected: str, actual: str, *, tolerance: float = 1e-4) -> bool:
    """Symmetrically compare expected vs actual output with bool aliases & float tolerance (IND-11)."""
    e = (expected or '').strip().replace('\r\n', '\n')
    a = (actual or '').strip().replace('\r\n', '\n')
    if e == a:
        return True
    bool_map = {'true': True, 'yes': True, 'false': False, 'no': False}
    el, al = e.lower(), a.lower()
    if el in bool_map and al in bool_map:
        return bool_map[el] == bool_map[al]
    try:
        return math.isclose(float(e), float(a), rel_tol=tolerance, abs_tol=tolerance)
    except ValueError:
        return False


def validate_python_ast_contract(code: str, *, require_solve: bool = True, allow_imports: bool = True) -> list[str]:
    """Static AST defense-in-depth contract validation (zero execution; NOT a security boundary alone)."""
    issues: list[str] = []
    try:
        tree = ast.parse(code or '')
    except SyntaxError as exc:
        return [f'SyntaxError at line {exc.lineno}: {exc.msg}']

    has_solve = False
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == 'solve':
            has_solve = True
        elif isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split('.')[0]
                if not allow_imports or root in FORBIDDEN_IMPORTS:
                    issues.append(f'Disallowed import: {alias.name}')
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or '').split('.')[0]
            if not allow_imports or root in FORBIDDEN_IMPORTS:
                issues.append(f'Disallowed import from: {node.module}')
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in FORBIDDEN_CALLS:
                issues.append(f'Disallowed call: {node.func.id}()')
            elif isinstance(node.func, ast.Attribute) and node.func.attr in FORBIDDEN_ATTR_CALLS:
                issues.append(f'Disallowed call: .{node.func.attr}()')
    if require_solve and not has_solve:
        issues.append('Missing required `def solve(raw_input: str) -> str:` entrypoint.')
    return issues


def verify_coding_problem_spec(
    *,
    starter_code: str,
    reference_solution: str,
    tests: list[dict[str, Any]],
    oracle_key: str = '',
    tolerance: float = 1e-4,
    sandbox_executor=None,
) -> VerificationResult:
    """Run layered static -> independent oracle -> optional Docker sandbox verification."""
    issues: list[str] = []
    issues.extend(f'starter_code: {x}' for x in validate_python_ast_contract(starter_code))
    issues.extend(f'reference_solution: {x}' for x in validate_python_ast_contract(reference_solution))
    if len(tests) < 2:
        issues.append('Problem must contain at least 2 test cases.')

    inputs = [str(t.get('input_data', '')).strip() for t in tests]
    if len(set(inputs)) < max(1, len(inputs) - 1):
        issues.append('Duplicate test-case inputs detected.')

    if issues:
        return VerificationResult(
            verification_status='invalid',
            is_verified=False,
            notes='; '.join(issues)[:500],
            static_ok=False,
            issues=issues,
        )

    # Layer 2: Independent deterministic oracle check (catches LLM self-consistent bugs!)
    okey = (oracle_key or '').strip().lower()
    if okey in ORACLES:
        oracle_fn = ORACLES[okey]
        mismatches: list[dict[str, Any]] = []
        for idx, t in enumerate(tests, start=1):
            try:
                expected_oracle = oracle_fn(str(t.get('input_data', '')))
                given = str(t.get('expected_output', ''))
                if not outputs_match(expected_oracle, given, tolerance=tolerance):
                    mismatches.append({
                        'case_order': idx,
                        'input_data': str(t.get('input_data', ''))[:120],
                        'ai_expected': given[:120],
                        'oracle_expected': expected_oracle[:120],
                    })
            except Exception as exc:
                mismatches.append({
                    'case_order': idx,
                    'input_data': str(t.get('input_data', ''))[:120],
                    'error': f'Oracle parse failed: {exc.__class__.__name__}',
                })
        if mismatches:
            return VerificationResult(
                verification_status='invalid',
                is_verified=False,
                notes=f'Independent oracle `{okey}` rejected {len(mismatches)}/{len(tests)} AI-generated test case(s).',
                static_ok=True,
                oracle_matched=okey,
                checked_cases=len(tests),
                mismatched_cases=mismatches,
                issues=[f'{len(mismatches)} test case(s) disagreed with oracle `{okey}`.'],
            )

    # Layer 3: Isolated Docker sandbox execution (only when explicitly enabled & running)
    if sandbox_executor is not None and sandbox_executor.is_available():
        from types import SimpleNamespace

        case_objs = [
            SimpleNamespace(
                id=i,
                input_data=t['input_data'],
                expected_output=t['expected_output'],
                is_hidden=bool(t.get('is_hidden')),
            )
            for i, t in enumerate(tests, start=1)
        ]
        res = sandbox_executor.run_python_tests(reference_solution, case_objs)
        if res['score_percent'] != 100.0:
            return VerificationResult(
                verification_status='invalid',
                is_verified=False,
                notes=f"Reference solution passed only {res['passed_tests']}/{res['total_tests']} tests in Docker sandbox.",
                static_ok=True,
                oracle_matched=okey,
                checked_cases=len(tests),
                issues=['Reference solution failed generated tests in sandbox.'],
            )
        # Mutation check: trivial wrong solutions must NOT score 100%!
        for mutant_name, mutant_code in (
            ('empty', 'def solve(raw_input: str) -> str:\n    return ""\n'),
            ('zero', 'def solve(raw_input: str) -> str:\n    return "0"\n'),
        ):
            m_res = sandbox_executor.run_python_tests(mutant_code, case_objs)
            if m_res['score_percent'] == 100.0:
                return VerificationResult(
                    verification_status='invalid',
                    is_verified=False,
                    notes=f'Weak test suite: trivial mutant `{mutant_name}` passed all tests.',
                    static_ok=True,
                    oracle_matched=okey,
                    checked_cases=len(tests),
                    issues=[f'Trivial mutant `{mutant_name}` passed 100%.'],
                )
        return VerificationResult(
            verification_status='verified',
            is_verified=True,
            notes='Passed static AST checks, mutant rejection, and isolated Docker sandbox verification'
            + (f' + independent oracle `{okey}`.' if okey in ORACLES else '.'),
            static_ok=True,
            oracle_matched=okey if okey in ORACLES else '',
            checked_cases=len(tests),
        )

    if okey in ORACLES:
        return VerificationResult(
            verification_status='oracle_verified',
            is_verified=True,
            notes=f'Verified against independent deterministic oracle `{okey}` across {len(tests)} tests + static AST checks. '
            'Authoritative learner execution remains disabled until the Docker sandbox daemon is available.',
            static_ok=True,
            oracle_matched=okey,
            checked_cases=len(tests),
        )

    return VerificationResult(
        verification_status='static_checked',
        is_verified=False,
        notes='Static AST contract passed, but no independent oracle matched and the isolated Docker sandbox is offline. '
        'Treat expected outputs as unverified practice material.',
        static_ok=True,
        checked_cases=len(tests),
    )
