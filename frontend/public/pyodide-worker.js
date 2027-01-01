/* Isolated Pyodide Web Worker for unauthoritative browser-side Python practice (Phase C: PQA-03).
 *
 * SECURITY BOUNDARY:
 * - Runs inside a dedicated Web Worker with zero DOM, cookie, localStorage, or JWT access.
 * - After loading pinned Pyodide runtime, outbound fetch/XHR APIs are disabled so learner
 *   code cannot reach backend endpoints or external hosts.
 * - Parent hook enforces hard wall-clock termination via `worker.terminate()`.
 * - Browser execution results NEVER award authoritative concept mastery.
 */

const PYODIDE_BASE = 'https://cdn.jsdelivr.net/pyodide/v0.27.5/full/';
let pyodideReady = null;

async function ensurePyodide() {
  if (pyodideReady) return pyodideReady;
  self.postMessage({ type: 'status', message: 'Loading Python runtime (Pyodide v0.27.5)...' });
  importScripts(`${PYODIDE_BASE}pyodide.js`);
  const instance = await self.loadPyodide({ indexURL: PYODIDE_BASE });

  // IND-05: Hardened prototype-chain lockdown AFTER Pyodide finishes loading.
  // Locks own properties AND WorkerGlobalScope prototype descriptors as non-writable, non-configurable
  // so `delete self.fetch` CANNOT restore native network APIs.
  // NOTE: Pair with HTTP `Content-Security-Policy` headers in production; classic importScripts()
  // does not support browser-native SRI (self-host Pyodide assets for full offline/integrity assurance).
  const blocked = () => {
    throw new Error('Network access is disabled inside the browser practice runner.');
  };
  const blockedCtor = function BlockedNetworkAPI() {
    throw new Error('Network access is disabled inside the browser practice runner.');
  };
  const lockProp = (target, prop, value) => {
    try {
      if (target && (prop in target)) {
        Object.defineProperty(target, prop, {
          value,
          writable: false,
          configurable: false,
          enumerable: false,
        });
      }
    } catch (_) {
      // Some non-configurable browser internals cannot be redefined; continue walking prototypes.
    }
  };
  const lockChain = (rootObj, prop, value) => {
    let cur = rootObj;
    while (cur && cur !== Object.prototype) {
      if (Object.prototype.hasOwnProperty.call(cur, prop)) {
        lockProp(cur, prop, value);
      }
      cur = Object.getPrototypeOf(cur);
    }
    lockProp(rootObj, prop, value);
  };
  lockChain(self, 'fetch', blocked);
  lockChain(self, 'XMLHttpRequest', blockedCtor);
  lockChain(self, 'WebSocket', blockedCtor);
  lockChain(self, 'EventSource', blockedCtor);
  lockChain(self, 'importScripts', blocked);
  if (typeof self.navigator !== 'undefined') {
    lockChain(self.navigator, 'sendBeacon', blocked);
  }

  pyodideReady = instance;
  self.postMessage({ type: 'ready' });
  return instance;
}

self.onmessage = async (event) => {
  const { id, mode, sourceCode, rawInput = '', testCases = [], tolerance = 1e-4 } = event.data || {};
  try {
    const pyodide = await ensurePyodide();
    const startMs = performance.now();

    if (mode === 'script') {
      pyodide.globals.set('__lp_code__', String(sourceCode || ''));
      pyodide.globals.set('__lp_input__', String(rawInput || ''));
      const rawJson = await pyodide.runPythonAsync(`
import io, json, sys, traceback
__stdout = io.StringIO()
__stderr = io.StringIO()
__old_out, __old_err, __old_in = sys.stdout, sys.stderr, sys.stdin
sys.stdout, sys.stderr, sys.stdin = __stdout, __stderr, io.StringIO(__lp_input__)
__ok = True
__err = ""
try:
    __ns = {"__name__": "__main__"}
    exec(compile(__lp_code__, "practice.py", "exec"), __ns)
    if "solve" in __ns and callable(__ns["solve"]):
        __ret = __ns["solve"](__lp_input__)
        if __ret is not None and not __stdout.getvalue().strip():
            print(__ret)
except Exception:
    __ok = False
    __err = traceback.format_exc(limit=8)
finally:
    sys.stdout, sys.stderr, sys.stdin = __old_out, __old_err, __old_in
json.dumps({
    "ok": __ok,
    "stdout": __stdout.getvalue()[:65536],
    "stderr": __stderr.getvalue()[:65536],
    "error": __err[:8192],
})
`);
      const parsed = JSON.parse(rawJson);
      self.postMessage({
        type: 'result',
        id,
        mode,
        ok: parsed.ok,
        stdout: parsed.stdout,
        stderr: parsed.stderr,
        error: parsed.error,
        runtimeMs: Math.round(performance.now() - startMs),
      });
      return;
    }

    // mode === 'tests' (visible practice tests only; NEVER hidden tests)
    pyodide.globals.set('__lp_code__', String(sourceCode || ''));
    pyodide.globals.set('__lp_cases__', JSON.stringify(testCases || []));
    pyodide.globals.set('__lp_tol__', Number(tolerance) || 1e-4);
    const rawJson = await pyodide.runPythonAsync(`
import io, json, math, sys, traceback

def __lp_match(exp, act, tol):
    e = (exp or "").strip().replace("\\r\\n", "\\n")
    a = (act or "").strip().replace("\\r\\n", "\\n")
    if e == a:
        return True
    bmap = {"true": True, "yes": True, "false": False, "no": False}
    el, al = e.lower(), a.lower()
    if el in bmap and al in bmap:
        return bmap[el] == bmap[al]
    try:
        return math.isclose(float(e), float(a), rel_tol=tol, abs_tol=tol)
    except ValueError:
        return False

__cases = json.loads(__lp_cases__)
__results = []
__compile_err = ""
__ns = {"__name__": "__practice__"}
try:
    exec(compile(__lp_code__, "practice.py", "exec"), __ns)
    if "solve" not in __ns or not callable(__ns["solve"]):
        __compile_err = "Function solve(raw_input: str) -> str is required."
except Exception:
    __compile_err = traceback.format_exc(limit=8)

for __idx, __c in enumerate(__cases):
    if __compile_err:
        __results.append({
            "id": __c.get("id", __idx + 1),
            "passed": False,
            "input_data": __c.get("input_data", ""),
            "expected_output": __c.get("expected_output", ""),
            "actual_output": "",
            "error_message": __compile_err[:2000],
            "stderr": "",
            "runtime_ms": 0,
        })
        continue
    __out_buf = io.StringIO()
    __err_buf = io.StringIO()
    __old_out, __old_err = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = __out_buf, __err_buf
    __actual = ""
    __err_msg = ""
    try:
        __res = __ns["solve"](str(__c.get("input_data", "")))
        __actual = "" if __res is None else str(__res).strip()
    except Exception:
        __err_msg = traceback.format_exc(limit=6)
    finally:
        sys.stdout, sys.stderr = __old_out, __old_err
    __exp = str(__c.get("expected_output", ""))
    __ok = (not __err_msg) and __lp_match(__exp, __actual, __lp_tol__)
    __results.append({
        "id": __c.get("id", __idx + 1),
        "passed": __ok,
        "input_data": str(__c.get("input_data", "")),
        "expected_output": __exp,
        "actual_output": __actual[:4000],
        "error_message": __err_msg[:2000],
        "stderr": __err_buf.getvalue()[:2000],
        "runtime_ms": 0,
    })
json.dumps(__results)
`);
    const results = JSON.parse(rawJson);
    const passed = results.filter((r) => r.passed).length;
    self.postMessage({
      type: 'result',
      id,
      mode,
      ok: true,
      results,
      passedTests: passed,
      totalTests: results.length,
      runtimeMs: Math.round(performance.now() - startMs),
    });
  } catch (err) {
    self.postMessage({
      type: 'error',
      id,
      error: err instanceof Error ? err.message : String(err),
    });
  }
};
