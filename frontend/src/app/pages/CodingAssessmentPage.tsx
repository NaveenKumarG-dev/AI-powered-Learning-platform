import { lazy, Suspense, useEffect, useMemo, useState } from 'react';
import { useNavigate, useParams } from 'react-router';
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  Code2,
  History,
  Lightbulb,
  Loader2,
  Play,
  RotateCcw,
  Send,
  ShieldCheck,
  Square,
  Terminal,
  XCircle,
} from 'lucide-react';
import { codingAPI } from '../../services/api';
import type { CodingProblem, CodeSubmission } from '../../types/api';
import { usePyodideRunner } from '../../hooks/usePyodideRunner';
import { Button } from '../components/ui/button';

const Editor = lazy(() => import('@monaco-editor/react'));

const STATUS_BADGES: Record<string, { label: string; cls: string }> = {
  verified: { label: 'Sandbox Verified', cls: 'bg-emerald-50 text-emerald-800 border-emerald-200' },
  oracle_verified: { label: 'Oracle Verified', cls: 'bg-teal-50 text-teal-800 border-teal-200' },
  static_checked: { label: 'Static Checked (Practice)', cls: 'bg-amber-50 text-amber-800 border-amber-300' },
  unverified: { label: 'Unverified Practice', cls: 'bg-amber-50 text-amber-800 border-amber-300' },
  invalid: { label: 'Invalid Fixture', cls: 'bg-rose-50 text-rose-800 border-rose-300' },
  draft: { label: 'Draft', cls: 'bg-neutral-100 text-neutral-700 border-neutral-300' },
};

export default function CodingAssessmentPage() {
  const navigate = useNavigate();
  const { enrollmentId, moduleIndex, topicIndex, problemId } = useParams();
  const eId = enrollmentId || null;
  const pId = problemId || null;
  const draftKey = pId ? `lp_code_draft:${pId}` : '';

  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [problem, setProblem] = useState<CodingProblem | null>(null);
  const [code, setCode] = useState('');
  const [stdinText, setStdinText] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [sandboxDisabled, setSandboxDisabled] = useState(false);
  const [submission, setSubmission] = useState<CodeSubmission | null>(null);
  const [history, setHistory] = useState<CodeSubmission[]>([]);
  const [hintsShown, setHintsShown] = useState(0);
  const [showExplanation, setShowExplanation] = useState(false);
  const [activeOutputTab, setActiveOutputTab] = useState<'tests' | 'console' | 'history'>('tests');

  const pyodide = usePyodideRunner();

  useEffect(() => {
    if (!pId) {
      setError('Invalid coding assessment id');
      setLoading(false);
      return;
    }

    const load = async () => {
      setLoading(true);
      setError(null);
      try {
        const data = await codingAPI.getProblem(pId);
        setProblem(data);
        let savedDraft = '';
        try {
          savedDraft = draftKey ? localStorage.getItem(draftKey) || '' : '';
        } catch {
          savedDraft = '';
        }
        setCode(savedDraft || data.starter_code || 'def solve(raw_input: str) -> str:\n    return ""\n');
        setStdinText(data.test_cases?.[0]?.input_data || '');
        codingAPI.getSubmissionHistory(pId).then((res) => setHistory(res.submissions || [])).catch(() => undefined);
      } catch (err: any) {
        setError(err?.response?.data?.error || err?.message || 'Failed to load coding assessment');
      } finally {
        setLoading(false);
      }
    };

    load();
  }, [pId, draftKey]);

  const handleCodeChange = (next: string) => {
    setCode(next);
    if (draftKey) {
      try {
        localStorage.setItem(draftKey, next);
      } catch {
        // Ignore storage quota errors
      }
    }
  };

  const handleReset = () => {
    const starter = problem?.starter_code || '';
    setCode(starter);
    if (draftKey) {
      try {
        localStorage.removeItem(draftKey);
      } catch {
        // Ignore
      }
    }
  };

  const handlePracticeTests = () => {
    if (!problem || !code.trim()) return;
    setActiveOutputTab('tests');
    pyodide.runVisibleTests(code, problem.test_cases || [], problem.floating_point_tolerance ?? 1e-4);
  };

  const handlePracticeConsole = () => {
    if (!code.trim()) return;
    setActiveOutputTab('console');
    pyodide.runScript(code, stdinText);
  };

  const handleAuthoritativeSubmit = async () => {
    if (!eId || !pId || !code.trim()) {
      setError('Enrollment, problem, and source code are required');
      return;
    }

    setSubmitting(true);
    setError(null);
    setSandboxDisabled(false);
    try {
      const result = await codingAPI.submitCode({
        enrollment_id: eId,
        problem_id: pId,
        source_code: code,
        language: 'python',
      });
      setSubmission(result.submission);
      setHistory((prev) => [result.submission, ...prev]);
      setActiveOutputTab('history');
    } catch (err: any) {
      if (err?.response?.status === 503 || err?.response?.status === 409) {
        setSandboxDisabled(true);
        setError(
          err?.response?.data?.error ||
            'Authoritative backend grading requires the isolated Docker sandbox and a verified problem.'
        );
      } else {
        setError(err?.response?.data?.error || err?.message || 'Failed to submit solution');
      }
    } finally {
      setSubmitting(false);
    }
  };

  const verificationStatus = problem?.verification_status ?? (problem?.is_verified ? 'verified' : 'unverified');
  const badge = STATUS_BADGES[verificationStatus] || STATUS_BADGES.unverified;
  const isSandboxVerified = verificationStatus === 'verified';
  const isOracleVerified = verificationStatus === 'oracle_verified';

  const testResults = useMemo(() => pyodide.state.testResults, [pyodide.state.testResults]);

  const backPath =
    eId !== null && moduleIndex !== undefined && topicIndex !== undefined
      ? `/course/${eId}/module/${moduleIndex}/topic/${topicIndex}`
      : '/modules';

  return (
    <div className="min-h-screen bg-[#faf8f4] p-4 sm:p-6">
      <div className="max-w-7xl mx-auto space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Button variant="outline" onClick={() => navigate(backPath)} className="gap-2 bg-white">
            <ArrowLeft className="w-4 h-4" />
            Back to Topic
          </Button>
          <div className="text-xs text-neutral-600 flex flex-wrap items-center gap-2">
            {problem?.concept_slug && (
              <span className="px-2 py-0.5 rounded-full bg-neutral-100 border border-neutral-200 font-medium">
                Concept: {problem.concept_slug}
              </span>
            )}
            <span className={`px-2.5 py-0.5 rounded-full border font-medium ${badge.cls}`}>{badge.label}</span>
            <span className="px-2.5 py-0.5 rounded-full bg-blue-50 text-blue-800 border border-blue-200 font-medium">
              Browser Practice (Unauthoritative)
            </span>
          </div>
        </div>

        {problem && !isSandboxVerified && (
          <div
            className={`rounded-xl border p-4 text-sm flex items-start gap-3 ${
              isOracleVerified
                ? 'border-teal-200 bg-teal-50/80 text-teal-950'
                : 'border-amber-300 bg-amber-50 text-amber-900'
            }`}
          >
            {isOracleVerified ? (
              <ShieldCheck className="w-5 h-5 text-teal-700 shrink-0 mt-0.5" />
            ) : (
              <AlertCircle className="w-5 h-5 text-amber-700 shrink-0 mt-0.5" />
            )}
            <div className="space-y-1">
              <p className="font-semibold">
                {isOracleVerified
                  ? `Oracle-verified tests (${problem.oracle_key}) • Browser practice enabled`
                  : 'Unverified AI-generated practice material'}
              </p>
              <p className="text-xs leading-relaxed opacity-90">
                Use the isolated in-browser Python runner (Pyodide Web Worker) for instant practice feedback.
                Browser-side execution <strong>never</strong> counts toward authoritative grades or concept mastery.
                {problem.verification_notes ? ` ${problem.verification_notes}` : ''}
              </p>
            </div>
          </div>
        )}

        {loading ? (
          <div className="bg-white rounded-2xl border border-neutral-200 p-12 flex items-center justify-center">
            <Loader2 className="w-7 h-7 animate-spin text-neutral-700" />
          </div>
        ) : error && !problem ? (
          <div className="bg-white rounded-2xl border border-red-200 p-6 text-red-700">{error}</div>
        ) : problem ? (
          <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
            {/* Left: Problem Statement, Examples, Hints */}
            <section className="bg-white rounded-2xl border border-neutral-200 p-5 sm:p-6 space-y-5">
              <div className="flex items-start gap-3">
                <div className="w-10 h-10 rounded-xl bg-neutral-900 text-white flex items-center justify-center shrink-0">
                  <Code2 className="w-5 h-5" />
                </div>
                <div>
                  <h1 className="text-xl sm:text-2xl font-semibold text-neutral-900">{problem.title}</h1>
                  <p className="text-xs text-neutral-500 capitalize mt-0.5">
                    Difficulty: {problem.difficulty} • Language: Python • Draft auto-saved locally
                  </p>
                </div>
              </div>

              <div>
                <h2 className="text-xs font-semibold uppercase tracking-wider text-neutral-500 mb-2">Problem</h2>
                <p className="text-sm text-neutral-800 whitespace-pre-wrap leading-relaxed">{problem.problem_statement}</p>
              </div>

              {problem.examples && problem.examples.length > 0 && (
                <div className="space-y-2">
                  <h2 className="text-xs font-semibold uppercase tracking-wider text-neutral-500">Examples</h2>
                  {problem.examples.map((ex, i) => (
                    <div key={i} className="rounded-lg border border-neutral-200 bg-neutral-50 p-3 text-xs space-y-1">
                      <p><span className="font-semibold">Input:</span> <code>{ex.input_data}</code></p>
                      <p><span className="font-semibold">Output:</span> <code>{ex.output_data}</code></p>
                      {ex.explanation && <p className="text-neutral-600">{ex.explanation}</p>}
                    </div>
                  ))}
                </div>
              )}

              {problem.constraints && Object.keys(problem.constraints).length > 0 && (
                <div>
                  <h2 className="text-xs font-semibold uppercase tracking-wider text-neutral-500 mb-2">Constraints</h2>
                  <pre className="bg-neutral-50 border border-neutral-200 rounded-lg p-3 text-xs text-neutral-700 overflow-x-auto">
                    <code>{JSON.stringify(problem.constraints, null, 2)}</code>
                  </pre>
                </div>
              )}

              {problem.test_cases?.length > 0 && (
                <div>
                  <h2 className="text-xs font-semibold uppercase tracking-wider text-neutral-500 mb-2">
                    Visible Sample Tests ({problem.test_cases.length})
                  </h2>
                  <div className="space-y-2">
                    {problem.test_cases.map((test, idx) => (
                      <div key={test.id} className="rounded-lg border border-neutral-200 p-3 bg-white text-xs space-y-1">
                        <p className="text-neutral-500 font-semibold">Case {idx + 1}</p>
                        <p><span className="font-semibold">Input:</span> <code>{test.input_data || '(empty)'}</code></p>
                        <p><span className="font-semibold">Expected:</span> <code>{test.expected_output || '(empty)'}</code></p>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {problem.hints && problem.hints.length > 0 && (
                <div className="space-y-2 pt-2 border-t border-neutral-100">
                  <div className="flex items-center justify-between">
                    <h2 className="text-xs font-semibold uppercase tracking-wider text-amber-800 flex items-center gap-1.5">
                      <Lightbulb className="w-3.5 h-3.5" /> Progressive Hints
                    </h2>
                    {hintsShown < problem.hints.length && (
                      <button
                        type="button"
                        onClick={() => setHintsShown((h) => h + 1)}
                        className="text-xs font-medium text-amber-800 underline underline-offset-2"
                      >
                        Reveal hint {hintsShown + 1}/{problem.hints.length}
                      </button>
                    )}
                  </div>
                  {problem.hints.slice(0, hintsShown).map((hint, idx) => (
                    <div key={idx} className="rounded-lg bg-amber-50 border border-amber-200 px-3 py-2 text-xs text-amber-950">
                      <span className="font-semibold mr-1">Hint {idx + 1}:</span> {hint}
                    </div>
                  ))}
                </div>
              )}

              {problem.explanation && (
                <div className="pt-1">
                  <button
                    type="button"
                    onClick={() => setShowExplanation((s) => !s)}
                    className="text-xs font-medium text-neutral-600 hover:text-neutral-900 underline underline-offset-2"
                  >
                    {showExplanation ? 'Hide concept explanation' : 'Show concept explanation'}
                  </button>
                  {showExplanation && (
                    <p className="mt-2 rounded-lg bg-neutral-50 border border-neutral-200 p-3 text-xs text-neutral-800 leading-relaxed">
                      {problem.explanation}
                    </p>
                  )}
                </div>
              )}
            </section>

            {/* Right: Monaco Editor + Isolated Pyodide Worker + Output Tabs */}
            <section className="bg-white rounded-2xl border border-neutral-200 p-5 sm:p-6 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-sm font-semibold text-neutral-900">Python Practice Workspace</h2>
                <div className="flex flex-wrap items-center gap-2">
                  <Button variant="outline" size="sm" onClick={handleReset} className="gap-1.5">
                    <RotateCcw className="w-3.5 h-3.5" /> Reset
                  </Button>
                  {pyodide.state.running ? (
                    <Button variant="destructive" size="sm" onClick={pyodide.stop} className="gap-1.5">
                      <Square className="w-3.5 h-3.5" /> Stop
                    </Button>
                  ) : (
                    <>
                      <Button variant="outline" size="sm" onClick={handlePracticeConsole} disabled={!code.trim()} className="gap-1.5">
                        <Terminal className="w-3.5 h-3.5" /> Run Input
                      </Button>
                      <Button size="sm" onClick={handlePracticeTests} disabled={!code.trim()} className="gap-1.5 bg-neutral-900 hover:bg-neutral-800">
                        <Play className="w-3.5 h-3.5" /> Run Visible Tests
                      </Button>
                    </>
                  )}
                </div>
              </div>

              <div className="rounded-xl border border-neutral-300 overflow-hidden">
                <Suspense
                  fallback={
                    <div className="h-[340px] flex items-center justify-center bg-neutral-900 text-neutral-300 text-xs">
                      Loading code editor…
                    </div>
                  }
                >
                  <Editor
                    height="340px"
                    defaultLanguage="python"
                    language="python"
                    theme="vs-dark"
                    value={code}
                    onChange={(value) => handleCodeChange(value ?? '')}
                    options={{
                      minimap: { enabled: false },
                      fontSize: 14,
                      lineHeight: 22,
                      tabSize: 4,
                      insertSpaces: true,
                      automaticLayout: true,
                      scrollBeyondLastLine: false,
                      wordWrap: 'on',
                    }}
                  />
                </Suspense>
              </div>

              {/* Stdin + Authoritative Submit */}
              <div className="flex flex-col gap-3">
                <div>
                  <label className="block text-[11px] font-semibold text-neutral-500 uppercase tracking-wider mb-1">
                    Custom Input (stdin)
                  </label>
                  <textarea
                    value={stdinText}
                    onChange={(e) => setStdinText(e.target.value)}
                    rows={2}
                    placeholder="Enter input for solve(raw_input)..."
                    className="w-full rounded-lg border border-neutral-300 px-3 py-1.5 text-xs font-mono focus:outline-none focus:ring-2 focus:ring-neutral-900/20"
                  />
                </div>
                <div className="flex flex-col gap-1.5">
                  <Button
                    onClick={handleAuthoritativeSubmit}
                    disabled={submitting || !code.trim()}
                    variant="outline"
                    className="w-full gap-2 border-neutral-300 whitespace-normal h-auto py-2"
                  >
                    {submitting ? <Loader2 className="w-4 h-4 animate-spin shrink-0" /> : <Send className="w-4 h-4 shrink-0" />}
                    Submit for Authoritative Grade (Docker)
                  </Button>
                  <p className="text-[10px] text-neutral-500 text-center">
                    Only server-side Docker grading on verified problems updates concept mastery.
                  </p>
                </div>
              </div>

              {pyodide.state.statusMessage && (
                <p className="text-xs text-neutral-600 flex items-center gap-2">
                  {pyodide.state.running && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                  {pyodide.state.statusMessage}
                </p>
              )}

              {error && (
                <div
                  className={`rounded-lg border p-3 text-xs flex items-start gap-2 ${
                    sandboxDisabled ? 'border-amber-200 bg-amber-50 text-amber-900' : 'border-red-200 bg-red-50 text-red-700'
                  }`}
                >
                  <AlertCircle className="w-4 h-4 mt-0.5 shrink-0" />
                  <span>{error}</span>
                </div>
              )}

              {/* Output Tabs */}
              <div className="rounded-xl border border-neutral-200 overflow-hidden">
                <div className="flex border-b border-neutral-200 bg-neutral-50 text-xs font-semibold">
                  <button
                    type="button"
                    onClick={() => setActiveOutputTab('tests')}
                    className={`flex-1 py-2 ${activeOutputTab === 'tests' ? 'bg-white text-neutral-900 border-b-2 border-neutral-900' : 'text-neutral-500'}`}
                  >
                    Practice Tests {pyodide.state.totalTests > 0 ? `(${pyodide.state.passedTests}/${pyodide.state.totalTests})` : ''}
                  </button>
                  <button
                    type="button"
                    onClick={() => setActiveOutputTab('console')}
                    className={`flex-1 py-2 ${activeOutputTab === 'console' ? 'bg-white text-neutral-900 border-b-2 border-neutral-900' : 'text-neutral-500'}`}
                  >
                    Console Output
                  </button>
                  <button
                    type="button"
                    onClick={() => setActiveOutputTab('history')}
                    className={`flex-1 py-2 flex items-center justify-center gap-1 ${activeOutputTab === 'history' ? 'bg-white text-neutral-900 border-b-2 border-neutral-900' : 'text-neutral-500'}`}
                  >
                    <History className="w-3.5 h-3.5" /> History ({history.length})
                  </button>
                </div>

                <div className="p-4 max-h-72 overflow-y-auto text-xs space-y-2">
                  {activeOutputTab === 'tests' && (
                    pyodide.state.error ? (
                      <pre className="rounded bg-rose-50 border border-rose-200 p-3 text-rose-900 whitespace-pre-wrap">{pyodide.state.error}</pre>
                    ) : testResults.length === 0 ? (
                      <p className="text-neutral-500">Click &ldquo;Run Visible Tests&rdquo; to execute your code safely inside the isolated Pyodide Web Worker.</p>
                    ) : (
                      <>
                        <div className="flex items-center justify-between text-neutral-600 pb-1">
                          <span className="font-semibold">
                            {pyodide.state.passedTests}/{pyodide.state.totalTests} visible tests passed (browser practice)
                          </span>
                          {pyodide.state.runtimeMs !== null && <span>{pyodide.state.runtimeMs} ms</span>}
                        </div>
                        {testResults.map((t, idx) => (
                          <div
                            key={`${t.id}-${idx}`}
                            className={`rounded-lg border p-2.5 space-y-1 ${t.passed ? 'border-emerald-200 bg-emerald-50/70' : 'border-rose-200 bg-rose-50/70'}`}
                          >
                            <p className="font-semibold flex items-center gap-1.5">
                              {t.passed ? <CheckCircle2 className="w-3.5 h-3.5 text-emerald-700" /> : <XCircle className="w-3.5 h-3.5 text-rose-700" />}
                              Case {idx + 1}: {t.passed ? 'Passed' : 'Failed'}
                            </p>
                            <p><span className="font-semibold">Expected:</span> <code>{t.expected_output}</code></p>
                            <p><span className="font-semibold">Actual:</span> <code>{t.actual_output || '(empty)'}</code></p>
                            {t.error_message && (
                              <pre className="mt-1 p-2 rounded bg-rose-100 text-rose-900 whitespace-pre-wrap">{t.error_message}</pre>
                            )}
                          </div>
                        ))}
                      </>
                    )
                  )}

                  {activeOutputTab === 'console' && (
                    <div className="space-y-2">
                      {pyodide.state.runtimeMs !== null && <p className="text-neutral-500">Completed in {pyodide.state.runtimeMs} ms (isolated worker)</p>}
                      <div>
                        <p className="font-semibold text-neutral-600 mb-1">stdout</p>
                        <pre className="rounded bg-neutral-900 text-neutral-100 p-3 min-h-[56px] whitespace-pre-wrap">{pyodide.state.stdout || '(no output)'}</pre>
                      </div>
                      {(pyodide.state.stderr || pyodide.state.error) && (
                        <div>
                          <p className="font-semibold text-rose-700 mb-1">stderr / error</p>
                          <pre className="rounded bg-rose-50 border border-rose-200 text-rose-900 p-3 whitespace-pre-wrap">
                            {[pyodide.state.stderr, pyodide.state.error].filter(Boolean).join('\n')}
                          </pre>
                        </div>
                      )}
                    </div>
                  )}

                  {activeOutputTab === 'history' && (
                    history.length === 0 ? (
                      <p className="text-neutral-500">No backend submissions recorded yet.</p>
                    ) : (
                      history.map((sub) => (
                        <div key={sub.id} className="rounded-lg border border-neutral-200 p-2.5 flex items-center justify-between gap-2">
                          <div>
                            <p className="font-semibold capitalize">{sub.status}</p>
                            <p className="text-neutral-500">{sub.passed_tests}/{sub.total_tests} tests ({sub.score_percent}%)</p>
                          </div>
                          <span className="text-[11px] text-neutral-400">{new Date(sub.submitted_at).toLocaleString()}</span>
                        </div>
                      ))
                    )
                  )}
                </div>
              </div>

              {submission && (
                <p className="text-[11px] text-neutral-500">
                  Latest submission status: <strong>{submission.status}</strong> ({submission.score_percent}%).
                </p>
              )}
            </section>
          </div>
        ) : null}
      </div>
    </div>
  );
}
