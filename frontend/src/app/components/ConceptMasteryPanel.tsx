import { Brain, AlertTriangle, CheckCircle2, Clock, Sparkles } from 'lucide-react';
import type { ConceptMasteryState, LearnerConceptMasteryItem } from '../../types/api';
import { cn } from './ui/utils';

const STATE_META: Record<ConceptMasteryState, { label: string; badge: string; bar: string }> = {
  mastered: { label: 'Mastered', badge: 'bg-emerald-50 text-emerald-800 border-emerald-200', bar: 'bg-emerald-600' },
  proficient: { label: 'Proficient', badge: 'bg-blue-50 text-blue-800 border-blue-200', bar: 'bg-blue-600' },
  developing: { label: 'Developing', badge: 'bg-amber-50 text-amber-800 border-amber-200', bar: 'bg-amber-500' },
  needs_reinforcement: { label: 'Needs Reinforcement', badge: 'bg-rose-50 text-rose-800 border-rose-200', bar: 'bg-rose-500' },
  attempted: { label: 'Attempted', badge: 'bg-neutral-100 text-neutral-700 border-neutral-300', bar: 'bg-neutral-500' },
  not_assessed: { label: 'Not Assessed', badge: 'bg-neutral-50 text-neutral-500 border-neutral-200', bar: 'bg-neutral-300' },
};

interface ConceptMasteryPanelProps {
  concepts: LearnerConceptMasteryItem[];
  title?: string;
  compact?: boolean;
  onAskTutor?: (conceptTitle: string) => void;
}

export function ConceptMasteryPanel({
  concepts,
  title = 'Concept Mastery Profile',
  compact = false,
  onAskTutor,
}: ConceptMasteryPanelProps) {
  if (!concepts || concepts.length === 0) {
    return (
      <div className="surface-card p-6 text-center text-sm text-neutral-500">
        <Brain className="w-8 h-8 mx-auto mb-2 text-neutral-300" />
        Complete a diagnostic assessment or topic quiz to initialize your concept-level mastery profile.
      </div>
    );
  }

  return (
    <div className="surface-card p-5 sm:p-6 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-semibold text-neutral-900 flex items-center gap-2">
          <Brain className="w-5 h-5 text-neutral-700" />
          {title}
        </h2>
        <span className="text-xs text-neutral-500">
          Heuristic mastery estimate • Evidence-backed & server-authoritative
        </span>
      </div>

      <div className={cn('grid gap-3', compact ? 'grid-cols-1' : 'grid-cols-1 md:grid-cols-2')}>
        {concepts.map((item) => {
          const meta = STATE_META[item.state] || STATE_META.not_assessed;
          return (
            <div
              key={item.concept_id}
              className="rounded-xl border border-neutral-200 bg-white p-4 space-y-2.5"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <p className="text-sm font-semibold text-neutral-900 truncate">{item.title}</p>
                  <p className="text-[11px] text-neutral-500 capitalize">
                    {item.difficulty} • {item.evidence_count} evidence item{item.evidence_count === 1 ? '' : 's'}
                  </p>
                </div>
                <span className={cn('px-2 py-0.5 rounded-full text-[11px] font-medium border shrink-0', meta.badge)}>
                  {meta.label}
                </span>
              </div>

              <div className="space-y-1">
                <div className="flex items-center justify-between text-xs text-neutral-600">
                  <span>Score: {Math.round(item.mastery_score)}%</span>
                  <span>Confidence: {Math.round(item.confidence * 100)}%</span>
                </div>
                <div className="w-full h-2 bg-neutral-100 rounded-full overflow-hidden">
                  <div
                    className={cn('h-full rounded-full transition-all', meta.bar)}
                    style={{ width: `${Math.max(0, Math.min(100, item.mastery_score))}%` }}
                  />
                </div>
              </div>

              <p className="text-xs text-neutral-600 leading-relaxed">{item.explanation_summary}</p>

              <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                <div className="flex flex-wrap items-center gap-2 text-[11px]">
                  {item.contradiction_flag && (
                    <span className="inline-flex items-center gap-1 text-amber-800 bg-amber-50 border border-amber-200 px-2 py-0.5 rounded-full">
                      <AlertTriangle className="w-3 h-3" /> Mixed evidence
                    </span>
                  )}
                  {item.is_due_for_review && (
                    <span className="inline-flex items-center gap-1 text-blue-800 bg-blue-50 border border-blue-200 px-2 py-0.5 rounded-full">
                      <Clock className="w-3 h-3" /> Review due
                    </span>
                  )}
                  {item.state === 'mastered' && !item.is_due_for_review && (
                    <span className="inline-flex items-center gap-1 text-emerald-700">
                      <CheckCircle2 className="w-3 h-3" /> Retention scheduled
                    </span>
                  )}
                </div>
                {onAskTutor && (
                  <button
                    type="button"
                    onClick={() => onAskTutor(item.title)}
                    className="inline-flex items-center gap-1 text-xs font-medium text-neutral-800 hover:text-neutral-950 underline underline-offset-2"
                  >
                    <Sparkles className="w-3 h-3" /> Ask Tutor
                  </button>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
