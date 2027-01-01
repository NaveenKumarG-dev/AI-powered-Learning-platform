import { useCallback, useEffect, useRef, useState } from 'react';

export interface PyodideTestCaseResult {
  id: number | string;
  passed: boolean;
  input_data: string;
  expected_output: string;
  actual_output: string;
  error_message: string;
  stderr: string;
  runtime_ms: number;
}

export interface PyodideRunState {
  running: boolean;
  ready: boolean;
  statusMessage: string | null;
  stdout: string;
  stderr: string;
  error: string | null;
  runtimeMs: number | null;
  testResults: PyodideTestCaseResult[];
  passedTests: number;
  totalTests: number;
  timedOut: boolean;
}

const INITIAL_STATE: PyodideRunState = {
  running: false,
  ready: false,
  statusMessage: null,
  stdout: '',
  stderr: '',
  error: null,
  runtimeMs: null,
  testResults: [],
  passedTests: 0,
  totalTests: 0,
  timedOut: false,
};

const COLD_LOAD_TIMEOUT_MS = 30000; // Cold WASM download + runtime init from pinned CDN
const WARM_TIMEOUT_MS = 5000; // Strict execution timeout killing infinite loops once warm

/**
 * React hook managing an isolated Pyodide Web Worker for browser-side Python practice.
 * Results are strictly unauthoritative practice feedback and never award mastery.
 */
export function usePyodideRunner() {
  const [state, setState] = useState<PyodideRunState>(INITIAL_STATE);
  const workerRef = useRef<Worker | null>(null);
  const timerRef = useRef<number | null>(null);
  const isWarmRef = useRef(false);
  const reqIdRef = useRef(0);

  const clearTimer = useCallback(() => {
    if (timerRef.current !== null) {
      window.clearTimeout(timerRef.current);
      timerRef.current = null;
    }
  }, []);

  const terminateWorker = useCallback(() => {
    clearTimer();
    if (workerRef.current) {
      workerRef.current.terminate();
      workerRef.current = null;
    }
    isWarmRef.current = false;
  }, [clearTimer]);

  const stop = useCallback(() => {
    terminateWorker();
    setState((prev) => ({
      ...prev,
      running: false,
      ready: false,
      statusMessage: 'Execution cancelled.',
    }));
  }, [terminateWorker]);

  useEffect(() => () => terminateWorker(), [terminateWorker]);

  const ensureWorker = useCallback(() => {
    if (workerRef.current) return workerRef.current;
    const w = new Worker('/pyodide-worker.js');
    workerRef.current = w;
    return w;
  }, []);

  const execute = useCallback(
    (payload: Record<string, unknown>) => {
      clearTimer();
      const id = ++reqIdRef.current;
      const w = ensureWorker();

      setState((prev) => ({
        ...prev,
        running: true,
        error: null,
        timedOut: false,
        statusMessage: isWarmRef.current ? 'Running in isolated browser worker...' : 'Loading Python runtime...',
      }));

      const limit = isWarmRef.current ? WARM_TIMEOUT_MS : COLD_LOAD_TIMEOUT_MS;
      timerRef.current = window.setTimeout(() => {
        terminateWorker();
        setState((prev) => ({
          ...prev,
          running: false,
          ready: false,
          timedOut: true,
          statusMessage: null,
          error: `Execution terminated after ${limit / 1000}s (timeout or infinite loop).`,
        }));
      }, limit);

      w.onmessage = (event) => {
        const data = event.data || {};
        if (data.type === 'status') {
          setState((prev) => ({ ...prev, statusMessage: data.message }));
          return;
        }
        if (data.type === 'ready') {
          isWarmRef.current = true;
          clearTimer();
          timerRef.current = window.setTimeout(() => {
            terminateWorker();
            setState((prev) => ({
              ...prev,
              running: false,
              ready: false,
              timedOut: true,
              statusMessage: null,
              error: `Execution terminated after ${WARM_TIMEOUT_MS / 1000}s (timeout or infinite loop).`,
            }));
          }, WARM_TIMEOUT_MS);
          setState((prev) => ({ ...prev, ready: true, statusMessage: 'Running Python...' }));
          return;
        }
        if (data.id !== id) return;
        clearTimer();

        if (data.type === 'error') {
          setState((prev) => ({
            ...prev,
            running: false,
            statusMessage: null,
            error: data.error || 'Browser execution failed.',
          }));
          return;
        }

        if (data.mode === 'script') {
          setState((prev) => ({
            ...prev,
            running: false,
            statusMessage: null,
            stdout: data.stdout || '',
            stderr: data.stderr || '',
            error: data.error || null,
            runtimeMs: data.runtimeMs ?? null,
          }));
        } else {
          setState((prev) => ({
            ...prev,
            running: false,
            statusMessage: null,
            testResults: data.results || [],
            passedTests: data.passedTests || 0,
            totalTests: data.totalTests || 0,
            runtimeMs: data.runtimeMs ?? null,
            error: null,
          }));
        }
      };

      w.onerror = (err) => {
        clearTimer();
        setState((prev) => ({
          ...prev,
          running: false,
          statusMessage: null,
          error: err.message || 'Pyodide worker failed to start.',
        }));
      };

      w.postMessage({ id, ...payload });
    },
    [clearTimer, ensureWorker, terminateWorker]
  );

  const runScript = useCallback(
    (sourceCode: string, rawInput = '') => {
      execute({ mode: 'script', sourceCode, rawInput });
    },
    [execute]
  );

  const runVisibleTests = useCallback(
    (
      sourceCode: string,
      testCases: Array<{ id: number | string; input_data: string; expected_output: string }>,
      tolerance = 1e-4
    ) => {
      execute({ mode: 'tests', sourceCode, testCases, tolerance });
    },
    [execute]
  );

  return { state, runScript, runVisibleTests, stop };
}
