"""Hardened Python code execution service.

SECURITY CONTRACT (SEC-02):
- NEVER executes untrusted learner code on the backend host OS.
- Defaults to ``CODE_RUNNER_ENABLED=False`` / ``CODE_RUNNER_BACKEND=disabled``,
  raising ``CodeRunnerDisabledError`` (mapped to HTTP 503).
- When ``CODE_RUNNER_ENABLED=True`` and ``CODE_RUNNER_BACKEND=docker``, every
  submission executes inside a fresh ephemeral container with:
    --network=none --read-only --tmpfs /tmp:rw,noexec,nosuid,size=32m
    --memory=<limit> --cpus=<limit> --pids-limit=32
    --user 65534:65534 --cap-drop=ALL --security-opt=no-new-privileges
  and strict wall-clock timeout + stdout/stderr byte truncation + forced removal.
- Host-level interactive subprocess sessions are intentionally disabled.
"""

import logging
import os
import shutil
import subprocess
import tempfile
import time
import uuid
from typing import Any

from django.conf import settings

logger = logging.getLogger(__name__)


class CodeRunnerDisabledError(RuntimeError):
    """Raised when the isolated sandbox runner is not enabled or unavailable."""


class CodeRunnerValidationError(ValueError):
    """Raised when a code submission violates size or input limits."""


def _runner_enabled() -> bool:
    return bool(getattr(settings, 'CODE_RUNNER_ENABLED', False)) and (
        getattr(settings, 'CODE_RUNNER_BACKEND', 'disabled').lower() == 'docker'
    )


def _max_source_bytes() -> int:
    return int(getattr(settings, 'CODE_RUNNER_MAX_SOURCE_BYTES', 20000))


def _max_output_bytes() -> int:
    return int(getattr(settings, 'CODE_RUNNER_MAX_OUTPUT_BYTES', 65536))


def _truncate(text: str, limit: int) -> str:
    encoded = (text or '').encode('utf-8', errors='replace')
    if len(encoded) <= limit:
        return text or ''
    return encoded[:limit].decode('utf-8', errors='replace') + '\n...[output truncated]'


class CodeExecutionService:
    """Runs learner Python submissions strictly inside isolated Docker sandboxes."""

    def is_available(self) -> bool:
        return _runner_enabled() and shutil.which('docker') is not None

    def _ensure_ready(self) -> None:
        if not _runner_enabled():
            raise CodeRunnerDisabledError(
                'Code execution is disabled because no isolated sandbox runner is configured.'
            )
        if shutil.which('docker') is None:
            raise CodeRunnerDisabledError(
                'Code execution requires Docker, which is not available on this host.'
            )

    def _validate_source(self, source_code: str) -> None:
        if not source_code or not source_code.strip():
            raise CodeRunnerValidationError('Source code cannot be empty.')
        if len(source_code.encode('utf-8')) > _max_source_bytes():
            raise CodeRunnerValidationError(
                f'Source code exceeds the {_max_source_bytes()}-byte limit.'
            )

    def run_python_tests(
        self,
        source_code: str,
        test_cases: list[Any],
        timeout_seconds: int | None = None,
        tolerance: float = 1e-4,
    ) -> dict[str, Any]:
        """Execute all test cases inside ONE hardened ephemeral container (IND-10)."""
        from api.services.coding_verification_service import outputs_match

        self._ensure_ready()
        self._validate_source(source_code)
        timeout = int(timeout_seconds or getattr(settings, 'CODE_RUNNER_TIMEOUT_SECONDS', 5))
        total_count = len(test_cases)
        if total_count == 0:
            return {
                'score_percent': 0.0,
                'passed_tests': 0,
                'total_tests': 0,
                'feedback': self._build_feedback(0.0, 0, 0),
                'test_results': [],
            }

        batch_res = self._run_batch_in_docker(
            source_code=source_code,
            test_inputs=[str(case.input_data or '') for case in test_cases],
            per_case_timeout=timeout,
        )

        results: list[dict[str, Any]] = []
        passed_count = 0
        for idx, case in enumerate(test_cases):
            res = batch_res[idx] if idx < len(batch_res) else {
                'status': 'internal_error', 'stdout': '', 'stderr': '', 'runtime_ms': 0,
                'error_message': 'Missing test output from sandbox runner.',
            }
            expected = self._normalize_output(case.expected_output)
            actual = self._normalize_output(res.get('stdout', ''))
            passed = res.get('status') == 'ok' and outputs_match(expected, actual, tolerance=tolerance)
            if passed:
                passed_count += 1

            results.append({
                'test_case_id': case.id,
                'is_hidden': bool(case.is_hidden),
                'passed': passed,
                'input_data': case.input_data if not case.is_hidden else None,
                'expected_output': case.expected_output if not case.is_hidden else None,
                'actual_output': actual if not case.is_hidden else None,
                'error_message': res.get('error_message', '') if not case.is_hidden else (
                    'Execution failed' if res.get('error_message') else ''
                ),
                'stderr': res.get('stderr', '') if not case.is_hidden else '',
                'runtime_ms': res.get('runtime_ms', 0),
            })

        score = round((passed_count / total_count) * 100, 2) if total_count else 0.0
        return {
            'score_percent': score,
            'passed_tests': passed_count,
            'total_tests': total_count,
            'feedback': self._build_feedback(score, passed_count, total_count),
            'test_results': results,
        }

    def run_python_sample(
        self,
        source_code: str,
        raw_input: str = '',
        timeout_seconds: int | None = None,
    ) -> dict[str, Any]:
        self._ensure_ready()
        self._validate_source(source_code)
        timeout = int(timeout_seconds or getattr(settings, 'CODE_RUNNER_TIMEOUT_SECONDS', 5))
        res = self._run_in_docker(
            source_code=source_code,
            raw_input=raw_input[:4000],
            timeout_seconds=timeout,
            mode='script',
        )
        return {
            'status': res['status'],
            'stdout': self._normalize_output(res.get('stdout', '')),
            'stderr': res.get('stderr', ''),
            'error_message': res.get('error_message', ''),
            'runtime_ms': res.get('runtime_ms', 0),
        }

    def start_interactive_sample(self, source_code: str, *, owner_id=None) -> dict[str, Any]:
        """Interactive long-lived host processes are intentionally disabled for security."""
        raise CodeRunnerDisabledError(
            'Interactive terminal execution is disabled for security. Use single-run execution with stdin when the sandbox runner is enabled.'
        )

    def send_interactive_input(self, session_id: str, user_input: str, *, owner_id=None) -> dict[str, Any]:
        raise CodeRunnerDisabledError('Interactive terminal execution is disabled for security.')

    def stop_interactive_sample(self, session_id: str, *, owner_id=None) -> dict[str, Any]:
        raise CodeRunnerDisabledError('Interactive terminal execution is disabled for security.')

    def _build_docker_cmd(self, *, container_name: str, tmpdir: str, entry: str) -> list[str]:
        image = getattr(settings, 'CODE_RUNNER_DOCKER_IMAGE', 'python:3.11-slim')
        memory = getattr(settings, 'CODE_RUNNER_MEMORY_LIMIT', '128m')
        cpus = str(getattr(settings, 'CODE_RUNNER_CPUS', '0.5'))
        return [
            'docker', 'run', '--rm', '-i',
            '--name', container_name,
            '--network=none',
            '--read-only',
            '--tmpfs', '/tmp:rw,noexec,nosuid,size=32m',  # noqa: S108  # nosec B108 - container-isolated tmpfs
            '--memory', memory,
            '--memory-swap', memory,
            '--cpus', cpus,
            '--pids-limit=32',
            '--cap-drop=ALL',
            '--security-opt=no-new-privileges',
            '--user', '65534:65534',
            '-e', 'PYTHONDONTWRITEBYTECODE=1',
            '-e', 'PYTHONIOENCODING=utf-8',
            '-v', f'{os.path.abspath(tmpdir)}:/work:ro',
            '--workdir', '/tmp',  # noqa: S108  # nosec B108 - container-isolated workdir
            image,
            'python', '-I', '-u', entry,
        ]

    @staticmethod
    def _chmod_world_readable(tmpdir: str, *file_paths: str) -> None:
        """IND-10: Ensure Linux non-root UID 65534 can read read-only mounted temp files (tmpdir defaults to 0o700)."""
        os.chmod(tmpdir, 0o755)  # noqa: S103  # nosec B103 - read-only Docker mount traversed by UID 65534
        for fp in file_paths:
            os.chmod(fp, 0o644)  # noqa: S103  # nosec B103 - read-only Docker mount read by UID 65534

    def _run_batch_in_docker(
        self,
        *,
        source_code: str,
        test_inputs: list[str],
        per_case_timeout: int,
    ) -> list[dict[str, Any]]:
        import json

        max_out = _max_output_bytes()
        container_name = f'lp_sandbox_{uuid.uuid4().hex[:16]}'
        total_timeout = min(30, max(per_case_timeout, per_case_timeout * max(1, len(test_inputs))))

        with tempfile.TemporaryDirectory(prefix='lp_code_') as tmpdir:
            sub_path = os.path.join(tmpdir, 'submission.py')
            runner_path = os.path.join(tmpdir, 'batch_runner.py')
            with open(sub_path, 'w', encoding='utf-8') as f:
                f.write(source_code)
            with open(runner_path, 'w', encoding='utf-8') as f:
                f.write(
                    "import importlib.util, io, json, sys, time, traceback, contextlib\n"
                    "payload = json.loads(sys.stdin.read())\n"
                    "inputs = payload.get('inputs', [])\n"
                    "results = []\n"
                    "try:\n"
                    "    spec = importlib.util.spec_from_file_location('submission', '/work/submission.py')\n"
                    "    mod = importlib.util.module_from_spec(spec)\n"
                    "    spec.loader.exec_module(mod)\n"
                    "    if not hasattr(mod, 'solve'):\n"
                    "        raise AttributeError('Function solve(raw_input: str) is required')\n"
                    "except Exception as exc:\n"
                    "    msg = f'{exc.__class__.__name__}: {exc}'\n"
                    "    for _ in inputs:\n"
                    "        results.append({'status': 'runtime_error', 'stdout': '', 'stderr': msg, 'error_message': msg, 'runtime_ms': 0})\n"
                    "    sys.stdout.write(json.dumps(results))\n"
                    "    raise SystemExit(0)\n"
                    "for raw in inputs:\n"
                    "    t0 = time.perf_counter()\n"
                    "    err_buf = io.StringIO()\n"
                    "    try:\n"
                    "        with contextlib.redirect_stderr(err_buf):\n"
                    "            out = mod.solve(raw)\n"
                    "        results.append({'status': 'ok', 'stdout': '' if out is None else str(out).strip(), 'stderr': err_buf.getvalue(), 'error_message': '', 'runtime_ms': int((time.perf_counter()-t0)*1000)})\n"
                    "    except Exception as exc:\n"
                    "        msg = f'{exc.__class__.__name__}: {exc}'\n"
                    "        results.append({'status': 'runtime_error', 'stdout': '', 'stderr': err_buf.getvalue() or msg, 'error_message': msg, 'runtime_ms': int((time.perf_counter()-t0)*1000)})\n"
                    "sys.stdout.write(json.dumps(results))\n"
                )
            self._chmod_world_readable(tmpdir, sub_path, runner_path)
            cmd = self._build_docker_cmd(container_name=container_name, tmpdir=tmpdir, entry='/work/batch_runner.py')

            try:
                completed = subprocess.run(  # noqa: S603 - fixed docker executable & arg list, no shell
                    cmd,
                    input=json.dumps({'inputs': test_inputs}),
                    text=True,
                    capture_output=True,
                    timeout=total_timeout,
                    check=False,
                )
                if completed.returncode != 0:
                    msg = _truncate(completed.stderr, max_out) or 'Runtime error'
                    return [
                        {'status': 'runtime_error', 'stdout': '', 'stderr': msg, 'error_message': msg, 'runtime_ms': 0}
                        for _ in test_inputs
                    ]
                parsed = json.loads(completed.stdout or '[]')
                return [
                    {
                        'status': str(item.get('status', 'runtime_error')),
                        'stdout': _truncate(str(item.get('stdout', '')), max_out),
                        'stderr': _truncate(str(item.get('stderr', '')), max_out),
                        'error_message': _truncate(str(item.get('error_message', '')), max_out),
                        'runtime_ms': int(item.get('runtime_ms', 0)),
                    }
                    for item in parsed
                ]
            except subprocess.TimeoutExpired:
                self._force_remove_container(container_name)
                return [
                    {'status': 'timeout', 'stdout': '', 'stderr': '', 'runtime_ms': total_timeout * 1000, 'error_message': f'Batch execution timed out after {total_timeout}s.'}
                    for _ in test_inputs
                ]
            except Exception as exc:
                self._force_remove_container(container_name)
                logger.warning('Sandbox batch execution failed (%s)', exc.__class__.__name__)
                return [
                    {'status': 'internal_error', 'stdout': '', 'stderr': '', 'runtime_ms': 0, 'error_message': 'Sandbox execution failed.'}
                    for _ in test_inputs
                ]

    def _run_in_docker(
        self,
        *,
        source_code: str,
        raw_input: str,
        timeout_seconds: int,
        mode: str,
    ) -> dict[str, Any]:
        max_out = _max_output_bytes()
        container_name = f'lp_sandbox_{uuid.uuid4().hex[:16]}'

        with tempfile.TemporaryDirectory(prefix='lp_code_') as tmpdir:
            sub_path = os.path.join(tmpdir, 'submission.py')
            with open(sub_path, 'w', encoding='utf-8') as f:
                f.write(source_code)
            created_files = [sub_path]

            if mode == 'solve':
                runner_path = os.path.join(tmpdir, 'runner.py')
                with open(runner_path, 'w', encoding='utf-8') as f:
                    f.write(
                        "import importlib.util, sys\n"
                        "spec = importlib.util.spec_from_file_location('submission', '/work/submission.py')\n"
                        "mod = importlib.util.module_from_spec(spec)\n"
                        "spec.loader.exec_module(mod)\n"
                        "if not hasattr(mod, 'solve'):\n"
                        "    raise AttributeError('Function solve(raw_input: str) is required')\n"
                        "raw = sys.stdin.read()\n"
                        "out = mod.solve(raw)\n"
                        "sys.stdout.write('' if out is None else str(out).strip())\n"
                    )
                created_files.append(runner_path)
                entry = '/work/runner.py'
            else:
                entry = '/work/submission.py'

            self._chmod_world_readable(tmpdir, *created_files)
            cmd = self._build_docker_cmd(container_name=container_name, tmpdir=tmpdir, entry=entry)

            started = time.perf_counter()
            try:
                completed = subprocess.run(  # noqa: S603 - fixed docker executable & arg list, no shell
                    cmd,
                    input=raw_input,
                    text=True,
                    capture_output=True,
                    timeout=timeout_seconds,
                    check=False,
                )
                runtime_ms = int((time.perf_counter() - started) * 1000)
                status = 'ok' if completed.returncode == 0 else 'runtime_error'
                stderr = _truncate(completed.stderr, max_out)
                return {
                    'status': status,
                    'stdout': _truncate(completed.stdout, max_out),
                    'stderr': stderr,
                    'runtime_ms': runtime_ms,
                    'error_message': '' if status == 'ok' else (stderr or 'Runtime error'),
                }
            except subprocess.TimeoutExpired:
                self._force_remove_container(container_name)
                return {
                    'status': 'timeout',
                    'stdout': '',
                    'stderr': '',
                    'runtime_ms': timeout_seconds * 1000,
                    'error_message': f'Execution timed out after {timeout_seconds}s.',
                }
            except Exception as exc:
                self._force_remove_container(container_name)
                logger.warning('Sandbox execution failed (%s)', exc.__class__.__name__)
                return {
                    'status': 'internal_error',
                    'stdout': '',
                    'stderr': '',
                    'runtime_ms': 0,
                    'error_message': 'Sandbox execution failed.',
                }

    @staticmethod
    def _force_remove_container(name: str) -> None:
        docker_bin = shutil.which('docker')
        if not docker_bin:
            return
        try:
            subprocess.run([docker_bin, 'rm', '-f', name], capture_output=True, timeout=5, check=False)  # noqa: S603
        except Exception:
            pass

    @staticmethod
    def _normalize_output(value: str) -> str:
        return (value or '').strip().replace('\r\n', '\n')

    @staticmethod
    def _build_feedback(score: float, passed: int, total: int) -> dict[str, Any]:
        if total == 0:
            return {'summary': 'No tests were available.', 'next_steps': ['Regenerate the coding problem.']}
        if score == 100:
            return {
                'summary': 'All tests passed.',
                'next_steps': ['Review time/space complexity and edge cases.'],
            }
        return {
            'summary': f'{passed}/{total} tests passed.',
            'next_steps': [
                'Compare your output format with expected output.',
                'Handle boundary cases like empty input and extra whitespace.',
            ],
        }


_code_execution_service: CodeExecutionService | None = None


def get_code_execution_service() -> CodeExecutionService:
    global _code_execution_service
    if _code_execution_service is None:
        _code_execution_service = CodeExecutionService()
    return _code_execution_service
