import { useState } from 'react';
import { CheckCircle2, XCircle, Lightbulb, MessageCircleQuestion, BookOpenCheck, ChevronDown, ChevronUp } from 'lucide-react';
import type { DynamicScriptBlock } from '../../services/api';
import { MarkdownRenderer } from '../../components/MarkdownRenderer';
import { cn } from './ui/utils';

interface InteractiveGuidePanelProps {
  title: string;
  overview?: string;
  blocks: DynamicScriptBlock[];
}

/**
 * Strongly typed interactive study guide renderer (Phase B: PQA-11).
 * Renders discriminated blocks (`worked_example`, `concept_check`, `hint_step`, `reflection`)
 * with real interactive controls and zero fake video/code/mind-map stubs.
 */
export function InteractiveGuidePanel({ title, overview, blocks }: InteractiveGuidePanelProps) {
  const [selectedByBlock, setSelectedByBlock] = useState<Record<number, number>>({});
  const [revealedHintsByBlock, setRevealedHintsByBlock] = useState<Record<number, number>>({});
  const [showSolutionByBlock, setShowSolutionByBlock] = useState<Record<number, boolean>>({});

  return (
    <div className="p-4 sm:p-8 space-y-5">
      <div className="border-b border-neutral-200 pb-4">
        <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-neutral-500 mb-1">
          <BookOpenCheck className="w-3.5 h-3.5" />
          Interactive Study Guide
        </span>
        <h2 className="text-xl font-semibold text-neutral-900">{title}</h2>
        {overview && <p className="text-sm text-neutral-600 mt-1">{overview}</p>}
      </div>

      <div className="space-y-4">
        {blocks.map((block, idx) => {
          if (block.type === 'worked_example') {
            return (
              <section key={idx} className="rounded-xl border border-neutral-200 bg-white p-4 sm:p-5 space-y-3">
                <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-blue-700">
                  <BookOpenCheck className="w-4 h-4" />
                  Worked Example
                </div>
                <p className="text-sm font-medium text-neutral-900">{block.prompt}</p>
                <div className="rounded-lg bg-[#faf8f4] border border-neutral-200 p-3 text-sm">
                  <MarkdownRenderer content={block.problem || ''} compact />
                </div>
                <ol className="space-y-2 list-decimal list-inside text-sm text-neutral-800">
                  {(block.steps || []).map((step, sIdx) => (
                    <li key={sIdx} className="leading-relaxed [&_.markdown-content]:inline [&_.markdown-content_p]:inline">
                      <MarkdownRenderer content={step} compact />
                    </li>
                  ))}
                </ol>
                {block.takeaway && (
                  <p className="text-xs font-medium text-emerald-800 bg-emerald-50 border border-emerald-200 rounded-lg px-3 py-2">
                    Key takeaway: {block.takeaway}
                  </p>
                )}
              </section>
            );
          }

          if (block.type === 'concept_check') {
            const chosen = selectedByBlock[idx];
            const answered = chosen !== undefined;
            const isCorrect = answered && chosen === block.correct_answer_index;
            return (
              <section key={idx} className="rounded-xl border border-neutral-200 bg-white p-4 sm:p-5 space-y-3">
                <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-purple-700">
                  <CheckCircle2 className="w-4 h-4" />
                  Quick Concept Check
                </div>
                <div className="text-sm font-medium text-neutral-900">
                  <MarkdownRenderer content={block.question || block.prompt} compact />
                </div>
                <div className="space-y-2">
                  {(block.options || []).map((opt, oIdx) => (
                    <button
                      key={oIdx}
                      type="button"
                      onClick={() => setSelectedByBlock((prev) => ({ ...prev, [idx]: oIdx }))}
                      className={cn(
                        'w-full text-left px-3 py-2 rounded-lg text-sm border transition-colors',
                        chosen === oIdx
                          ? isCorrect
                            ? 'bg-emerald-50 border-emerald-400 text-emerald-900 font-medium'
                            : 'bg-rose-50 border-rose-400 text-rose-900 font-medium'
                          : 'bg-neutral-50 border-neutral-200 text-neutral-800 hover:bg-neutral-100'
                      )}
                    >
                      <span className="font-semibold mr-2">{String.fromCharCode(65 + oIdx)}.</span>
                      {opt}
                    </button>
                  ))}
                </div>
                {answered && (
                  <div
                    className={cn(
                      'rounded-lg px-3 py-2 text-xs flex items-start gap-2 border',
                      isCorrect
                        ? 'bg-emerald-50 border-emerald-200 text-emerald-900'
                        : 'bg-amber-50 border-amber-200 text-amber-900'
                    )}
                  >
                    {isCorrect ? (
                      <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5 text-emerald-600" />
                    ) : (
                      <XCircle className="w-4 h-4 shrink-0 mt-0.5 text-amber-600" />
                    )}
                    <span>
                      <strong>{isCorrect ? 'Correct!' : 'Not quite — review why:'}</strong>{' '}
                      {block.explanation || 'Compare each option against the worked example above.'}
                    </span>
                  </div>
                )}
              </section>
            );
          }

          if (block.type === 'hint_step') {
            const hints = block.hints || [];
            const shown = revealedHintsByBlock[idx] ?? 0;
            const solOpen = !!showSolutionByBlock[idx];
            return (
              <section key={idx} className="rounded-xl border border-neutral-200 bg-white p-4 sm:p-5 space-y-3">
                <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-amber-700">
                  <Lightbulb className="w-4 h-4" />
                  Guided Hint Challenge
                </div>
                <div className="text-sm font-medium text-neutral-900">
                  <MarkdownRenderer content={block.challenge || block.prompt} compact />
                </div>
                {hints.slice(0, shown).map((hint, hIdx) => (
                  <div key={hIdx} className="rounded-lg bg-amber-50 border border-amber-200 px-3 py-2 text-xs text-amber-950 flex items-start gap-1">
                    <span className="font-semibold shrink-0">Hint {hIdx + 1}:</span>
                    <div className="[&_.markdown-content_p]:inline"><MarkdownRenderer content={hint} compact /></div>
                  </div>
                ))}
                <div className="flex flex-wrap gap-2">
                  {shown < hints.length && (
                    <button
                      type="button"
                      onClick={() => setRevealedHintsByBlock((prev) => ({ ...prev, [idx]: shown + 1 }))}
                      className="px-3 py-1.5 rounded-lg border border-amber-300 bg-amber-50 text-xs font-medium text-amber-900 hover:bg-amber-100"
                    >
                      Reveal Hint {shown + 1}/{hints.length}
                    </button>
                  )}
                  {block.solution_summary && (
                    <button
                      type="button"
                      onClick={() => setShowSolutionByBlock((prev) => ({ ...prev, [idx]: !solOpen }))}
                      className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-neutral-300 bg-white text-xs font-medium text-neutral-800 hover:bg-neutral-50"
                    >
                      {solOpen ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                      {solOpen ? 'Hide Solution' : 'Show Solution'}
                    </button>
                  )}
                </div>
                {solOpen && block.solution_summary && (
                  <div className="rounded-lg bg-neutral-50 border border-neutral-200 px-3 py-2 text-xs text-neutral-800">
                    <MarkdownRenderer content={block.solution_summary} compact />
                  </div>
                )}
              </section>
            );
          }

          return (
            <section key={idx} className="rounded-xl border border-neutral-200 bg-white p-4 sm:p-5 space-y-3">
              <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-neutral-700">
                <MessageCircleQuestion className="w-4 h-4" />
                Reflection Prompt
              </div>
              <p className="text-sm font-medium text-neutral-900">{block.prompt}</p>
              <ul className="space-y-1.5 list-disc list-inside text-sm text-neutral-700">
                {(block.guiding_questions || []).map((gq, gIdx) => (
                  <li key={gIdx}>{gq}</li>
                ))}
              </ul>
              {block.rubric_hints && (
                <p className="text-xs text-neutral-500 border-t border-neutral-100 pt-2">
                  Self-check focus: {block.rubric_hints}
                </p>
              )}
            </section>
          );
        })}
      </div>
    </div>
  );
}
