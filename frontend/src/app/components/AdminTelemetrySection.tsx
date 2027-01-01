import { Activity, Cpu, Film, ShieldCheck, AlertCircle, MessageSquareQuote } from 'lucide-react';

export interface AdminTelemetry {
  latency_p50_ms: number | null;
  latency_p95_ms: number | null;
  latency_sample_count: number;
  error_rate: number;
  retry_rate: number;
  estimated_token_share: number;
  estimated_cost_usd: number | null;
  cost_disclaimer: string;
  model_breakdown: Array<{
    provider: string;
    model_name: string;
    calls: number;
    error_calls: number;
    input_tokens: number;
    output_tokens: number;
    estimated_calls: number;
    estimated_cost_usd: number | null;
  }>;
  syllabus_review: {
    total: number;
    needs_review_or_rejected: number;
    rejection_rate: number;
    breakdown: Array<{ review_status: string; count: number }>;
  };
  multimedia_jobs: {
    total: number;
    completed: number;
    success_rate: number | null;
    breakdown: Array<{
      job_type: string;
      execution_backend: string;
      status: string;
      count: number;
    }>;
  };
  coding_verification: Array<{ verification_status: string; count: number }>;
  rag: {
    assistant_turns_sampled: number;
    zero_citation_turns: number;
    zero_citation_rate: number | null;
    avg_citations_per_turn: number | null;
  };
}

function pct(val: number | null | undefined): string {
  if (val === null || val === undefined) return '—';
  return `${(val * 100).toFixed(1)}%`;
}

function ms(val: number | null | undefined): string {
  if (val === null || val === undefined) return '—';
  return val >= 1000 ? `${(val / 1000).toFixed(2)}s` : `${val}ms`;
}

/**
 * Engineering Observability Section (Phase D: PQA-20).
 * Surfaces strictly measured MySQL telemetry — never fabricated KPIs.
 * Cost figures are explicitly labeled as list-price estimates only.
 */
export function AdminTelemetrySection({ telemetry }: { telemetry?: AdminTelemetry }) {
  if (!telemetry) return null;

  return (
    <section className="space-y-4 mb-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
          <Activity className="w-4 h-4 text-indigo-600" /> AI Reliability, Latency &amp; Cost Telemetry
        </h2>
        <span className="text-[11px] text-slate-500">
          {telemetry.latency_sample_count} latency samples recorded
        </span>
      </div>

      {/* KPI Tiles */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        <div className="bg-white border border-slate-200 rounded-xl p-4">
          <p className="text-[11px] uppercase tracking-wider font-semibold text-slate-500">Latency p50 / p95</p>
          <p className="text-xl font-bold text-slate-900 mt-1">
            {ms(telemetry.latency_p50_ms)} / {ms(telemetry.latency_p95_ms)}
          </p>
          <p className="text-[11px] text-slate-500 mt-0.5">Measured provider round-trips</p>
        </div>
        <div className="bg-white border border-slate-200 rounded-xl p-4">
          <p className="text-[11px] uppercase tracking-wider font-semibold text-slate-500 flex items-center gap-1">
            <AlertCircle className="w-3.5 h-3.5 text-amber-600" /> Error / Retry Rate
          </p>
          <p className="text-xl font-bold text-slate-900 mt-1">
            {pct(telemetry.error_rate)} / {pct(telemetry.retry_rate)}
          </p>
          <p className="text-[11px] text-slate-500 mt-0.5">Est. token share: {pct(telemetry.estimated_token_share)}</p>
        </div>
        <div className="bg-white border border-slate-200 rounded-xl p-4">
          <p className="text-[11px] uppercase tracking-wider font-semibold text-slate-500 flex items-center gap-1">
            <ShieldCheck className="w-3.5 h-3.5 text-emerald-600" /> Syllabus Rejection
          </p>
          <p className="text-xl font-bold text-slate-900 mt-1">{pct(telemetry.syllabus_review.rejection_rate)}</p>
          <p className="text-[11px] text-slate-500 mt-0.5">
            {telemetry.syllabus_review.needs_review_or_rejected}/{telemetry.syllabus_review.total} flagged
          </p>
        </div>
        <div className="bg-white border border-slate-200 rounded-xl p-4">
          <p className="text-[11px] uppercase tracking-wider font-semibold text-slate-500 flex items-center gap-1">
            <Cpu className="w-3.5 h-3.5 text-indigo-600" /> Est. List-Price Spend
          </p>
          <p className="text-xl font-bold text-slate-900 mt-1">
            {telemetry.estimated_cost_usd !== null ? `$${telemetry.estimated_cost_usd.toFixed(4)}` : '—'}
          </p>
          <p className="text-[10px] text-slate-500 mt-0.5">Estimate only · not billed cost</p>
        </div>
      </div>

      {/* Model Breakdown + Sub-panels */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 bg-white border border-slate-200 rounded-xl overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-100 flex items-center justify-between">
            <span className="text-xs font-bold uppercase tracking-wider text-slate-600">Model Token Breakdown</span>
            <span className="text-[10px] text-slate-400">{telemetry.cost_disclaimer}</span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="bg-slate-50 text-slate-500 uppercase text-[10px]">
                <tr>
                  <th className="text-left px-4 py-2">Model</th>
                  <th className="text-right px-3 py-2">Calls</th>
                  <th className="text-right px-3 py-2">Errors</th>
                  <th className="text-right px-3 py-2">Input / Output</th>
                  <th className="text-right px-4 py-2">Est. USD</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {telemetry.model_breakdown.map((m) => (
                  <tr key={`${m.provider}-${m.model_name}`}>
                    <td className="px-4 py-2 font-mono text-slate-800">{m.model_name}</td>
                    <td className="px-3 py-2 text-right text-slate-700">{m.calls}</td>
                    <td className="px-3 py-2 text-right text-slate-700">{m.error_calls}</td>
                    <td className="px-3 py-2 text-right font-mono text-slate-600">
                      {m.input_tokens.toLocaleString()} / {m.output_tokens.toLocaleString()}
                    </td>
                    <td className="px-4 py-2 text-right font-mono text-slate-700">
                      {m.estimated_cost_usd !== null ? `$${m.estimated_cost_usd.toFixed(4)}` : '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="space-y-3">
          <div className="bg-white border border-slate-200 rounded-xl p-4 space-y-2">
            <p className="text-xs font-bold uppercase tracking-wider text-slate-600 flex items-center gap-1.5">
              <Film className="w-3.5 h-3.5 text-amber-600" /> Multimedia Jobs
            </p>
            <p className="text-sm font-semibold text-slate-900">
              {telemetry.multimedia_jobs.completed}/{telemetry.multimedia_jobs.total} completed (
              {pct(telemetry.multimedia_jobs.success_rate)})
            </p>
            {telemetry.multimedia_jobs.breakdown.length > 0 ? (
              <div className="space-y-1 text-[11px] text-slate-600">
                {telemetry.multimedia_jobs.breakdown.slice(0, 6).map((j, i) => (
                  <div key={i} className="flex justify-between">
                    <span>{j.job_type} · {j.execution_backend} · {j.status}</span>
                    <span className="font-semibold">{j.count}</span>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-[11px] text-slate-400">No persisted MultimediaJob rows yet.</p>
            )}
          </div>

          <div className="bg-white border border-slate-200 rounded-xl p-4 space-y-2">
            <p className="text-xs font-bold uppercase tracking-wider text-slate-600 flex items-center gap-1.5">
              <MessageSquareQuote className="w-3.5 h-3.5 text-cyan-600" /> RAG Grounding &amp; Coding
            </p>
            <p className="text-[11px] text-slate-700">
              Zero-citation turns: <strong>{pct(telemetry.rag.zero_citation_rate)}</strong> ({telemetry.rag.zero_citation_turns}/{telemetry.rag.assistant_turns_sampled})
              {telemetry.rag.avg_citations_per_turn !== null && ` · avg ${telemetry.rag.avg_citations_per_turn} citations`}
            </p>
            <div className="flex flex-wrap gap-1.5 pt-1">
              {telemetry.coding_verification.map((c) => (
                <span key={c.verification_status} className="px-2 py-0.5 rounded-full bg-slate-100 text-[10px] font-medium text-slate-700">
                  {c.verification_status}: {c.count}
                </span>
              ))}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
