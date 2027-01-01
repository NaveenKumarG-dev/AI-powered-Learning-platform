import { useState, useRef, useLayoutEffect, useId, useCallback } from 'react';
import { Network, ChevronRight, ChevronLeft, BookOpen, Lightbulb, Sparkles, ArrowUpRight, GitBranch } from 'lucide-react';
import { MindMapData } from '../../services/api';
import type { ConceptMasteryState, ConceptNode } from '../../types/api';
import { cn } from './ui/utils';

interface MindMapViewerProps {
  data: MindMapData;
  conceptNodes?: ConceptNode[];
  onAskTutor?: (conceptTitle: string) => void;
  onNavigateLesson?: (lessonId: number) => void;
}

const MASTERY_RING: Record<ConceptMasteryState, string> = {
  mastered: 'border-emerald-400 bg-emerald-50/70 text-emerald-900',
  proficient: 'border-blue-400 bg-blue-50/70 text-blue-900',
  developing: 'border-amber-400 bg-amber-50/70 text-amber-900',
  needs_reinforcement: 'border-rose-400 bg-rose-50/70 text-rose-900',
  attempted: 'border-neutral-400 bg-neutral-100 text-neutral-800',
  not_assessed: 'border-neutral-200 bg-white text-neutral-700',
};

const MASTERY_LABEL: Record<ConceptMasteryState, string> = {
  mastered: 'Mastered',
  proficient: 'Proficient',
  developing: 'Developing',
  needs_reinforcement: 'Reinforce',
  attempted: 'Attempted',
  not_assessed: 'Not assessed',
};

interface Point {
  x: number;
  y: number;
}

function bezier(start: Point, end: Point): string {
  const dx = Math.abs(end.x - start.x);
  return `M ${start.x} ${start.y} C ${start.x + dx * 0.42} ${start.y}, ${end.x - dx * 0.42} ${end.y}, ${end.x} ${end.y}`;
}

/**
 * Redesigned LearnPath Concept Mind Map (Phase B: PQA-18).
 * - Warm editorial aesthetic matching LearnPath (`#faf8f4` / `#18181b`)
 * - Scoped React `useId()` SVG ports (no global DOM IDs!)
 * - ResizeObserver instead of continuous rAF `tick` loop
 * - Accessible keyboard controls + authoritative concept mastery overlay
 * - Node-to-Lesson navigation & Node-to-Tutor actions
 */
export function MindMapViewer({
  data,
  conceptNodes,
  onAskTutor,
  onNavigateLesson,
}: MindMapViewerProps) {
  const scopeId = useId();
  const containerRef = useRef<HTMLDivElement>(null);
  const [lines, setLines] = useState<string[]>([]);
  const [rootExpanded, setRootExpanded] = useState(true);
  const [expandedBranches, setExpandedBranches] = useState<Record<number, boolean>>({ 0: true });

  const findConcept = useCallback(
    (label: string): ConceptNode | undefined => {
      if (!conceptNodes?.length) return undefined;
      const low = label.toLowerCase();
      return conceptNodes.find(
        (n) => n.title.toLowerCase() === low || n.title.toLowerCase().includes(low) || low.includes(n.title.toLowerCase())
      );
    },
    [conceptNodes]
  );

  const portId = useCallback((suffix: string) => `${scopeId}-${suffix}`, [scopeId]);

  const measureLines = useCallback(() => {
    const container = containerRef.current;
    if (!container) return;
    const cRect = container.getBoundingClientRect();
    const out: string[] = [];

    const rootPort = container.querySelector<HTMLElement>(`[data-port="${portId('root-out')}"]`);
    if (rootPort && rootExpanded) {
      const rr = rootPort.getBoundingClientRect();
      const start = {
        x: rr.left + rr.width / 2 - cRect.left + container.scrollLeft,
        y: rr.top + rr.height / 2 - cRect.top + container.scrollTop,
      };
      data.branches.forEach((branch, bIdx) => {
        const bIn = container.querySelector<HTMLElement>(`[data-port="${portId(`b-${bIdx}-in`)}"]`);
        if (bIn) {
          const br = bIn.getBoundingClientRect();
          out.push(bezier(start, {
            x: br.left - cRect.left + container.scrollLeft,
            y: br.top + br.height / 2 - cRect.top + container.scrollTop,
          }));
        }
        if (expandedBranches[bIdx]) {
          const bOut = container.querySelector<HTMLElement>(`[data-port="${portId(`b-${bIdx}-out`)}"]`);
          if (bOut) {
            const bor = bOut.getBoundingClientRect();
            const bStart = {
              x: bor.left + bor.width / 2 - cRect.left + container.scrollLeft,
              y: bor.top + bor.height / 2 - cRect.top + container.scrollTop,
            };
            branch.subtopics.forEach((_, sIdx) => {
              const sIn = container.querySelector<HTMLElement>(`[data-port="${portId(`s-${bIdx}-${sIdx}-in`)}"]`);
              if (sIn) {
                const sr = sIn.getBoundingClientRect();
                out.push(bezier(bStart, {
                  x: sr.left - cRect.left + container.scrollLeft,
                  y: sr.top + sr.height / 2 - cRect.top + container.scrollTop,
                }));
              }
            });
          }
        }
      });
    }
    setLines(out);
  }, [data, expandedBranches, portId, rootExpanded]);

  useLayoutEffect(() => {
    const container = containerRef.current;
    if (!container) return;
    const raf = requestAnimationFrame(measureLines);
    const ro = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(() => measureLines()) : null;
    ro?.observe(container);
    window.addEventListener('resize', measureLines);
    return () => {
      cancelAnimationFrame(raf);
      ro?.disconnect();
      window.removeEventListener('resize', measureLines);
    };
  }, [measureLines]);

  const toggleBranch = (bIdx: number) => {
    setExpandedBranches((prev) => ({ ...prev, [bIdx]: !prev[bIdx] }));
  };

  return (
    <div
      ref={containerRef}
      role="region"
      aria-label={`Concept map for ${data.title}`}
      className="w-full h-full min-h-[420px] relative p-6 sm:p-10 overflow-auto bg-[#faf8f4]"
    >
      {/* Mastery legend */}
      {conceptNodes && conceptNodes.length > 0 && (
        <div className="mb-6 flex flex-wrap items-center gap-2 text-[11px] text-neutral-600 relative z-10">
          <span className="font-semibold text-neutral-800 mr-1">Mastery:</span>
          {(['mastered', 'proficient', 'developing', 'needs_reinforcement', 'not_assessed'] as ConceptMasteryState[]).map((st) => (
            <span key={st} className={cn('px-2 py-0.5 rounded-full border', MASTERY_RING[st])}>
              {MASTERY_LABEL[st]}
            </span>
          ))}
        </div>
      )}

      {/* SVG connector layer */}
      <svg className="absolute inset-0 pointer-events-none z-0 w-full h-full" aria-hidden="true">
        {lines.map((path, i) => (
          <path
            key={i}
            d={path}
            fill="none"
            stroke="#a8a29e"
            strokeWidth="2"
            opacity="0.65"
          />
        ))}
      </svg>

      <div className="relative z-10 flex flex-row items-center gap-14 sm:gap-20 w-fit">
        {/* Root Node */}
        <div className="relative flex items-center shrink-0">
          <div className="flex items-center gap-3.5 px-5 py-4 bg-neutral-900 text-white rounded-2xl shadow-md border border-neutral-800 max-w-[260px]">
            <div className="p-2 bg-white/10 rounded-xl shrink-0">
              <Network className="w-5 h-5" />
            </div>
            <div className="min-w-0">
              <h2 className="text-base font-semibold leading-tight">{data.title}</h2>
              <p className="text-[11px] text-neutral-300 uppercase tracking-wider mt-1">{data.level}</p>
            </div>
          </div>

          <button
            type="button"
            data-port={portId('root-out')}
            onClick={() => setRootExpanded((v) => !v)}
            aria-expanded={rootExpanded}
            aria-label={rootExpanded ? 'Collapse branches' : 'Expand branches'}
            className="ml-[-12px] z-20 w-6 h-6 rounded-full bg-white border border-neutral-300 shadow-sm flex items-center justify-center hover:bg-neutral-100 focus:outline-none focus:ring-2 focus:ring-neutral-900"
          >
            {rootExpanded ? <ChevronLeft className="w-3.5 h-3.5 text-neutral-700" /> : <ChevronRight className="w-3.5 h-3.5 text-neutral-700" />}
          </button>
        </div>

        {/* Branches */}
        {rootExpanded && (
          <div className="flex flex-col gap-7" role="list">
            {data.branches.map((branch, bIdx) => {
              const isOpen = !!expandedBranches[bIdx];
              const match = findConcept(branch.name);
              const masteryState: ConceptMasteryState = match?.mastery?.state || 'not_assessed';

              return (
                <div key={`${branch.name}-${bIdx}`} className="flex flex-row items-center gap-14 sm:gap-20 shrink-0" role="listitem">
                  <div className="relative flex items-center">
                    <span data-port={portId(`b-${bIdx}-in`)} className="absolute left-0 w-1 h-1" aria-hidden="true" />
                    <div
                      className={cn(
                        'rounded-xl border-2 px-4 py-3 shadow-sm min-w-[230px] max-w-[270px] space-y-2 transition-shadow hover:shadow-md',
                        MASTERY_RING[masteryState]
                      )}
                    >
                      <div className="flex items-start gap-2.5">
                        <BookOpen className="w-4 h-4 shrink-0 mt-0.5 opacity-80" />
                        <div className="min-w-0 flex-1">
                          <h3 className="text-sm font-semibold leading-snug">{branch.name}</h3>
                          {match && (
                            <div className="flex flex-wrap items-center gap-1.5 mt-1 text-[10px] font-medium opacity-80">
                              <span>{MASTERY_LABEL[masteryState]}</span>
                              <span>• {Math.round(match.mastery.mastery_score)}%</span>
                              {match.prerequisite_ids.length > 0 && (
                                <span className="inline-flex items-center gap-0.5">
                                  <GitBranch className="w-2.5 h-2.5" />
                                  {match.prerequisite_ids.length} prereq{match.prerequisite_ids.length === 1 ? '' : 's'}
                                </span>
                              )}
                            </div>
                          )}
                        </div>
                      </div>

                      {(onAskTutor || (onNavigateLesson && match?.lesson_id)) && (
                        <div className="flex flex-wrap gap-1.5 pt-1 border-t border-black/10">
                          {onAskTutor && (
                            <button
                              type="button"
                              onClick={() => onAskTutor(branch.name)}
                              className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-white/80 hover:bg-white border border-black/10 text-[11px] font-medium text-neutral-800"
                            >
                              <Sparkles className="w-3 h-3" /> Ask Tutor
                            </button>
                          )}
                          {onNavigateLesson && match?.lesson_id && (
                            <button
                              type="button"
                              onClick={() => onNavigateLesson(match.lesson_id!)}
                              className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-white/80 hover:bg-white border border-black/10 text-[11px] font-medium text-neutral-800"
                            >
                              <ArrowUpRight className="w-3 h-3" /> Lesson
                            </button>
                          )}
                        </div>
                      )}
                    </div>

                    <button
                      type="button"
                      data-port={portId(`b-${bIdx}-out`)}
                      onClick={() => toggleBranch(bIdx)}
                      aria-expanded={isOpen}
                      aria-label={isOpen ? `Collapse ${branch.name}` : `Expand ${branch.name}`}
                      className="ml-[-12px] z-20 w-6 h-6 rounded-full bg-white border border-neutral-300 shadow-sm flex items-center justify-center hover:bg-neutral-100 focus:outline-none focus:ring-2 focus:ring-neutral-900"
                    >
                      {isOpen ? <ChevronLeft className="w-3.5 h-3.5 text-neutral-700" /> : <ChevronRight className="w-3.5 h-3.5 text-neutral-700" />}
                    </button>
                  </div>

                  {isOpen && (
                    <div className="flex flex-col gap-2.5 py-1">
                      {branch.subtopics.map((sub, sIdx) => (
                        <div key={`${sub}-${sIdx}`} className="relative flex items-center shrink-0 max-w-[290px]">
                          <span data-port={portId(`s-${bIdx}-${sIdx}-in`)} className="absolute left-0 w-1 h-1" aria-hidden="true" />
                          <div className="bg-white border border-neutral-200 rounded-xl px-3 py-2.5 flex items-start justify-between gap-2.5 shadow-sm w-full">
                            <div className="flex items-start gap-2 min-w-0">
                              <Lightbulb className="w-3.5 h-3.5 text-amber-600 shrink-0 mt-0.5" />
                              <span className="text-xs text-neutral-800 leading-relaxed">{sub}</span>
                            </div>
                            {onAskTutor && (
                              <button
                                type="button"
                                onClick={() => onAskTutor(sub)}
                                aria-label={`Ask tutor about ${sub}`}
                                className="p-1 rounded-md text-neutral-400 hover:text-neutral-900 hover:bg-neutral-100 shrink-0"
                              >
                                <Sparkles className="w-3 h-3" />
                              </button>
                            )}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
