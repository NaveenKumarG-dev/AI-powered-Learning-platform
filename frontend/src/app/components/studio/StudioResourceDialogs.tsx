import { useNavigate } from 'react-router';
import { Code2, Network, Sparkle } from 'lucide-react';
import type { CodingProblem, ConceptNode } from '../../../types/api';
import { Button } from '../ui/button';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '../ui/dialog';
import { ScrollArea } from '../ui/scroll-area';
import { MindMapViewer } from '../MindMapViewer';
import { InteractiveGuidePanel } from '../InteractiveGuidePanel';

interface ScriptPayload {
  title: string;
  overview?: string;
  blocks: any[];
}

interface StudioResourceDialogsProps {
  eId: string | null;
  mIdx: number;
  tIdx: number;
  mindMapDialogOpen: boolean;
  setMindMapDialogOpen: (open: boolean) => void;
  activeMindMapTitle: string;
  activeMindMapData: any;
  conceptNodes: ConceptNode[];
  onAskTutorFromMindMap: (conceptTitle: string) => void;
  codingDialogOpen: boolean;
  setCodingDialogOpen: (open: boolean) => void;
  codingProblem: CodingProblem | null;
  dynamicScriptDialogOpen: boolean;
  setDynamicScriptDialogOpen: (open: boolean) => void;
  selectedPersistedScript: ScriptPayload | null;
  setSelectedPersistedScript: (s: ScriptPayload | null) => void;
  dynamicScript: ScriptPayload | null;
}

/** Extracted Studio modal dialogs (Phase D: PQA-19 modularity refactor). */
export function StudioResourceDialogs({
  eId,
  mIdx,
  tIdx,
  mindMapDialogOpen,
  setMindMapDialogOpen,
  activeMindMapTitle,
  activeMindMapData,
  conceptNodes,
  onAskTutorFromMindMap,
  codingDialogOpen,
  setCodingDialogOpen,
  codingProblem,
  dynamicScriptDialogOpen,
  setDynamicScriptDialogOpen,
  selectedPersistedScript,
  setSelectedPersistedScript,
  dynamicScript,
}: StudioResourceDialogsProps) {
  const navigate = useNavigate();
  const activeScript = selectedPersistedScript || dynamicScript;

  return (
    <>
      {/* Mind Map Dialog */}
      <Dialog open={mindMapDialogOpen} onOpenChange={setMindMapDialogOpen}>
        <DialogContent className="!max-w-none !w-screen !h-screen !p-0 overflow-hidden flex flex-col bg-[#E8EAED] border-0 !rounded-none !translate-x-[-50%] !translate-y-[-50%] !top-[50%] !left-[50%]">
          <DialogHeader className="p-6 border-b border-gray-300 bg-white flex-shrink-0">
            <DialogTitle className="text-xl font-bold items-center gap-2 flex text-gray-800">
              <Network className="w-5 h-5 text-neutral-700" />
              {activeMindMapTitle}
            </DialogTitle>
          </DialogHeader>
          <div className="flex-1 overflow-auto relative">
            {activeMindMapData && (
              <MindMapViewer
                data={activeMindMapData}
                conceptNodes={conceptNodes}
                onAskTutor={onAskTutorFromMindMap}
              />
            )}
          </div>
        </DialogContent>
      </Dialog>

      {/* Coding Assessment Dialog */}
      <Dialog open={codingDialogOpen} onOpenChange={setCodingDialogOpen}>
        <DialogContent className="max-w-3xl max-h-[85vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <Code2 className="w-5 h-5 text-neutral-700" />
              Coding Assessment
            </DialogTitle>
          </DialogHeader>

          {codingProblem ? (
            <div className="space-y-4">
              <div>
                <h3 className="text-lg font-semibold text-gray-900">{codingProblem.title}</h3>
                <p className="text-sm text-gray-600 mt-1">Difficulty: {codingProblem.difficulty}</p>
              </div>

              <div>
                <p className="text-sm font-medium text-gray-800 mb-2">Problem</p>
                <p className="text-sm text-gray-700 whitespace-pre-wrap">{codingProblem.problem_statement}</p>
              </div>

              <div>
                <p className="text-sm font-medium text-gray-800 mb-2">Starter Code</p>
                <pre className="bg-gray-900 text-gray-100 text-xs rounded-lg p-4 overflow-x-auto">
                  <code>{codingProblem.starter_code}</code>
                </pre>
              </div>

              {codingProblem.test_cases?.length > 0 && (
                <div>
                  <p className="text-sm font-medium text-gray-800 mb-2">Sample Test Cases</p>
                  <div className="space-y-2">
                    {codingProblem.test_cases.map((test, idx) => (
                      <div key={test.id} className="rounded-lg border border-gray-200 p-3">
                        <p className="text-xs font-semibold text-gray-500 mb-1">Case {idx + 1}</p>
                        <p className="text-xs text-gray-700">
                          <span className="font-medium">Input:</span> {test.input_data || '(empty)'}
                        </p>
                        <p className="text-xs text-gray-700">
                          <span className="font-medium">Expected:</span> {test.expected_output || '(empty)'}
                        </p>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {eId && (
                <Button
                  className="w-full bg-neutral-900 hover:bg-neutral-800"
                  onClick={() => {
                    setCodingDialogOpen(false);
                    navigate(`/course/${eId}/module/${mIdx}/topic/${tIdx}/coding/${codingProblem.id}`);
                  }}
                >
                  Open Compiler Page
                </Button>
              )}
            </div>
          ) : (
            <p className="text-sm text-gray-500">No coding assessment generated yet.</p>
          )}
        </DialogContent>
      </Dialog>

      {/* Interactive Study Guide Dialog */}
      <Dialog
        open={dynamicScriptDialogOpen}
        onOpenChange={(open) => {
          setDynamicScriptDialogOpen(open);
          if (!open) setSelectedPersistedScript(null);
        }}
      >
        <DialogContent className="!max-w-none !w-[95vw] !h-[92vh] !p-0 overflow-hidden flex flex-col bg-white border border-gray-200">
          <DialogHeader className="px-6 py-4 border-b border-gray-200 bg-gray-50">
            <DialogTitle className="text-lg font-semibold text-gray-900 flex items-center gap-2">
              <Sparkle className="w-5 h-5 text-neutral-700" />
              {activeScript?.title || 'Interactive Study Guide'}
            </DialogTitle>
            {activeScript?.overview && (
              <p className="text-sm text-gray-600 mt-1">{activeScript.overview}</p>
            )}
          </DialogHeader>

          <ScrollArea className="flex-1">
            {activeScript ? (
              <InteractiveGuidePanel
                title={activeScript.title}
                overview={activeScript.overview}
                blocks={activeScript.blocks}
              />
            ) : (
              <div className="p-6">
                <div className="rounded-lg border border-gray-200 bg-gray-50 p-4 text-sm text-gray-600">
                  Generate an Interactive Study Guide from Studio to explore worked examples, concept checks, hints, and reflections.
                </div>
              </div>
            )}
          </ScrollArea>
        </DialogContent>
      </Dialog>
    </>
  );
}
