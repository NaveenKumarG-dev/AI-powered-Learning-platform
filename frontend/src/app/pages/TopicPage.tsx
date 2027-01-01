import { useEffect, useCallback, useRef, useState } from 'react';
import { useParams, useNavigate, Link } from 'react-router';
import {
  ChevronLeft,
  ChevronRight,
  CheckCircle2,
  Loader2,
  Sparkles,
  BookOpen,
  ClipboardCheck,
  Lock,
  FileText,
  Play,
  Headphones,
  Save,
  X,
  ListTree,
  AlertCircle,
} from 'lucide-react';
import { useAppDispatch, useAppSelector } from '../../store';
import {
  fetchCachedTopicContent,
  generateTopicContent,
  fetchResources,
  selectResources,
  selectActiveResourceView,
  setActiveResourceView,
  createNote,
  selectTopicContentError,
  selectDynamicScript,
  selectRemediationContent,
  selectTopicMeta,
} from '../../store/slices/syllabusSlice';
import { codingAPI, progressAPI, getMediaUrl } from '../../services/api';
import { MarkdownRenderer } from '../../components/MarkdownRenderer';
import { AudioEpisodePlayer } from '../components/AudioEpisodePlayer';
import { EducationalVideoPlayer } from '../components/EducationalVideoPlayer';
import { Button } from '../components/ui/button';
import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbLink,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from '../components/ui/breadcrumb';
import { Separator } from '../components/ui/separator';
import { cn } from '../components/ui/utils';
import { TopicQuizOverlay } from '../components/TopicQuizOverlay';
import { CourseStructureDialog } from '../components/CourseStructureDialog';
import { InteractiveGuidePanel } from '../components/InteractiveGuidePanel';
import Editor from '@monaco-editor/react';

export default function TopicPage() {
  const dispatch = useAppDispatch();
  const navigate = useNavigate();
  const { enrollmentId, moduleIndex, topicIndex } = useParams();
  const eId = enrollmentId || null;
  const mIdx = moduleIndex ? parseInt(moduleIndex) : 0;
  const tIdx = topicIndex ? parseInt(topicIndex) : 0;
  const topicKey = `${eId}-${mIdx}-${tIdx}`;

  const {
    syllabus,
    courseName,
    generatedContent,
    contentLoading,
    topicCompletion,
  } = useAppSelector((state) => state.syllabus);

  const content = generatedContent[topicKey];
  const isLoading = !!contentLoading[topicKey];
  const isComplete = !!topicCompletion[topicKey];

  const currentModule = syllabus?.modules[mIdx];
  const currentTopic = currentModule?.topics[tIdx];

  // ─── Resources & active view from Redux ────────────────────────────────────

  const resources = useAppSelector((state) =>
    content?.lessonId ? selectResources(state, content.lessonId) : []
  );
  const activeView = useAppSelector((state) =>
    selectActiveResourceView(state, mIdx, tIdx)
  );
  const error = useAppSelector((state) =>
    selectTopicContentError(state, mIdx, tIdx)
  );
  const dynamicScript = useAppSelector((state) =>
    selectDynamicScript(state, mIdx, tIdx)
  );
  const remediationNotes = useAppSelector((state) =>
    selectRemediationContent(state, mIdx, tIdx)
  );
  const topicMeta = useAppSelector((state) =>
    selectTopicMeta(state, mIdx, tIdx)
  );
  const isCacheHydrating = useAppSelector(
    (state) => !!state.syllabus.cacheHydrating[topicKey]
  );

  // PQA-15: Read-only hydration of cached lesson content, persisted remediation notes, and mastery state (0 LLM calls).
  useEffect(() => {
    if (!eId || !currentModule || !currentTopic || content || isLoading) return;
    const moduleOrder = currentModule.order ?? (mIdx + 1);
    dispatch(
      fetchCachedTopicContent({
        enrollmentId: eId,
        moduleId: moduleOrder,
        topicName: currentTopic.topic_name,
        moduleIndex: mIdx,
        topicIndex: tIdx,
      })
    );
  }, [eId, currentModule, currentTopic, content, isLoading, mIdx, tIdx, dispatch]);

  // PQA-10: Active study heartbeat every 30s when page is visible (bounded server-side to <=300s/call).
  useEffect(() => {
    if (!eId || !content?.lessonId) return;
    const timer = window.setInterval(() => {
      if (document.visibilityState === 'visible') {
        progressAPI
          .sendStudyHeartbeat({
            enrollment_id: eId,
            lesson_id: content.lessonId,
            seconds_delta: 30,
          })
          .catch(() => undefined);
      }
    }, 30000);
    return () => window.clearInterval(timer);
  }, [eId, content?.lessonId]);

  // Fetch resources when content is loaded
  useEffect(() => {
    if (content?.lessonId && resources.length === 0) {
      dispatch(fetchResources(content.lessonId));
    }
  }, [content?.lessonId, dispatch, resources.length]);

  // Find the active resource data when user has selected one
  const activeResource = activeView?.resourceId
    ? resources.find((r) => r.id === activeView.resourceId)
    : null;

  const isSampleCodeResource =
    activeView?.type === 'code' && activeResource?.content_json?.mode === 'sample_code';

  useEffect(() => {
    const contentJson = activeResource?.content_json;
    if (isSampleCodeResource && contentJson) {
      setSampleCodeValue(contentJson.starter_code || '');
      setSampleCodeInput(contentJson.sample_input || '');
      setSampleTerminalHistory(['Ready. Press Run to execute your code.']);
      setSampleSessionId(null);
      setSampleSessionRunning(false);
    }
  }, [isSampleCodeResource, activeResource?.id, activeResource?.content_json]);

  const handleRunSampleCode = async () => {
    if (!sampleCodeValue.trim()) return;
    setSampleCodeRunning(true);

    let sessionId = sampleSessionId;
    let isRunning = sampleSessionRunning;
    const pendingInput = sampleCodeInput;

    try {
      if (!sessionId || !isRunning) {
        setSampleTerminalHistory((prev) => [...prev, '$ python script.py']);
        const started = await codingAPI.startInteractiveSampleCode({
          source_code: sampleCodeValue,
        });
        sessionId = started.session_id;
        isRunning = started.is_running;

        setSampleSessionId(started.session_id);
        setSampleSessionRunning(started.is_running);

        if (started.output) {
          setSampleTerminalHistory((prev) => [...prev, started.output]);
        }
        if (!started.is_running) {
          setSampleSessionId(null);
          setSampleSessionRunning(false);
          if (started.exit_code !== null) {
            setSampleTerminalHistory((prev) => [...prev, `[process exited with code ${started.exit_code}]`]);
          }
          return;
        }
      }

      // When already running, Enter/Run sends stdin exactly like a terminal line.
      if (sessionId && (sampleSessionRunning || pendingInput.length > 0)) {
        setSampleTerminalHistory((prev) => [...prev, `> ${pendingInput}`]);
        const result = await codingAPI.sendInteractiveSampleInput({
          session_id: sessionId,
          user_input: pendingInput,
        });

        if (result.output) {
          setSampleTerminalHistory((prev) => [...prev, result.output]);
        }

        setSampleSessionRunning(result.is_running);
        if (!result.is_running) {
          setSampleSessionId(null);
          if (result.exit_code !== null) {
            setSampleTerminalHistory((prev) => [...prev, `[process exited with code ${result.exit_code}]`]);
          }
        }

        setSampleCodeInput('');
      }
    } catch (err: any) {
      const errText = err?.response?.data?.error || err?.message || 'Failed to run sample code';
      setSampleTerminalHistory((prev) => [...prev, `Traceback\n${errText}`]);
      setSampleSessionId(null);
      setSampleSessionRunning(false);
    } finally {
      setSampleCodeRunning(false);
    }
  };

  const handleStopSampleCode = async () => {
    if (!sampleSessionId) return;
    setSampleCodeRunning(true);
    try {
      const result = await codingAPI.stopInteractiveSampleCode({ session_id: sampleSessionId });
      if (result.output) {
        setSampleTerminalHistory((prev) => [...prev, result.output]);
      }
      if (result.exit_code !== null) {
        setSampleTerminalHistory((prev) => [...prev, `[process exited with code ${result.exit_code}]`]);
      }
    } catch {
      // No-op: session cleanup should be best-effort.
    } finally {
      setSampleSessionId(null);
      setSampleSessionRunning(false);
      setSampleCodeRunning(false);
    }
  };

  // ─── Create Note state ─────────────────────────────────────────────────────

  const [noteTitle, setNoteTitle] = useState('');
  const [noteContent, setNoteContent] = useState('');
  const [noteSaving, setNoteSaving] = useState(false);
  const [structureDialogOpen, setStructureDialogOpen] = useState(false);
  const [sampleCodeValue, setSampleCodeValue] = useState('');
  const [sampleCodeInput, setSampleCodeInput] = useState('');
  const [sampleCodeRunning, setSampleCodeRunning] = useState(false);
  const [sampleTerminalHistory, setSampleTerminalHistory] = useState<string[]>(['Ready. Press Run to execute your code.']);
  const [sampleSessionId, setSampleSessionId] = useState<string | null>(null);
  const [sampleSessionRunning, setSampleSessionRunning] = useState(false);
  const sampleSessionIdRef = useRef<string | null>(null);

  useEffect(() => {
    sampleSessionIdRef.current = sampleSessionId;
  }, [sampleSessionId]);

  useEffect(() => {
    return () => {
      const sampleId = sampleSessionIdRef.current;
      if (sampleId) {
        codingAPI.stopInteractiveSampleCode({ session_id: sampleId }).catch(() => undefined);
      }
    };
  }, []);

  const handleSaveNote = async () => {
    if (!content?.lessonId || !noteTitle.trim() || !noteContent.trim()) return;
    setNoteSaving(true);
    await dispatch(
      createNote({
        lessonId: content.lessonId,
        title: noteTitle.trim(),
        content: noteContent.trim(),
        moduleIndex: mIdx,
        topicIndex: tIdx,
      })
    );
    setNoteSaving(false);
    setNoteTitle('');
    setNoteContent('');
    dispatch(setActiveResourceView({ moduleIndex: mIdx, topicIndex: tIdx, view: null }));
  };

  // ─── Module unlock check ──────────────────────────────────────────────────

  const isModuleUnlocked = useCallback(
    (moduleIdx: number): boolean => {
      if (moduleIdx === 0) return true;
      if (!syllabus) return false;
      const prevMod = syllabus.modules[moduleIdx - 1];
      if (!prevMod) return false;
      // Module unlocks when all topics in previous module are completed
      for (let t = 0; t < prevMod.topics.length; t++) {
        const key = `${eId}-${moduleIdx - 1}-${t}`;
        if (!topicCompletion[key]) return false;
      }
      return true;
    },
    [syllabus, topicCompletion, eId]
  );

  // Quiz overlay state
  const [quizOverlayOpen, setQuizOverlayOpen] = useState(false);

  // ─── Navigation helpers ────────────────────────────────────────────────────

  const getPrevTopic = useCallback((): {
    mIdx: number;
    tIdx: number;
  } | null => {
    if (!syllabus) return null;
    if (tIdx > 0) return { mIdx, tIdx: tIdx - 1 };
    if (mIdx > 0) {
      const prevModule = syllabus.modules[mIdx - 1];
      return { mIdx: mIdx - 1, tIdx: prevModule.topics.length - 1 };
    }
    return null;
  }, [syllabus, mIdx, tIdx]);

  const getNextTopic = useCallback((): {
    mIdx: number;
    tIdx: number;
  } | null => {
    if (!syllabus) return null;
    // Next topic within same module
    if (currentModule && tIdx < currentModule.topics.length - 1) {
      return { mIdx, tIdx: tIdx + 1 };
    }
    // Next module — only if unlocked
    if (mIdx < syllabus.modules.length - 1 && isModuleUnlocked(mIdx + 1)) {
      return { mIdx: mIdx + 1, tIdx: 0 };
    }
    return null;
  }, [syllabus, currentModule, mIdx, tIdx, isModuleUnlocked]);

  // Whether the next module exists but is locked
  const nextModuleLocked = (() => {
    if (!syllabus || !currentModule) return false;
    // If we're on the last topic of this module and the next module exists but is locked
    if (tIdx === currentModule.topics.length - 1 && mIdx < syllabus.modules.length - 1) {
      return !isModuleUnlocked(mIdx + 1);
    }
    return false;
  })();

  const prev = getPrevTopic();
  const next = getNextTopic();

  const navigateToTopic = (target: { mIdx: number; tIdx: number }) => {
    navigate(
      `/course/${enrollmentId}/module/${target.mIdx}/topic/${target.tIdx}`
    );
  };

  // ─── Auto-generate content on first visit ─────────────────────────────────

  const handleGenerate = useCallback(() => {
    if (!eId || !currentModule || !currentTopic) return;
    dispatch(
      generateTopicContent({
        enrollmentId: eId,
        moduleId: currentModule.order ?? (mIdx + 1),
        topicName: currentTopic.topic_name,
        moduleIndex: mIdx,
        topicIndex: tIdx,
      })
    );
  }, [dispatch, eId, currentModule, currentTopic, mIdx, tIdx]);

  // Content and dynamic script generation are strictly user-triggered (no automatic AI calls on page load).

  // ─── Mastery Quiz trigger (never toggles completion directly!) ───────────

  const handleToggleCompletion = () => {
    setQuizOverlayOpen(true);
  };

  const handleQuizComplete = () => {
    // Called after quiz is passed (or user chooses to continue)
    // Automatically navigate to the next topic
    const nextTopic = getNextTopic();
    if (nextTopic) {
      navigateToTopic(nextTopic);
    } else {
      // If no next topic, close the overlay and stay on current page
      setQuizOverlayOpen(false);
    }
  };

  // ─── Scroll to top & reset view on topic change ─────────────────────────────

  useEffect(() => {
    window.scrollTo?.(0, 0);
    if (sampleSessionIdRef.current) {
      codingAPI.stopInteractiveSampleCode({ session_id: sampleSessionIdRef.current }).catch(() => undefined);
    }

    // Default to reading view (null) so hydrated cached lessons appear immediately without hiding behind empty dynamic scripts.
    dispatch(
      setActiveResourceView({
        moduleIndex: mIdx,
        topicIndex: tIdx,
        view: null,
      })
    );
    setNoteTitle('');
    setNoteContent('');
    setSampleTerminalHistory(['Ready. Press Run to execute your code.']);
    setSampleSessionId(null);
    setSampleSessionRunning(false);
  }, [mIdx, tIdx, dispatch]);

  // ─── Redirect if module is locked ──────────────────────────────────────────

  useEffect(() => {
    if (syllabus && !isModuleUnlocked(mIdx)) {
      navigate(`/course/${enrollmentId}`, { replace: true });
    }
  }, [syllabus, mIdx, enrollmentId, navigate, isModuleUnlocked]);

  if (!syllabus || !currentModule || !currentTopic) {
    return (
      <div className="flex items-center justify-center h-full">
        <p className="text-neutral-500">Topic not found</p>
      </div>
    );
  }


  // ─── Main render ───────────────────────────────────────────────────────────

  return (
    <div className="min-h-full bg-transparent p-6 lg:p-8">
      <div className="mb-4 rounded-2xl border border-black/10 bg-white/80 px-4 py-3 backdrop-blur">
        <div className="flex items-center justify-between gap-4">
          <Breadcrumb>
          <BreadcrumbList>
            <BreadcrumbItem>
              <BreadcrumbLink asChild>
                <Link to={`/course/${enrollmentId}`}>{courseName}</Link>
              </BreadcrumbLink>
            </BreadcrumbItem>
            <BreadcrumbSeparator />
            <BreadcrumbItem>
              <BreadcrumbLink asChild>
                <Link to={`/course/${enrollmentId}/module/${mIdx}/topic/0`}>
                  {currentModule.module_name}
                </Link>
              </BreadcrumbLink>
            </BreadcrumbItem>
            <BreadcrumbSeparator />
            <BreadcrumbItem>
              <BreadcrumbPage>{currentTopic.topic_name}</BreadcrumbPage>
            </BreadcrumbItem>
          </BreadcrumbList>
          </Breadcrumb>

          {syllabus && eId && (
            <Button
              onClick={() => setStructureDialogOpen(true)}
              variant="outline"
              size="sm"
            >
              <ListTree className="w-4 h-4 mr-2" />
              Structure
            </Button>
          )}
        </div>
      </div>

      {/* Topic Header */}
      <div className="mb-6 rounded-2xl border border-black/10 bg-white px-4 sm:px-6 py-4 sm:py-5">
        <div className="flex flex-wrap items-center gap-2 mb-2">
          {isComplete ? (
            <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
              <CheckCircle2 className="w-3.5 h-3.5" />
              Mastered{topicMeta?.bestQuizScore != null ? ` (${Math.round(topicMeta.bestQuizScore)}%)` : ''}
            </span>
          ) : topicMeta?.status === 'needs_review' ? (
            <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-amber-50 text-amber-800 border border-amber-200">
              <AlertCircle className="w-3.5 h-3.5" />
              Needs Review{topicMeta.bestQuizScore != null ? ` (Best: ${Math.round(topicMeta.bestQuizScore)}%)` : ''}
            </span>
          ) : topicMeta?.status === 'skipped' ? (
            <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-neutral-100 text-neutral-700 border border-neutral-300">
              Skipped (Not Mastered)
            </span>
          ) : content ? (
            <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-blue-50 text-blue-700 border border-blue-200">
              Viewed
            </span>
          ) : null}
        </div>
        <h1 className="text-2xl sm:text-3xl font-semibold text-neutral-900 mb-1">
          {currentTopic.topic_name}
        </h1>
        <p className="text-neutral-600 leading-relaxed">{currentTopic.short_description || currentTopic.description}</p>
      </div>

      {/* Content Area — switches between text, video, audio, notes based on activeView */}
      <div className="surface-card min-h-[400px] overflow-hidden">
        {isLoading || (isCacheHydrating && !content) ? (
          /* Loading state */
          <div className="flex flex-col items-center justify-center py-20">
            <Loader2 className="w-8 h-8 animate-spin text-neutral-700 mb-4" />
            <p className="text-neutral-500 text-sm">
              {isLoading ? 'Generating personalized content...' : 'Loading saved lesson...'}
            </p>
            <p className="text-gray-400 text-xs mt-1">
              {isLoading ? 'This may take a moment' : 'Checking your course cache'}
            </p>
          </div>
        ) : error ? (
          /* Error state */
          <div className="flex flex-col items-center justify-center py-20 px-4 text-center">
            <div className="w-16 h-16 bg-red-50 rounded-2xl flex items-center justify-center mb-4">
              <AlertCircle className="w-8 h-8 text-red-500" />
            </div>
            <h2 className="text-lg font-semibold text-neutral-900 mb-2">
              Failed to generate content
            </h2>
            <p className="text-neutral-500 text-sm mb-6 max-w-md">
              {error}
            </p>
            <Button onClick={handleGenerate} size="lg" variant="outline">
              Try Again
            </Button>
          </div>
        ) : content ? (
          <>
            {/* View-type tabs (visible when resources exist) */}
            {resources.length > 0 && (
              <div className="flex items-center gap-1 px-6 pt-4 pb-2 border-b border-gray-100 overflow-x-auto">
                {/* Default text view */}
                <button
                  onClick={() =>
                    dispatch(setActiveResourceView({ moduleIndex: mIdx, topicIndex: tIdx, view: null }))
                  }
                  className={cn(
                    'flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors whitespace-nowrap',
                    !activeView
                      ? 'bg-neutral-100 text-neutral-800'
                      : 'text-neutral-500 hover:bg-neutral-50'
                  )}
                >
                  <FileText className="w-3.5 h-3.5" />
                  Reading
                </button>

                {/* Video resources */}
                {resources
                  .filter((r) => r.resource_type === 'video')
                  .map((r) => (
                    <button
                      key={r.id}
                      onClick={() =>
                        dispatch(
                          setActiveResourceView({
                            moduleIndex: mIdx,
                            topicIndex: tIdx,
                            view: { type: 'video', resourceId: r.id },
                          })
                        )
                      }
                      className={cn(
                        'flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors whitespace-nowrap',
                        activeView?.type === 'video' && activeView.resourceId === r.id
                          ? 'bg-neutral-100 text-neutral-900'
                          : 'text-neutral-500 hover:bg-neutral-50'
                      )}
                    >
                      <Play className="w-3.5 h-3.5" />
                      {r.title.length > 25 ? r.title.slice(0, 25) + '...' : r.title}
                    </button>
                  ))}

                {/* Audio resources */}
                {resources
                  .filter((r) => r.resource_type === 'audio')
                  .map((r) => (
                    <button
                      key={r.id}
                      onClick={() =>
                        dispatch(
                          setActiveResourceView({
                            moduleIndex: mIdx,
                            topicIndex: tIdx,
                            view: { type: 'audio', resourceId: r.id },
                          })
                        )
                      }
                      className={cn(
                        'flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors whitespace-nowrap',
                        activeView?.type === 'audio' && activeView.resourceId === r.id
                          ? 'bg-neutral-100 text-neutral-800'
                          : 'text-neutral-500 hover:bg-neutral-50'
                      )}
                    >
                      <Headphones className="w-3.5 h-3.5" />
                      {r.title.length > 25 ? r.title.slice(0, 25) + '...' : r.title}
                    </button>
                  ))}

                {/* Extra note resources (user-created) */}
                {/* Notes resources (both AI-generated and user-created) */}
                {resources
                  .filter((r) => r.resource_type === 'notes')
                  .map((r) => (
                    <button
                      key={r.id}
                      onClick={() =>
                        dispatch(
                          setActiveResourceView({
                            moduleIndex: mIdx,
                            topicIndex: tIdx,
                            view: { type: 'notes', resourceId: r.id },
                          })
                        )
                      }
                      className={cn(
                        'flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors whitespace-nowrap',
                        activeView?.type === 'notes' && activeView.resourceId === r.id
                          ? 'bg-neutral-100 text-neutral-900'
                          : 'text-neutral-500 hover:bg-neutral-50'
                      )}
                    >
                      <FileText className="w-3.5 h-3.5" />
                      {r.title.length > 20 ? r.title.slice(0, 20) + '...' : r.title}
                    </button>
                  ))}

                {dynamicScript && (
                  <button
                    onClick={() =>
                      dispatch(
                        setActiveResourceView({
                          moduleIndex: mIdx,
                          topicIndex: tIdx,
                          view: { type: 'dynamic-script' },
                        })
                      )
                    }
                    className={cn(
                      'flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors whitespace-nowrap',
                      activeView?.type === 'dynamic-script'
                        ? 'bg-neutral-100 text-neutral-900'
                        : 'text-neutral-500 hover:bg-neutral-50'
                    )}
                  >
                    <Sparkles className="w-3.5 h-3.5" />
                    {dynamicScript.title.length > 25 ? `${dynamicScript.title.slice(0, 25)}...` : dynamicScript.title}
                  </button>
                )}

                {resources
                  .filter((r) => r.resource_type === 'code_exercise')
                  .map((r) => (
                    <button
                      key={`code-${r.id}`}
                      onClick={() =>
                        dispatch(
                          setActiveResourceView({
                            moduleIndex: mIdx,
                            topicIndex: tIdx,
                            view: { type: 'code', resourceId: r.id },
                          })
                        )
                      }
                      className={cn(
                        'flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors whitespace-nowrap',
                        activeView?.type === 'code' && activeView.resourceId === r.id
                          ? 'bg-neutral-100 text-neutral-900'
                          : 'text-neutral-500 hover:bg-neutral-50'
                      )}
                    >
                      <Play className="w-3.5 h-3.5" />
                      {r.title.length > 25 ? `${r.title.slice(0, 25)}...` : r.title}
                    </button>
                  ))}
              </div>
            )}

            {/* ── Render the active view ─────────────────────────────── */}

            {/* Create Note Form */}
            {activeView?.type === 'create-note' ? (
              <div className="p-8 space-y-4">
                <div className="flex items-center justify-between">
                  <h2 className="text-lg font-semibold text-neutral-900 flex items-center gap-2">
                    <FileText className="w-5 h-5 text-neutral-700" />
                    Create New Note
                  </h2>
                  <Button
                    variant="ghost"
                    size="icon"
                    onClick={() =>
                      dispatch(
                        setActiveResourceView({ moduleIndex: mIdx, topicIndex: tIdx, view: null })
                      )
                    }
                  >
                    <X className="w-4 h-4" />
                  </Button>
                </div>
                <input
                  type="text"
                  placeholder="Note title..."
                  value={noteTitle}
                  onChange={(e) => setNoteTitle(e.target.value)}
                  className="w-full px-4 py-2.5 border border-neutral-200 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-neutral-900/20 focus:border-neutral-400"
                />
                <textarea
                  placeholder="Write your note in Markdown..."
                  value={noteContent}
                  onChange={(e) => setNoteContent(e.target.value)}
                  rows={14}
                  className="w-full px-4 py-3 border border-neutral-200 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-neutral-900/20 focus:border-neutral-400 resize-y font-mono"
                />
                <div className="flex items-center gap-3">
                  <Button
                    onClick={handleSaveNote}
                    disabled={noteSaving || !noteTitle.trim() || !noteContent.trim()}
                    className="gap-2"
                  >
                    {noteSaving ? (
                      <Loader2 className="w-4 h-4 animate-spin" />
                    ) : (
                      <Save className="w-4 h-4" />
                    )}
                    Save Note
                  </Button>
                  <Button
                    variant="outline"
                    onClick={() =>
                      dispatch(
                        setActiveResourceView({ moduleIndex: mIdx, topicIndex: tIdx, view: null })
                      )
                    }
                  >
                    Cancel
                  </Button>
                </div>
              </div>
            ) : activeView?.type === 'dynamic-script' && dynamicScript ? (
              <InteractiveGuidePanel
                title={dynamicScript.title}
                overview={dynamicScript.overview}
                blocks={dynamicScript.blocks}
              />
            ) : activeView?.type === 'code' && activeResource ? (
              isSampleCodeResource ? (
                <div className="p-6 space-y-4">
                  <div>
                    <h2 className="text-lg font-semibold text-neutral-900">
                      {activeResource.content_json?.title || activeResource.title}
                    </h2>
                    <p className="text-sm text-neutral-600 mt-1">
                      {activeResource.content_text || activeResource.content_json?.explanation || 'Edit and run the code.'}
                    </p>
                  </div>

                  <div className="rounded-xl border border-neutral-200 overflow-hidden h-[560px] bg-white flex flex-col">
                    <div className="h-[58%] min-h-[250px] flex flex-col border-b border-neutral-200">
                      <div className="px-3 py-2 bg-neutral-50 text-xs font-medium text-neutral-600">Code Runner</div>
                      <Editor
                        height="100%"
                        defaultLanguage="python"
                        language="python"
                        theme="vs-dark"
                        value={sampleCodeValue}
                        onChange={(val) => setSampleCodeValue(val || '')}
                        options={{
                          minimap: { enabled: false },
                          fontSize: 14,
                          automaticLayout: true,
                          wordWrap: 'on',
                        }}
                      />
                    </div>

                    <div className="h-[42%] min-h-[190px] flex flex-col p-2 bg-[#0b1220] text-[#d5e6ff]">
                      <div className="text-xs font-semibold text-[#8fb5ff] mb-1">Terminal</div>
                      <div className="flex-1 overflow-auto rounded-lg border border-[#1f2a44] p-2 bg-[#070d18] text-xs font-mono whitespace-pre-wrap">
                        {sampleTerminalHistory.join('\n')}
                        <div className="mt-2 flex items-center gap-2 border-t border-[#1f2a44] pt-2">
                          <span className="text-[#6de2a1]">$</span>
                          <input
                            value={sampleCodeInput}
                            onChange={(e) => setSampleCodeInput(e.target.value)}
                            className="flex-1 bg-transparent outline-none text-xs font-mono text-[#d5e6ff]"
                            placeholder={sampleSessionRunning ? 'type and send to running process...' : 'optional first input after run...'}
                          />
                          <button
                            onClick={handleRunSampleCode}
                            disabled={sampleCodeRunning || !sampleCodeValue.trim()}
                            className="px-2 py-0.5 rounded bg-[#123a70] hover:bg-[#1a4e93] text-white text-xs disabled:opacity-50"
                          >
                            {sampleCodeRunning ? 'Working...' : sampleSessionRunning ? 'Send' : 'Run'}
                          </button>
                          <button
                            onClick={handleStopSampleCode}
                            disabled={sampleCodeRunning || !sampleSessionId}
                            className="px-2 py-0.5 rounded border border-[#2a3a5e] text-[#c8d8ff] text-xs disabled:opacity-40"
                          >
                            Stop
                          </button>
                        </div>
                      </div>
                    </div>
                  </div>
                </div>
              ) : (
                <div className="p-8 space-y-4">
                  <h2 className="text-lg font-semibold text-neutral-900">{activeResource.title}</h2>
                  <p className="text-sm text-neutral-600">Try-yourself coding assessment with test cases.</p>
                  <Button
                    onClick={() => {
                      const problemId = activeResource.content_json?.coding_problem_id;
                      if (problemId) {
                        navigate(`/course/${enrollmentId}/module/${mIdx}/topic/${tIdx}/coding/${problemId}`);
                      }
                    }}
                    className="gap-2"
                  >
                    <Play className="w-4 h-4" />
                    Open Compiler Page
                  </Button>
                </div>
              )
            ) : activeView?.type === 'video' && activeResource ? (
              /* ── Redesigned Educational Video Player (Phase C: PQA-04) ── */
              <div className="p-6 sm:p-8">
                <EducationalVideoPlayer
                  videoUrl={getMediaUrl(activeResource.file_url || activeResource.file) || ''}
                  captionsUrl={getMediaUrl(activeResource.content_json?.captions_url) || null}
                  title={activeResource.title}
                  learningObjective={activeResource.content_text || activeResource.content_json?.storyboard?.learning_objective}
                  chapters={activeResource.content_json?.chapters || []}
                  transcript={activeResource.content_json?.transcript || []}
                  qualityReport={activeResource.content_json?.quality_report || null}
                  storageKey={`lp_video_pos:${activeResource.id}`}
                />
              </div>
            ) : activeView?.type === 'audio' && activeResource ? (
              /* ── Consolidated Audio Episode Player (Phase C: PQA-05) ── */
              <div className="p-6 sm:p-8">
                <AudioEpisodePlayer
                  audioUrl={getMediaUrl(activeResource.file_url || activeResource.file) || ''}
                  title={activeResource.content_json?.episode_title || activeResource.title}
                  summary={activeResource.content_json?.summary || activeResource.content_text || undefined}
                  keyTakeaways={activeResource.content_json?.key_takeaways || []}
                  person1={activeResource.content_json?.person1}
                  person2={activeResource.content_json?.person2}
                  chapters={activeResource.content_json?.chapters || []}
                  transcript={activeResource.content_json?.transcript || []}
                  durationSeconds={activeResource.duration_seconds}
                  ttsModel={activeResource.content_json?.tts_model}
                  storageKey={`lp_audio_pos:${activeResource.id}`}
                />
              </div>
            ) : activeView?.type === 'notes' && activeResource ? (
              /* ── Note resource view ────────────────────────────────── */
              <div className="p-8">
                <h2 className="text-lg font-semibold text-neutral-900 mb-4 flex items-center gap-2">
                  <FileText className="w-5 h-5 text-neutral-700" />
                  {activeResource.title}
                </h2>
                <MarkdownRenderer content={activeResource.content_text || ''} />
              </div>
            ) : (
              /* ── Default: text reading view + persisted remediation notes ── */
              <div className="p-4 sm:p-8 space-y-6">
                {content.reviewStatus === 'needs_review' && (
                  <div
                    role="alert"
                    className="rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-950 flex items-start gap-2.5"
                  >
                    <AlertCircle className="w-4 h-4 text-amber-700 shrink-0 mt-0.5" />
                    <div className="space-y-1">
                      <p className="font-semibold">Needs Review — Unverified AI Draft</p>
                      <p className="text-amber-900/90">
                        {content.reviewFeedback
                          ? content.reviewFeedback
                          : 'Our automated quality check flagged sections of this generated lesson for review. Verify critical formulas or facts against authoritative references before relying on them.'}
                      </p>
                    </div>
                  </div>
                )}
                <MarkdownRenderer content={content.content} />

                {remediationNotes.length > 0 && (
                  <div className="pt-6 border-t border-neutral-200 space-y-3">
                    <h2 className="text-base font-semibold text-amber-900 flex items-center gap-2">
                      <Sparkles className="w-4 h-4 text-amber-600" />
                      Targeted Review Notes ({remediationNotes.length})
                    </h2>
                    <div className="space-y-2">
                      {remediationNotes.map((note, idx) => (
                        <details
                          key={`${note.sub_topic}-${idx}`}
                          className="rounded-xl border border-amber-200 bg-amber-50/60 p-4"
                        >
                          <summary className="cursor-pointer font-medium text-sm text-amber-950">
                            {note.sub_topic}
                          </summary>
                          <div className="mt-3 pt-3 border-t border-amber-200/70">
                            <MarkdownRenderer content={note.content} className="text-sm" />
                          </div>
                        </details>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}
          </>
        ) : (
          /* Generate CTA */
          <div className="flex flex-col items-center justify-center py-20">
            <div className="w-16 h-16 bg-neutral-100 rounded-2xl flex items-center justify-center mb-4">
              <BookOpen className="w-8 h-8 text-neutral-700" />
            </div>
            <h2 className="text-lg font-semibold text-neutral-900 mb-2">
              Ready to learn?
            </h2>
            <p className="text-neutral-500 text-sm mb-6 text-center max-w-md">
              Generate AI-powered content personalized to your learning level
              and style for &quot;{currentTopic.topic_name}&quot;.
            </p>
            <Button onClick={handleGenerate} size="lg">
              <Sparkles className="w-4 h-4 mr-2" />
              Generate Content
            </Button>
          </div>
        )}
      </div>

      {/* Completion & Navigation */}
      <div className="mt-6">
        <Separator className="mb-6" />

        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          {/* Previous */}
          <div>
            {prev ? (
              <Button
                variant="outline"
                onClick={() => navigateToTopic(prev)}
                className="gap-2 w-full sm:w-auto"
              >
                <ChevronLeft className="w-4 h-4" />
                Previous Topic
              </Button>
            ) : (
              <div className="hidden sm:block" />
            )}
          </div>

          {/* Mark Complete / Quiz */}
          {content && (
            <Button
              variant={isComplete ? 'outline' : 'default'}
              onClick={handleToggleCompletion}
              className={cn(
                'gap-2 w-full sm:w-auto',
                isComplete &&
                  'border-emerald-300 text-emerald-800 hover:bg-emerald-50'
              )}
            >
              {isComplete ? (
                <>
                  <CheckCircle2 className="w-4 h-4" />
                  Mastered — Retake Quiz
                </>
              ) : topicMeta?.status === 'needs_review' ? (
                <>
                  <ClipboardCheck className="w-4 h-4" />
                  Retry Quiz{topicMeta.bestQuizScore != null ? ` (Best: ${Math.round(topicMeta.bestQuizScore)}%)` : ''}
                </>
              ) : (
                <>
                  <ClipboardCheck className="w-4 h-4" />
                  Take Quiz & Complete
                </>
              )}
            </Button>
          )}

          {/* Next */}
          <div>
            {next ? (
              <Button onClick={() => navigateToTopic(next)} className="gap-2 w-full sm:w-auto">
                Next Topic
                <ChevronRight className="w-4 h-4" />
              </Button>
            ) : nextModuleLocked ? (
              <div className="flex flex-col sm:items-end gap-1">
                <Button disabled className="gap-2 opacity-60 cursor-not-allowed w-full sm:w-auto">
                  <Lock className="w-4 h-4" />
                  Next Module Locked
                </Button>
                <p className="text-xs text-gray-500">
                  Master all topics (80%+) to unlock
                </p>
              </div>
            ) : (
              <Button
                onClick={() => navigate(`/course/${enrollmentId}`)}
                className="gap-2 w-full sm:w-auto"
              >
                Back to Overview
                <ChevronRight className="w-4 h-4" />
              </Button>
            )}
          </div>
        </div>
      </div>

      {/* Quiz Overlay — triggered when user clicks "Take Quiz & Complete" */}
      {eId && content && (
        <TopicQuizOverlay
          open={quizOverlayOpen}
          onOpenChange={setQuizOverlayOpen}
          enrollmentId={eId}
          moduleIndex={mIdx}
          topicIndex={tIdx}
          onComplete={handleQuizComplete}
        />
      )}

      {/* Course Structure Dialog */}
      {syllabus && eId && (
        <CourseStructureDialog
          open={structureDialogOpen}
          onOpenChange={setStructureDialogOpen}
          syllabus={syllabus}
          courseName={courseName}
          enrollmentId={eId}
          topicCompletion={topicCompletion}
          onNavigateToTopic={(moduleIndex, topicIndex) => {
            navigate(`/course/${enrollmentId}/module/${moduleIndex}/topic/${topicIndex}`);
          }}
        />
      )}
    </div>
  );
}
