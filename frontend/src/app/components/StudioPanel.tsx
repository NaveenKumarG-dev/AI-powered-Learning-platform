import { useState, useEffect, useCallback } from 'react';
import { useNavigate, useParams } from 'react-router';
import {
  FileText,
  ListChecks,
  Video,
  Headphones,
  Sparkles,
  Loader2,
  PanelRightClose,
  PanelRightOpen,
  CheckCircle2,
  MessageSquare,
  Wrench,
  Plus,
  Network,
  Code2,
  Sparkle,
} from 'lucide-react';
import { codingAPI, courseAPI, enrollmentAPI } from '../../services/api';
import type { CodingProblem, ConceptNode, Resource } from '../../types/api';
import { useAppDispatch, useAppSelector } from '../../store';
import {
  generateTopicContent,
  generateTopicQuiz,
  generateVideo,
  pollVideoStatus,
  fetchResources,
  selectResources,
  setActiveResourceView,
  generateCourseMindMap,
  selectMindMapData,
  selectMindMapLoading,
  generateTopicMindMap,
  selectTopicMindMapData,
  selectTopicMindMapLoading,
  generateDynamicScript,
  selectDynamicScript,
  selectDynamicScriptLoading,
  selectDynamicScriptError,
} from '../../store/slices/syllabusSlice';
import { Button } from './ui/button';
import { ScrollArea } from './ui/scroll-area';
import { cn } from './ui/utils';
import { PodcastDialog } from './ui/podcast-dialog';
import { ChatPanel } from './ChatPanel';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from './ui/dialog';
import { MindMapViewer } from './MindMapViewer';
import { InteractiveGuidePanel } from './InteractiveGuidePanel';

interface StudioPanelProps {
  collapsed: boolean;
  onToggle: () => void;
}

export function StudioPanel({ collapsed, onToggle }: StudioPanelProps) {
  const dispatch = useAppDispatch();
  const navigate = useNavigate();
  const { enrollmentId, moduleIndex, topicIndex } = useParams();
  const eId = enrollmentId || null;
  const mIdx = moduleIndex ? parseInt(moduleIndex) : -1;
  const tIdx = topicIndex ? parseInt(topicIndex) : -1;
  const topicKey = `${eId}-${mIdx}-${tIdx}`;
  const isTopicView = mIdx >= 0 && tIdx >= 0;

  const {
    syllabus,
    generatedContent,
    generatedQuizzes,
    videoTasks,
    contentLoading,
    quizLoading,
    videoLoading,
  } = useAppSelector((state) => state.syllabus);

  const content = generatedContent[topicKey];
  const quiz = generatedQuizzes[topicKey];
  const videoTask = videoTasks[topicKey];
  const isContentLoading = !!contentLoading[topicKey];
  const isQuizLoading = !!quizLoading[topicKey];
  const isVideoLoading = !!videoLoading[topicKey];
  const dynamicScript = useAppSelector((state) =>
    isTopicView ? selectDynamicScript(state, mIdx, tIdx) : null
  );
  const isDynamicScriptLoading = useAppSelector((state) =>
    isTopicView ? selectDynamicScriptLoading(state, mIdx, tIdx) : false
  );
  const dynamicScriptError = useAppSelector((state) =>
    isTopicView ? selectDynamicScriptError(state, mIdx, tIdx) : null
  );

  // Get resources from database
  const resources = useAppSelector((state) =>
    content?.lessonId ? selectResources(state, content.lessonId) : []
  );

  // Quiz answer state
  const [podcastDialogOpen, setPodcastDialogOpen] = useState(false);
  const [activeTab, setActiveTab] = useState<'studio' | 'chat'>('studio');
  const [generatedPodcast, setGeneratedPodcast] = useState<{
    audioUrl: string;
    personas: { person1: string; person2: string };
    scenario: string;
    generatedAt: string;
  } | null>(null);

  const mindMapData = useAppSelector(selectMindMapData);
  const isMindMapLoading = useAppSelector(selectMindMapLoading);
  const [mindMapDialogOpen, setMindMapDialogOpen] = useState(false);
  const [activeMindMapData, setActiveMindMapData] = useState<any>(null); // Course or Topic
  const [activeMindMapTitle, setActiveMindMapTitle] = useState('Mind Map');
  const [codingProblem, setCodingProblem] = useState<CodingProblem | null>(null);
  const [codingLoading, setCodingLoading] = useState(false);
  const [codingDialogOpen, setCodingDialogOpen] = useState(false);
  const [codingError, setCodingError] = useState<string | null>(null);
  const [sampleCodeLoading, setSampleCodeLoading] = useState(false);
  const [sampleCodeError, setSampleCodeError] = useState<string | null>(null);
  const [dynamicScriptDialogOpen, setDynamicScriptDialogOpen] = useState(false);
  const [selectedPersistedScript, setSelectedPersistedScript] = useState<{
    title: string;
    overview?: string;
    blocks: any[];
  } | null>(null);
  const [conceptNodes, setConceptNodes] = useState<ConceptNode[]>([]);
  const [prefilledChatQuestion, setPrefilledChatQuestion] = useState<string | null>(null);

  useEffect(() => {
    if (!eId || !mindMapDialogOpen) return;
    enrollmentAPI.get(eId)
      .then((enr) => enr?.course?.id ? courseAPI.getConceptGraph(enr.course.id) : null)
      .then((graph) => {
        if (graph?.nodes) setConceptNodes(graph.nodes);
      })
      .catch(() => undefined);
  }, [eId, mindMapDialogOpen]);

  // Topic specific mind map state
  const topicMindMapData = useAppSelector(state => isTopicView ? selectTopicMindMapData(state, mIdx, tIdx) : null);
  const isTopicMindMapLoading = useAppSelector(state => isTopicView ? selectTopicMindMapLoading(state, mIdx, tIdx) : false);

  const handleGenerateMindMap = useCallback(() => {
    if (!eId) return;
    dispatch(generateCourseMindMap(eId));
  }, [dispatch, eId]);

  // Poll video status
  useEffect(() => {
    if (!videoTask || !isTopicView) return;
    if (videoTask.status === 'completed' || videoTask.status === 'failed') return;

    const interval = setInterval(() => {
      dispatch(
        pollVideoStatus({
          taskId: videoTask.taskId,
          moduleIndex: mIdx,
          topicIndex: tIdx,
        })
      );
    }, 5000);

    return () => clearInterval(interval);
  }, [videoTask, dispatch, mIdx, tIdx, isTopicView]);

  // Fetch resources when content is loaded
  useEffect(() => {
    if (content?.lessonId && resources.length === 0) {
      dispatch(fetchResources(content.lessonId));
    }
  }, [content?.lessonId, dispatch, resources.length]);

  // Refetch resources when video completes
  useEffect(() => {
    if (videoTask?.status === 'completed' && content?.lessonId) {
      // Wait a bit for the resource to be created in the database
      const timer = setTimeout(() => {
        dispatch(fetchResources(content.lessonId));
      }, 1000);
      return () => clearTimeout(timer);
    }
  }, [videoTask?.status, content?.lessonId, dispatch]);

  const currentTopic = syllabus?.modules[mIdx]?.topics[tIdx];
  const currentModule = syllabus?.modules[mIdx];

  // ─── Handler Functions ─────────────────────────────────────────────────────

  const handleGenerateContent = useCallback((regenerate: boolean = false) => {
    if (!eId || !currentModule || !currentTopic) return;
    dispatch(
      generateTopicContent({
        enrollmentId: eId,
        moduleId: mIdx + 1,
        topicName: currentTopic.topic_name,
        moduleIndex: mIdx,
        topicIndex: tIdx,
        regenerate,
      })
    );
  }, [dispatch, eId, currentModule, currentTopic, mIdx, tIdx]);

  const handleGenerateQuiz = useCallback(() => {
    if (!content || !currentTopic) return;
    dispatch(
      generateTopicQuiz({
        lessonId: content.lessonId,
        topicName: currentTopic.topic_name,
        moduleIndex: mIdx,
        topicIndex: tIdx,
      })
    );
  }, [dispatch, content, currentTopic, mIdx, tIdx]);

  const handleGenerateVideo = useCallback(() => {
    if (!currentTopic) {
      return;
    }

    dispatch(
      generateVideo({
        topicName: currentTopic.topic_name,
        lessonId: content?.lessonId,
        moduleIndex: mIdx,
        topicIndex: tIdx,
      })
    );
  }, [dispatch, currentTopic, content, mIdx, tIdx]);

  const handleGeneratePodcast = useCallback(() => {
    if (!content) return;
    setPodcastDialogOpen(true);
  }, [content]);

  const handleGenerateTopicMindMap = useCallback(() => {
    if (!content || !currentTopic) return;
    dispatch(
      generateTopicMindMap({
        lessonId: content.lessonId,
        topicName: currentTopic.topic_name,
        moduleIndex: mIdx,
        topicIndex: tIdx,
      })
    );
  }, [dispatch, content, currentTopic, mIdx, tIdx]);

  const handleGenerateCodingAssessment = useCallback(async () => {
    if (!eId || !currentTopic) return;

    setCodingLoading(true);
    setCodingError(null);

    try {
      const problem = await codingAPI.generateProblem({
        enrollment_id: eId,
        module_id: mIdx + 1,
        topic_name: currentTopic.topic_name,
        regenerate: !!codingProblem,
      });

      setCodingProblem(problem);
      if (mIdx >= 0 && tIdx >= 0) {
        navigate(`/course/${eId}/module/${mIdx}/topic/${tIdx}/coding/${problem.id}`);
      } else {
        setCodingDialogOpen(true);
      }

      if (problem.lesson) {
        dispatch(fetchResources(problem.lesson));
      } else if (content?.lessonId) {
        dispatch(fetchResources(content.lessonId));
      }
    } catch (error: any) {
      const message =
        error?.response?.data?.error ||
        error?.message ||
        'Failed to generate coding assessment';
      setCodingError(message);
    } finally {
      setCodingLoading(false);
    }
  }, [eId, currentTopic, mIdx, tIdx, navigate, codingProblem, content?.lessonId, dispatch]);

  const handleGenerateDynamicScript = useCallback(async () => {
    if (!eId || !currentTopic) return;

    const action = await dispatch(
      generateDynamicScript({
        enrollmentId: eId,
        moduleId: mIdx + 1,
        topicName: currentTopic.topic_name,
        moduleIndex: mIdx,
        topicIndex: tIdx,
        regenerate: !!dynamicScript,
      })
    );

    if (generateDynamicScript.fulfilled.match(action)) {
      dispatch(
        setActiveResourceView({
          moduleIndex: mIdx,
          topicIndex: tIdx,
          view: { type: 'dynamic-script' },
        })
      );
      dispatch(fetchResources(action.payload.lesson_id));
    }
  }, [dispatch, eId, currentTopic, mIdx, tIdx, dynamicScript]);

  const handleGenerateSampleCode = useCallback(async () => {
    if (!eId || !currentTopic) return;

    setSampleCodeLoading(true);
    setSampleCodeError(null);
    try {
      const resource = await codingAPI.generateSampleCode({
        enrollment_id: eId,
        module_id: mIdx + 1,
        topic_name: currentTopic.topic_name,
      });

      if (resource.lesson) {
        dispatch(fetchResources(resource.lesson));
      } else if (content?.lessonId) {
        dispatch(fetchResources(content.lessonId));
      }

      dispatch(
        setActiveResourceView({
          moduleIndex: mIdx,
          topicIndex: tIdx,
          view: { type: 'code', resourceId: resource.id },
        })
      );
    } catch (error: any) {
      setSampleCodeError(
        error?.response?.data?.error || error?.message || 'Failed to generate sample code'
      );
    } finally {
      setSampleCodeLoading(false);
    }
  }, [eId, currentTopic, mIdx, tIdx, content?.lessonId, dispatch]);

  const handleOpenCodingResource = useCallback(async (resource: Resource) => {
    const problemId = resource.content_json?.coding_problem_id;
    if (!problemId) return;

    setCodingLoading(true);
    setCodingError(null);
    try {
      const problem = await codingAPI.getProblem(problemId);
      setCodingProblem(problem);
      if (eId !== null && mIdx >= 0 && tIdx >= 0) {
        navigate(`/course/${eId}/module/${mIdx}/topic/${tIdx}/coding/${problem.id}`);
      } else {
        setCodingDialogOpen(true);
      }
    } catch (error: any) {
      const message =
        error?.response?.data?.error ||
        error?.message ||
        'Failed to open coding assessment';
      setCodingError(message);
    } finally {
      setCodingLoading(false);
    }
  }, [eId, mIdx, tIdx, navigate]);

  const openMindMapDialog = (data: any, title: string) => {
    setActiveMindMapData(data);
    setActiveMindMapTitle(title);
    setMindMapDialogOpen(true);
  };

  // Reset podcast when topic changes
  useEffect(() => {
    setGeneratedPodcast(null);
    setDynamicScriptDialogOpen(false);
    setSelectedPersistedScript(null);
  }, [topicKey]);

  // ─── Collapsed state ──────────────────────────────────────────────────────

  if (collapsed) {
    return (
      <div className="w-14 bg-[#fcfbf9] border-l border-black/10 flex flex-col items-center pt-4 shrink-0">
        <Button
          variant="ghost"
          size="icon"
          onClick={onToggle}
          className="text-gray-500 hover:text-gray-900 hover:bg-gray-100"
        >
          <PanelRightOpen className="w-5 h-5" />
        </Button>
      </div>
    );
  }

  // ─── Tool card component ───────────────────────────────────────────────────

  const ToolCard = ({
    icon: Icon,
    label,
    bgColor,
    hasData,
    isLoading,
    onGenerate,
    disabled,
    children,
  }: {
    icon: React.ElementType;
    label: string;
    bgColor: string;
    hasData: boolean;
    isLoading: boolean;
    onGenerate: () => void;
    disabled?: boolean;
    children?: React.ReactNode;
  }) => {
    return (
      <div className={cn('rounded-2xl border border-black/10 p-3.5 space-y-3.5 shadow-sm', bgColor)}>
        {/* Header */}
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-lg bg-neutral-900 flex items-center justify-center shrink-0">
            <Icon className="w-5 h-5 text-white" />
          </div>
          <div className="flex-1 min-w-0">
            <p className="text-sm font-medium text-neutral-900">{label}</p>
            {hasData && (
              <p className="text-[10px] text-neutral-500">Generated</p>
            )}
          </div>
          {hasData && (
            <CheckCircle2 className="w-4 h-4 text-neutral-700" />
          )}
        </div>

        {/* Content */}
        {hasData && (
          <div className="bg-neutral-100 rounded-lg p-3 space-y-3">
            {children}
          </div>
        )}

        {/* Loading State */}
        {isLoading && (
          <div className="flex items-center justify-center gap-2 py-4 text-neutral-600">
            <Loader2 className="w-4 h-4 animate-spin" />
            <span className="text-sm">Generating...</span>
          </div>
        )}

        {/* Generate Button - Always show when not loading */}
        {!isLoading && !disabled && (
          <Button
            size="sm"
            onClick={onGenerate}
            className="w-full bg-neutral-900 hover:bg-neutral-800 text-white border-0"
          >
            <Sparkles className="w-4 h-4 mr-2" />
            {hasData ? `Generate New ${label}` : `Generate ${label}`}
          </Button>
        )}

        {!isLoading && disabled && (
          <Button
            size="sm"
            disabled
            className="w-full bg-neutral-200 text-neutral-500 border-0 cursor-not-allowed"
          >
            <Sparkles className="w-4 h-4 mr-2" />
            Generate {label}
          </Button>
        )}
      </div>
    );
  };

  // ─── Render ────────────────────────────────────────────────────────────────

  return (
    <aside className="w-[22rem] bg-[#fcfbf9] border-l border-black/10 flex flex-col h-full shrink-0">
      {/* Header with Tab Toggle */}
      <div className="p-4 border-b border-black/10">
        <div className="flex items-center justify-between mb-2">
          <div className="flex items-center gap-1 bg-black/[0.04] rounded-xl p-0.5">
            <button
              onClick={() => setActiveTab('studio')}
              className={cn(
                 'flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-all',
                activeTab === 'studio'
                  ? 'bg-white text-gray-900 shadow-sm'
                  : 'text-gray-500 hover:text-gray-700'
              )}
            >
              <Wrench className="w-3.5 h-3.5" />
              Studio
            </button>
            <button
              onClick={() => setActiveTab('chat')}
              className={cn(
                'flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium transition-all',
                activeTab === 'chat'
                  ? 'bg-neutral-900 text-white shadow-sm'
                  : 'text-gray-500 hover:text-gray-700'
              )}
            >
              <MessageSquare className="w-3.5 h-3.5" />
              Chat
            </button>
          </div>
           <Button
            variant="ghost"
            size="icon"
            onClick={onToggle}
            className="text-gray-500 hover:text-gray-900 hover:bg-gray-100 h-7 w-7"
          >
            <PanelRightClose className="w-4 h-4" />
          </Button>
        </div>
      </div>

      {/* Chat Tab */}
      {activeTab === 'chat' ? (
        <ChatPanel
          topicName={currentTopic?.topic_name || ''}
          courseName={syllabus?.course_name || ''}
          hasContent={!!content}
          enrollmentId={eId ?? undefined}
          lessonId={content?.lessonId}
          prefilledQuestion={prefilledChatQuestion}
          onPrefillConsumed={() => setPrefilledChatQuestion(null)}
        />
      ) : (
        /* Studio Tab */
        <ScrollArea className="flex-1 overflow-y-auto">
          <div className="p-4 space-y-3">
            {!isTopicView ? (
              <div className="space-y-4">
                <div className="bg-gray-50 rounded-xl p-3 mb-4 border border-gray-100">
                  <p className="text-[10px] text-gray-500 uppercase tracking-wider mb-1">
                    Course Overview
                  </p>
                  <p className="text-sm text-gray-900 font-medium">
                    {syllabus?.course_name || 'Course Dashboard'}
                  </p>
                </div>

                <ToolCard
                  icon={Network}
                  label="Course Mind Map"
                  bgColor="bg-white"
                  hasData={!!mindMapData}
                  isLoading={isMindMapLoading}
                  onGenerate={handleGenerateMindMap}
                />

                {mindMapData && (
                  <div className="pt-4 border-t border-gray-100 space-y-2">
                    <button
                      onClick={() => setMindMapDialogOpen(true)}
                      className="w-full flex items-center gap-3 p-2 rounded-lg hover:bg-gray-50 transition-colors text-left"
                    >
                      <Network className="w-4 h-4 text-neutral-700 shrink-0" />
                      <div className="flex-1 min-w-0">
                        <p className="text-sm text-gray-700 truncate">
                          Course Mind Map
                        </p>
                        <p className="text-[10px] text-gray-500">
                          {mindMapData.level}
                        </p>
                      </div>
                    </button>
                  </div>
                )}
              </div>
            ) : (
              <>
                {/* Current topic info */}
                <div className="bg-gray-50 rounded-xl p-3 mb-4 border border-gray-100">
                  <p className="text-[10px] text-gray-500 uppercase tracking-wider mb-1">
                    Current Topic
                  </p>
                  <p className="text-sm text-gray-900 font-medium">
                    {currentTopic?.topic_name || 'Unknown Topic'}
                  </p>
                </div>

                <div className="space-y-2">
                  <p className="text-[10px] uppercase tracking-[0.14em] text-neutral-500">Generate</p>
                </div>
                {/* Tool Cards Grid */}
                <ToolCard
                  icon={FileText}
                  label="Notes"
                  bgColor="bg-white"
                  hasData={!!content}
                  isLoading={isContentLoading}
                  onGenerate={() => handleGenerateContent(!!content)}
                />

                <ToolCard
                  icon={ListChecks}
                  label="Quiz"
                  bgColor="bg-white"
                  hasData={!!quiz}
                  isLoading={isQuizLoading}
                  onGenerate={handleGenerateQuiz}
                  disabled={!content}
                />

                <ToolCard
                  icon={Video}
                  label="Video"
                  bgColor="bg-white"
                  hasData={
                    videoTask?.status === 'completed' ||
                    resources.some(r => r.resource_type === 'video')
                  }
                  isLoading={
                    isVideoLoading ||
                    videoTask?.status === 'pending' ||
                    videoTask?.status === 'processing'
                  }
                  onGenerate={handleGenerateVideo}
                />

                <ToolCard
                  icon={Headphones}
                  label="Podcast"
                  bgColor="bg-white"
                  hasData={
                    !!generatedPodcast ||
                    resources.some(r => r.resource_type === 'audio')
                  }
                  isLoading={false}
                  onGenerate={handleGeneratePodcast}
                  disabled={!content}
                />

                <ToolCard
                  icon={Network}
                  label="Mind Map"
                  bgColor="bg-white"
                  hasData={!!topicMindMapData}
                  isLoading={isTopicMindMapLoading}
                  onGenerate={handleGenerateTopicMindMap}
                  disabled={!content}
                />

                <ToolCard
                  icon={Code2}
                  label="Try Yourself"
                  bgColor="bg-white"
                  hasData={
                    !!codingProblem ||
                    resources.some((r) => r.resource_type === 'code_exercise')
                  }
                  isLoading={codingLoading}
                  onGenerate={handleGenerateCodingAssessment}
                >
                  {codingProblem && (
                    <p className="text-[11px] text-neutral-700 line-clamp-2">
                      {codingProblem.title}
                    </p>
                  )}
                  {codingError && (
                    <p className="text-[11px] text-red-700">{codingError}</p>
                  )}
                </ToolCard>

                <ToolCard
                  icon={Code2}
                  label="Sample Code"
                  bgColor="bg-white"
                  hasData={resources.some((r) => r.resource_type === 'code_exercise' && r.content_json?.mode === 'sample_code')}
                  isLoading={sampleCodeLoading}
                  onGenerate={handleGenerateSampleCode}
                  disabled={!content}
                >
                  {sampleCodeError && <p className="text-[11px] text-red-700">{sampleCodeError}</p>}
                </ToolCard>

                <ToolCard
                  icon={Sparkle}
                  label="Dynamic Script"
                  bgColor="bg-white"
                  hasData={!!dynamicScript && dynamicScript.blocks.length > 0}
                  isLoading={isDynamicScriptLoading}
                  onGenerate={handleGenerateDynamicScript}
                >
                  {dynamicScript && (
                    <>
                      <p className="text-[11px] text-neutral-800 line-clamp-1">
                        {dynamicScript.title}
                      </p>
                      <p className="text-[11px] text-neutral-500">
                        {dynamicScript.blocks.length} block{dynamicScript.blocks.length === 1 ? '' : 's'}
                      </p>
                    </>
                  )}
                  {dynamicScriptError && (
                    <p className="text-[11px] text-red-700">{dynamicScriptError}</p>
                  )}
                </ToolCard>

                 {/* Generated Content list */}
                  {(content || quiz || videoTask || generatedPodcast || dynamicScript || resources.length > 0) && (
                  <div className="pt-4 border-t border-black/10 space-y-2">
                    <div className="flex items-center justify-between mb-2">
                      <p className="text-[10px] text-neutral-500 uppercase tracking-[0.14em]">
                        Generated Resources
                      </p>
                      {/* Create Note button */}
                      {content && (
                        <button
                          onClick={() =>
                            dispatch(
                              setActiveResourceView({
                                moduleIndex: mIdx,
                                topicIndex: tIdx,
                                view: { type: 'create-note' },
                              })
                            )
                          }
                          className="flex items-center gap-1 text-[10px] text-neutral-700 hover:text-neutral-900 transition-colors"
                        >
                          <Plus className="w-3 h-3" />
                          New Note
                        </button>
                      )}
                    </div>

                    {/* Notes — click to switch center view to text reading */}
                    {content && (
                      <button
                        onClick={() =>
                          dispatch(
                            setActiveResourceView({
                              moduleIndex: mIdx,
                              topicIndex: tIdx,
                              view: null,
                            })
                          )
                        }
                        className="w-full flex items-center gap-3 p-2 rounded-lg hover:bg-gray-50 transition-colors text-left"
                      >
                        <FileText className="w-4 h-4 text-neutral-700 shrink-0" />
                        <div className="flex-1 min-w-0">
                          <p className="text-sm text-gray-700 truncate">
                            {currentTopic?.topic_name} - Notes
                          </p>
                          <p className="text-[10px] text-gray-500">
                            {content.generatedAt
                              ? new Date(content.generatedAt).toLocaleDateString()
                              : ''}
                          </p>
                        </div>
                      </button>
                    )}

                    {/* Topic Mind Map (session or persisted DB resource) */}
                    {topicMindMapData ? (
                      <button
                        onClick={() => openMindMapDialog(topicMindMapData, `${currentTopic?.topic_name} - Mind Map`)}
                        className="w-full flex items-center gap-3 p-2 rounded-lg hover:bg-neutral-50 transition-colors text-left"
                      >
                        <Network className="w-4 h-4 text-neutral-700 shrink-0" />
                        <div className="flex-1 min-w-0">
                          <p className="text-sm text-gray-700 truncate">
                            {currentTopic?.topic_name} - Mind Map
                          </p>
                          <p className="text-[10px] text-gray-500">
                            {topicMindMapData.level}
                          </p>
                        </div>
                      </button>
                    ) : (
                      resources
                        .filter((r) => r.resource_type === 'mindmap' && r.content_json)
                        .map((resource) => (
                          <button
                            key={resource.id}
                            onClick={() => openMindMapDialog(resource.content_json, resource.title)}
                            className="w-full flex items-center gap-3 p-2 rounded-lg hover:bg-neutral-50 transition-colors text-left"
                          >
                            <Network className="w-4 h-4 text-neutral-700 shrink-0" />
                            <div className="flex-1 min-w-0">
                              <p className="text-sm text-gray-700 truncate">{resource.title}</p>
                              <p className="text-[10px] text-gray-500">Saved mind map</p>
                            </div>
                          </button>
                        ))
                    )}

                    {/* All notes (AI-generated and user-created) */}
                    {resources
                      .filter((r) => r.resource_type === 'notes')
                      .map((resource) => (
                        <button
                          key={resource.id}
                          onClick={() =>
                            dispatch(
                              setActiveResourceView({
                                moduleIndex: mIdx,
                                topicIndex: tIdx,
                                view: { type: 'notes', resourceId: resource.id },
                              })
                            )
                          }
                          className="w-full flex items-center gap-3 p-2 rounded-lg hover:bg-gray-50 transition-colors text-left"
                        >
                          <FileText className="w-4 h-4 text-neutral-700 shrink-0" />
                          <div className="flex-1 min-w-0">
                            <p className="text-sm text-gray-700 truncate">
                              {resource.title}
                            </p>
                            <p className="text-[10px] text-gray-500">
                              {resource.created_at
                                ? new Date(resource.created_at).toLocaleDateString()
                                : ''}
                            </p>
                          </div>
                        </button>
                      ))}

                    {quiz && (
                      <div className="w-full flex items-center gap-3 p-2 rounded-lg bg-gray-50 border border-gray-100">
                        <ListChecks className="w-4 h-4 text-neutral-700 shrink-0" />
                        <div className="flex-1 min-w-0">
                          <p className="text-sm text-gray-700 truncate">
                            {currentTopic?.topic_name} - Quiz
                          </p>
                          <p className="text-[10px] text-gray-500">
                            {quiz.generatedAt
                              ? new Date(quiz.generatedAt).toLocaleDateString()
                              : ''}
                          </p>
                        </div>
                      </div>
                    )}

                    {dynamicScript ? (
                      <button
                        onClick={() => {
                          setSelectedPersistedScript(null);
                          dispatch(
                            setActiveResourceView({
                              moduleIndex: mIdx,
                              topicIndex: tIdx,
                              view: { type: 'dynamic-script' },
                            })
                          );
                        }}
                        className="w-full flex items-center gap-3 p-2 rounded-lg hover:bg-gray-50 transition-colors text-left"
                      >
                        <Sparkle className="w-4 h-4 text-neutral-700 shrink-0" />
                        <div className="flex-1 min-w-0">
                          <p className="text-sm text-gray-700 truncate">
                            {dynamicScript.title}
                          </p>
                          <p className="text-[10px] text-gray-500">
                            {dynamicScript.blocks.length} block{dynamicScript.blocks.length === 1 ? '' : 's'}
                          </p>
                        </div>
                      </button>
                    ) : (
                      resources
                        .filter(
                          (r) =>
                            r.resource_type === 'video_script' &&
                            r.content_json?.schema_version === '2.0' &&
                            Array.isArray(r.content_json?.blocks)
                        )
                        .map((resource) => (
                          <button
                            key={resource.id}
                            onClick={() => {
                              setSelectedPersistedScript({
                                title: resource.content_json.title || resource.title,
                                overview: resource.content_json.overview,
                                blocks: resource.content_json.blocks,
                              });
                              setDynamicScriptDialogOpen(true);
                            }}
                            className="w-full flex items-center gap-3 p-2 rounded-lg hover:bg-gray-50 transition-colors text-left"
                          >
                            <Sparkle className="w-4 h-4 text-neutral-700 shrink-0" />
                            <div className="flex-1 min-w-0">
                              <p className="text-sm text-gray-700 truncate">{resource.title}</p>
                              <p className="text-[10px] text-gray-500">
                                {resource.content_json.blocks.length} block
                                {resource.content_json.blocks.length === 1 ? '' : 's'} • Saved
                              </p>
                            </div>
                          </button>
                        ))
                    )}

                    {/* Video resources — click to switch center to video player */}
                    {resources
                      .filter((r) => r.resource_type === 'video')
                      .map((resource) => (
                        <button
                          key={resource.id}
                          onClick={() =>
                            dispatch(
                              setActiveResourceView({
                                moduleIndex: mIdx,
                                topicIndex: tIdx,
                                view: { type: 'video', resourceId: resource.id },
                              })
                            )
                          }
                          className="w-full flex items-center gap-3 p-2 rounded-lg hover:bg-gray-50 transition-colors text-left"
                        >
                          <Video className="w-4 h-4 text-neutral-700 shrink-0" />
                          <div className="flex-1 min-w-0">
                            <p className="text-sm text-gray-700 truncate">
                              {resource.title}
                            </p>
                            <p className="text-[10px] text-gray-500">
                              {resource.created_at
                                ? new Date(resource.created_at).toLocaleDateString()
                                : 'Generated'}
                            </p>
                          </div>
                        </button>
                      ))}
                    {/* Fallback to videoTask for in-progress videos */}
                    {videoTask?.status === 'completed' &&
                      resources.filter((r) => r.resource_type === 'video').length === 0 && (
                        <div className="w-full flex items-center gap-3 p-2 rounded-lg bg-gray-50 border border-gray-100">
                          <Video className="w-4 h-4 text-neutral-700 shrink-0" />
                          <div className="flex-1 min-w-0">
                            <p className="text-sm text-gray-700 truncate">
                              {currentTopic?.topic_name} - Video
                            </p>
                            <p className="text-[10px] text-gray-500">Generated</p>
                          </div>
                        </div>
                      )}

                    {/* Audio/Podcast resources — click to switch center to audio player */}
                    {resources
                      .filter((r) => r.resource_type === 'audio')
                      .map((resource) => (
                        <button
                          key={resource.id}
                          onClick={() =>
                            dispatch(
                              setActiveResourceView({
                                moduleIndex: mIdx,
                                topicIndex: tIdx,
                                view: { type: 'audio', resourceId: resource.id },
                              })
                            )
                          }
                          className="w-full flex items-center gap-3 p-2 rounded-lg hover:bg-gray-50 transition-colors text-left"
                        >
                          <Headphones className="w-4 h-4 text-neutral-700 shrink-0" />
                          <div className="flex-1 min-w-0">
                            <p className="text-sm text-gray-700 truncate">
                              {resource.title}
                            </p>
                            <p className="text-[10px] text-gray-500">
                              {resource.created_at
                                ? new Date(resource.created_at).toLocaleDateString()
                                : 'Generated'}
                            </p>
                          </div>
                        </button>
                      ))}
                    {/* Fallback to generatedPodcast for session state */}
                    {generatedPodcast &&
                      resources.filter((r) => r.resource_type === 'audio').length === 0 && (
                        <div className="w-full flex items-center gap-3 p-2 rounded-lg bg-gray-50 border border-gray-100">
                          <Headphones className="w-4 h-4 text-neutral-700 shrink-0" />
                          <div className="flex-1 min-w-0">
                            <p className="text-sm text-gray-700 truncate">
                              {currentTopic?.topic_name} - Podcast
                            </p>
                            <p className="text-[10px] text-gray-500">
                              {generatedPodcast.generatedAt
                                ? new Date(
                                  generatedPodcast.generatedAt
                                ).toLocaleDateString()
                                : 'Generated'}
                            </p>
                          </div>
                        </div>
                      )}

                    {/* Code exercises */}
                    {resources
                      .filter((r) => r.resource_type === 'code_exercise')
                      .map((resource) => (
                        <button
                          key={resource.id}
                          onClick={() => {
                            if (resource.content_json?.mode === 'sample_code') {
                              dispatch(
                                setActiveResourceView({
                                  moduleIndex: mIdx,
                                  topicIndex: tIdx,
                                  view: { type: 'code', resourceId: resource.id },
                                })
                              );
                            } else {
                              handleOpenCodingResource(resource);
                            }
                          }}
                          className="w-full flex items-center gap-3 p-2 rounded-lg hover:bg-gray-50 transition-colors text-left"
                        >
                          <Code2 className="w-4 h-4 text-neutral-700 shrink-0" />
                          <div className="flex-1 min-w-0">
                            <p className="text-sm text-gray-700 truncate">
                              {resource.title}
                            </p>
                            <p className="text-[10px] text-gray-500">
                              {resource.created_at
                                ? new Date(resource.created_at).toLocaleDateString()
                                : 'Generated'}
                            </p>
                          </div>
                        </button>
                      ))}
                  </div>
                )}
              </>
            )}
          </div>
        </ScrollArea>
      )}

      {/* Podcast Dialog */}
      {content && currentTopic && (
        <PodcastDialog
          open={podcastDialogOpen}
          onOpenChange={setPodcastDialogOpen}
          content={content.content}
          topicName={currentTopic.topic_name}
          lessonId={content.lessonId}
          enrollmentId={eId ?? undefined}
          onPodcastGenerated={(data) => setGeneratedPodcast(data)}
          onComplete={() => {
            // Refetch resources after podcast generation
            if (content?.lessonId) {
              dispatch(fetchResources(content.lessonId));
            }
          }}
        />
      )}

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
                onAskTutor={(conceptTitle) => {
                  setMindMapDialogOpen(false);
                  setActiveTab('chat');
                  setPrefilledChatQuestion(`Explain "${conceptTitle}" clearly in the context of this course.`);
                }}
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
                        <p className="text-xs text-gray-700"><span className="font-medium">Input:</span> {test.input_data || '(empty)'}</p>
                        <p className="text-xs text-gray-700"><span className="font-medium">Expected:</span> {test.expected_output || '(empty)'}</p>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {eId && codingProblem && (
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

      {/* Dynamic Script Dialog */}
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
              {selectedPersistedScript?.title || dynamicScript?.title || 'Interactive Study Guide'}
            </DialogTitle>
            {(selectedPersistedScript?.overview || dynamicScript?.overview) && (
              <p className="text-sm text-gray-600 mt-1">
                {selectedPersistedScript?.overview || dynamicScript?.overview}
              </p>
            )}
          </DialogHeader>

          <ScrollArea className="flex-1">
            {selectedPersistedScript || dynamicScript ? (
              <InteractiveGuidePanel
                title={(selectedPersistedScript || dynamicScript)!.title}
                overview={(selectedPersistedScript || dynamicScript)!.overview}
                blocks={(selectedPersistedScript || dynamicScript)!.blocks}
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
    </aside>
  );
}
