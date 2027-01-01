import { useState, useEffect, useCallback } from 'react';
import {
  Loader2,
  CheckCircle2,
  XCircle,
  AlertTriangle,
  Sparkles,
  ArrowRight,
  BookOpen,
} from 'lucide-react';
import { useAppDispatch, useAppSelector } from '../../store';
import {
  generateTopicQuiz,
  evaluateTopicQuiz,
  generateRemediationContent,
  skipTopicAhead,
} from '../../store/slices/syllabusSlice';
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from './ui/dialog';
import { Button } from './ui/button';
import { Badge } from './ui/badge';
import { cn } from './ui/utils';

interface TopicQuizOverlayProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  enrollmentId: string | number;
  moduleIndex: number;
  topicIndex: number;
  onComplete: () => void; // called when quiz is passed or user proceeds
}

type QuizStep = 'loading' | 'quiz' | 'evaluating' | 'results';

export function TopicQuizOverlay({
  open,
  onOpenChange,
  enrollmentId,
  moduleIndex,
  topicIndex,
  onComplete,
}: TopicQuizOverlayProps) {
  const dispatch = useAppDispatch();
  const topicKey = `${enrollmentId}-${moduleIndex}-${topicIndex}`;

  const {
    syllabus,
    generatedContent,
    generatedQuizzes,
    quizResults,
    quizLoading,
    quizEvaluating,
    quizErrors,
    remediationLoading,
  } = useAppSelector((state) => state.syllabus);

  const content = generatedContent[topicKey];
  const quiz = generatedQuizzes[topicKey];
  const quizResult = quizResults[topicKey];
  const quizError = quizErrors?.[topicKey] || null;
  const isQuizLoading = !!quizLoading[topicKey];
  const isQuizEvaluating = !!quizEvaluating[topicKey];
  const isRemediationLoading = !!remediationLoading[topicKey];

  const currentModule = syllabus?.modules[moduleIndex];
  const currentTopic = currentModule?.topics[topicIndex];

  const [quizAnswers, setQuizAnswers] = useState<Record<number, string>>({});
  const [step, setStep] = useState<QuizStep>('loading');
  const [remediationTriggered, setRemediationTriggered] = useState(false);
  const [hasSubmittedThisSession, setHasSubmittedThisSession] = useState(false);
  const [skipping, setSkipping] = useState(false);

  // Determine step based on state
  useEffect(() => {
    if (isQuizLoading) {
      setStep('loading');
    } else if (isQuizEvaluating) {
      setStep('evaluating');
    } else if (hasSubmittedThisSession && quizResult) {
      setStep('results');
    } else if (quiz) {
      setStep('quiz');
    } else if (quizResult) {
      setStep('results');
    } else {
      setStep('loading');
    }
  }, [isQuizLoading, isQuizEvaluating, hasSubmittedThisSession, quizResult, quiz]);

  // Auto-generate quiz only when opening a topic with no existing quiz AND no prior result (avoids extra LLM calls!)
  useEffect(() => {
    if (open && !quiz && !quizResult && !isQuizLoading && content && currentTopic) {
      dispatch(
        generateTopicQuiz({
          lessonId: content.lessonId,
          topicName: currentTopic.topic_name,
          moduleIndex,
          topicIndex,
        })
      );
    }
  }, [open, quiz, quizResult, isQuizLoading, content, currentTopic, dispatch, moduleIndex, topicIndex]);

  // Reset answers when quiz changes
  useEffect(() => {
    setQuizAnswers({});
    setRemediationTriggered(false);
    setHasSubmittedThisSession(false);
  }, [topicKey]);

  const handleSubmitQuiz = useCallback(() => {
    if (!currentModule || !quiz) return;
    const answers = quiz.questions.map((_, i) => quizAnswers[i] || '');
    const questionIds = quiz.questions.map((q) => q.id!);
    const moduleId = currentModule.order ?? (moduleIndex + 1);
    setHasSubmittedThisSession(true);

    dispatch(
      evaluateTopicQuiz({
        enrollmentId,
        moduleId,
        lessonId: content?.lessonId,
        quizSessionId: quiz.quizSessionId ?? undefined,
        questionIds,
        answers,
        moduleIndex,
        topicIndex,
      })
    );
  }, [dispatch, enrollmentId, currentModule, content, quiz, quizAnswers, moduleIndex, topicIndex]);

  const handleRetryQuiz = useCallback(() => {
    if (!content || !currentTopic) return;
    setQuizAnswers({});
    setRemediationTriggered(false);
    setHasSubmittedThisSession(false);
    setStep('loading');
    // Always fetch a fresh single-use QuizSession on retry.
    dispatch(
      generateTopicQuiz({
        lessonId: content.lessonId,
        topicName: currentTopic.topic_name,
        moduleIndex,
        topicIndex,
      })
    );
  }, [content, currentTopic, dispatch, moduleIndex, topicIndex]);

  const handleGenerateRemediation = useCallback(() => {
    if (!content || !quizResult || !currentTopic || remediationTriggered) return;
    setRemediationTriggered(true);
    dispatch(
      generateRemediationContent({
        enrollmentId,
        lessonId: content.lessonId,
        topicName: currentTopic.topic_name,
        weakAreas: quizResult.weakAreas,
        moduleIndex,
        topicIndex,
      })
    );
  }, [dispatch, enrollmentId, content, quizResult, currentTopic, moduleIndex, topicIndex, remediationTriggered]);

  const handleProceedAfterPass = useCallback(() => {
    // Mastery completion is already recorded authoritatively by EvaluateTopicQuizView.
    onOpenChange(false);
    onComplete();
  }, [onOpenChange, onComplete]);

  const handleSkipAheadNotMastered = useCallback(async () => {
    if (!content?.lessonId) {
      onOpenChange(false);
      return;
    }
    setSkipping(true);
    try {
      await dispatch(
        skipTopicAhead({
          enrollmentId,
          lessonId: content.lessonId,
          moduleIndex,
          topicIndex,
        })
      );
      onOpenChange(false);
    } finally {
      setSkipping(false);
    }
  }, [dispatch, enrollmentId, content?.lessonId, moduleIndex, topicIndex, onOpenChange]);

  const passThreshold = quizResult?.passThreshold ?? 80;
  const passed =
    !!quizResult &&
    (typeof quizResult.passed === 'boolean'
      ? quizResult.passed
      : quizResult.scorePercent >= passThreshold);
  const failed = !!quizResult && !passed;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-2xl max-h-[85vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <BookOpen className="w-5 h-5 text-blue-500" />
            Knowledge Check
          </DialogTitle>
          <DialogDescription>
            {currentTopic?.topic_name} — Let's test your understanding before moving on
          </DialogDescription>
        </DialogHeader>

        {/* Quiz error state (expired/replayed session, network, etc.) */}
        {quizError && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800 flex flex-wrap items-center justify-between gap-2">
            <span>{quizError}</span>
            <Button
              size="sm"
              variant="outline"
              onClick={handleRetryQuiz}
              className="border-red-300 text-red-900 hover:bg-red-100"
            >
              Generate Fresh Quiz
            </Button>
          </div>
        )}

        {/* Loading state */}
        {step === 'loading' && (
          <div className="flex flex-col items-center justify-center py-12">
            <Loader2 className="w-8 h-8 animate-spin text-blue-500 mb-4" />
            <p className="text-gray-500 text-sm">
              Generating quiz questions from your lesson...
            </p>
            <p className="text-gray-400 text-xs mt-1">This may take a moment</p>
          </div>
        )}

        {/* Quiz questions */}
        {step === 'quiz' && quiz && (
          <div className="space-y-6 py-2">
            <div className="bg-blue-50 text-blue-700 rounded-lg px-4 py-2 text-sm flex flex-wrap items-center justify-between gap-2">
              <span>Answer all {quiz.questions.length} questions to check your understanding.</span>
              <Badge variant="secondary" className="bg-white text-blue-800 border border-blue-200">
                Pass threshold: {passThreshold}%
              </Badge>
            </div>
            {quiz.questions.map((q, qIdx) => (
              <div key={qIdx} className="space-y-2">
                <p className="text-sm font-medium text-gray-900">
                  {qIdx + 1}. {q.question || q.question_text}
                </p>
                <div className="space-y-1.5">
                  {q.options.map((option, oIdx) => (
                    <button
                      key={oIdx}
                      onClick={() =>
                        setQuizAnswers((prev) => ({
                          ...prev,
                          [qIdx]: option,
                        }))
                      }
                      className={cn(
                        'w-full text-left px-4 py-2.5 rounded-lg text-sm transition-all border',
                        quizAnswers[qIdx] === option
                          ? 'bg-blue-50 border-blue-300 text-blue-800 font-medium'
                          : 'bg-white border-gray-200 text-gray-700 hover:bg-gray-50 hover:border-gray-300'
                      )}
                    >
                      {option}
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}

        {/* Evaluating state */}
        {step === 'evaluating' && (
          <div className="flex flex-col items-center justify-center py-12">
            <Loader2 className="w-8 h-8 animate-spin text-amber-500 mb-4" />
            <p className="text-gray-500 text-sm">Evaluating your answers...</p>
          </div>
        )}

        {/* Results */}
        {step === 'results' && quizResult && (
          <div className="space-y-4 py-2">
            {/* Score display */}
            <div
              className={cn(
                'rounded-xl p-6 text-center',
                passed ? 'bg-green-50' : 'bg-amber-50'
              )}
            >
              <div className="flex items-center justify-center gap-3 mb-2">
                {passed ? (
                  <CheckCircle2 className="w-8 h-8 text-green-500" />
                ) : (
                  <AlertTriangle className="w-8 h-8 text-amber-500" />
                )}
                <span className="text-3xl font-bold text-gray-900">
                  {quizResult.scorePercent}%
                </span>
              </div>
              <p className="text-sm text-gray-600">
                {quizResult.correctCount} out of {quizResult.totalQuestions} correct • Pass threshold: {passThreshold}%
              </p>
              <div className="mt-2 flex items-center justify-center gap-2">
                <Badge
                  className={cn(
                    passed
                      ? 'bg-emerald-600 text-white'
                      : 'bg-amber-600 text-white'
                  )}
                >
                  {passed ? 'Passed — Mastered' : 'Needs Review — Retry Required'}
                </Badge>
              </div>
              <p className={cn('text-sm font-medium mt-2', passed ? 'text-green-700' : 'text-amber-700')}>
                {passed
                  ? `Great job! You met the ${passThreshold}% mastery threshold and unlocked progress.`
                  : `You must score at least ${passThreshold}% to master this lesson and unlock gated modules. Review your weak areas and retry when ready.`}
              </p>
            </div>

            {/* Weak areas */}
            {failed && quizResult.weakAreas.length > 0 && (
              <div className="space-y-3">
                <div className="flex items-center gap-2">
                  <XCircle className="w-4 h-4 text-red-400" />
                  <p className="text-sm font-medium text-gray-700">
                    Areas that need review:
                  </p>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {quizResult.weakAreas.map((area, i) => (
                    <Badge
                      key={i}
                      variant="secondary"
                      className="bg-red-50 text-red-700 text-xs"
                    >
                      {area.length > 80 ? area.slice(0, 80) + '...' : area}
                    </Badge>
                  ))}
                </div>

                {/* Generate remediation button */}
                {!remediationTriggered && (
                  <Button
                    onClick={handleGenerateRemediation}
                    className="w-full bg-amber-500 hover:bg-amber-600 text-white"
                  >
                    <Sparkles className="w-4 h-4 mr-2" />
                    Generate Review Notes for Weak Areas
                  </Button>
                )}
                {isRemediationLoading && (
                  <div className="flex items-center justify-center gap-2 py-3">
                    <Loader2 className="w-4 h-4 animate-spin text-amber-500" />
                    <span className="text-sm text-gray-500">
                      Generating focused review notes...
                    </span>
                  </div>
                )}
                {remediationTriggered && !isRemediationLoading && (
                  <div className="bg-green-50 rounded-lg px-4 py-2 text-sm text-green-700 flex items-center gap-2">
                    <CheckCircle2 className="w-4 h-4" />
                    Review notes have been added below your lesson content as expandable dropdowns.
                  </div>
                )}
              </div>
            )}
          </div>
        )}

        {/* Footer */}
        <DialogFooter>
          {step === 'quiz' && quiz && (
            <Button
              onClick={handleSubmitQuiz}
              disabled={
                Object.keys(quizAnswers).length < quiz.questions.length
              }
              className="w-full sm:w-auto"
            >
              Submit Answers
            </Button>
          )}
          {step === 'results' && passed && (
            <Button
              onClick={handleProceedAfterPass}
              className="w-full sm:w-auto bg-green-600 hover:bg-green-700"
            >
              <CheckCircle2 className="w-4 h-4 mr-2" />
              Continue to Next Topic
            </Button>
          )}
          {step === 'results' && failed && (
            <div className="flex flex-wrap gap-2 w-full sm:w-auto justify-end">
              <Button
                onClick={handleRetryQuiz}
                className="bg-neutral-900 hover:bg-neutral-800 text-white"
              >
                Retry Quiz
              </Button>
              <Button
                onClick={() => onOpenChange(false)}
                variant="secondary"
              >
                Review Content
              </Button>
              <Button
                onClick={handleSkipAheadNotMastered}
                disabled={skipping}
                variant="outline"
                className="text-amber-800 border-amber-300 hover:bg-amber-50"
              >
                {skipping ? (
                  <Loader2 className="w-4 h-4 mr-2 animate-spin" />
                ) : (
                  <ArrowRight className="w-4 h-4 mr-2" />
                )}
                Skip Ahead (Not Mastered)
              </Button>
            </div>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
