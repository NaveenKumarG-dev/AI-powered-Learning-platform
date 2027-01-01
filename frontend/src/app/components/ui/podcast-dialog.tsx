import React, { useState, useRef, useEffect } from 'react';
import {
  podcastAPI,
  mediaJobsAPI,
  getMediaUrl,
  type PodcastFormatMode,
  type MultimediaJobResponse,
} from '../../../services/api';
import { Loader2, Headphones, ChevronRight } from 'lucide-react';
import { AudioEpisodePlayer } from '../AudioEpisodePlayer';
import { PODCAST_FORMAT_OPTIONS } from '../podcastFormats';
import { Button } from './button';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from './dialog';

interface PersonaOption {
  person1: string;
  person2: string;
}

interface PodcastDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  content: string;
  topicName: string;
  lessonId?: string | number;
  enrollmentId?: string | number;
  onPodcastGenerated?: (data: { audioUrl: string; personas: PersonaOption; scenario: string; generatedAt: string }) => void;
  onComplete?: () => void; // Callback to refresh resources
}

type Step = 'personas' | 'custom-personas' | 'scenarios' | 'custom-scenario' | 'generating' | 'complete';

export function PodcastDialog({
  open,
  onOpenChange,
  content,
  topicName,
  lessonId,
  enrollmentId,
  onPodcastGenerated,
  onComplete,
}: PodcastDialogProps) {
  const [currentStep, setCurrentStep] = useState<Step>('personas');
  const [personaOptions, setPersonaOptions] = useState<PersonaOption[]>([]);
  const [selectedPersonas, setSelectedPersonas] = useState<PersonaOption | null>(null);
  const [customPerson1, setCustomPerson1] = useState<string>('');
  const [customPerson2, setCustomPerson2] = useState<string>('');
  const [scenarioOptions, setScenarioOptions] = useState<string[]>([]);
  const [customScenario, setCustomScenario] = useState<string>('');
  const [formatMode, setFormatMode] = useState<PodcastFormatMode>('detailed_discussion');
  const [activeJob, setActiveJob] = useState<MultimediaJobResponse | null>(null);
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const [episodeMeta, setEpisodeMeta] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const pollTimerRef = useRef<number | null>(null);

  const stopPolling = React.useCallback(() => {
    if (pollTimerRef.current !== null) {
      window.clearInterval(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  }, []);

  useEffect(() => stopPolling, [stopPolling]);

  const loadPersonaOptions = React.useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await podcastAPI.generatePersonaOptions(content);
      setPersonaOptions(response.options);
      setCurrentStep('personas');
    } catch (err: any) {
      setError(err.response?.data?.error || 'Failed to load persona options');
    } finally {
      setLoading(false);
    }
  }, [content]);

  // Load personas when dialog opens
  React.useEffect(() => {
    if (open && personaOptions.length === 0) {
      loadPersonaOptions();
    }
  }, [open, personaOptions.length, loadPersonaOptions]);

  const handlePersonaSelect = async (personas: PersonaOption) => {
    setSelectedPersonas(personas);
    setLoading(true);
    setError(null);

    try {
      const response = await podcastAPI.generateScenarioOptions(content, personas);
      setScenarioOptions(response.options);
      setCurrentStep('scenarios');
    } catch (err: any) {
      setError(err.response?.data?.error || 'Failed to generate scenario options');
    } finally {
      setLoading(false);
    }
  };

  const handleCustomPersonaClick = () => {
    setCurrentStep('custom-personas');
  };

  const handleCustomPersonaSubmit = async () => {
    if (!customPerson1.trim() || !customPerson2.trim()) {
      setError('Please enter both persona names');
      return;
    }

    const customPersonas = {
      person1: customPerson1.trim(),
      person2: customPerson2.trim(),
    };

    setSelectedPersonas(customPersonas);
    setLoading(true);
    setError(null);

    try {
      const response = await podcastAPI.generateScenarioOptions(content, customPersonas);
      setScenarioOptions(response.options);
      setCurrentStep('scenarios');
    } catch (err: any) {
      setError(err.response?.data?.error || 'Failed to generate scenario options');
    } finally {
      setLoading(false);
    }
  };

  const handleCustomScenarioClick = () => {
    setCurrentStep('custom-scenario');
  };

  const startPodcastJob = async (scenario: string, fallbackStep: Step) => {
    setCurrentStep('generating');
    setLoading(true);
    setError(null);
    stopPolling();

    try {
      const job = await mediaJobsAPI.create({
        job_type: 'podcast',
        topic: topicName,
        text: content,
        instruction: scenario,
        person1: selectedPersonas?.person1,
        person2: selectedPersonas?.person2,
        lesson_id: lessonId,
        enrollment_id: enrollmentId,
        format_mode: formatMode,
      });
      setActiveJob(job);

      const handleTerminal = (j: MultimediaJobResponse) => {
        stopPolling();
        setLoading(false);
        if (j.status === 'completed' && j.artifact_url) {
          const sb = j.storyboard_data || {};
          setAudioUrl(j.artifact_url);
          setEpisodeMeta({
            episode_title: sb.episode_title || `${topicName} — Podcast`,
            summary: sb.summary,
            key_takeaways: sb.key_takeaways || [],
            person1: sb.person1 || selectedPersonas?.person1,
            person2: sb.person2 || selectedPersonas?.person2,
            chapters: j.chapters_data || [],
            transcript: j.transcript_data || [],
            duration_seconds: j.duration_seconds,
            tts_model: sb.tts_model || j.quality_report?.tts_model,
          });
          setCurrentStep('complete');
          if (onPodcastGenerated && selectedPersonas) {
            onPodcastGenerated({
              audioUrl: j.artifact_url,
              personas: selectedPersonas,
              scenario,
              generatedAt: new Date().toISOString(),
            });
          }
          if (onComplete && lessonId) {
            onComplete();
          }
        } else if (j.status === 'cancelled') {
          setError('Podcast generation was cancelled.');
          setCurrentStep(fallbackStep);
        } else if (j.status === 'failed') {
          setError(j.error_message || 'Podcast generation failed.');
          setCurrentStep(fallbackStep);
        }
      };

      if (job.status === 'completed' || job.status === 'failed' || job.status === 'cancelled') {
        handleTerminal(job);
        return;
      }

      pollTimerRef.current = window.setInterval(async () => {
        try {
          const updated = await mediaJobsAPI.get(job.id);
          setActiveJob(updated);
          if (
            updated.status === 'completed' ||
            updated.status === 'failed' ||
            updated.status === 'cancelled'
          ) {
            handleTerminal(updated);
          }
        } catch (pollErr: any) {
          stopPolling();
          setLoading(false);
          setError(pollErr?.response?.data?.detail || 'Failed to check podcast job status.');
          setCurrentStep(fallbackStep);
        }
      }, 3000);
    } catch (err: any) {
      setError(err.response?.data?.error || 'Failed to start podcast job');
      setCurrentStep(fallbackStep);
      setLoading(false);
    }
  };

  const handleCancelJob = async () => {
    if (!activeJob) return;
    try {
      const updated = await mediaJobsAPI.cancel(activeJob.id);
      setActiveJob(updated);
      stopPolling();
      setLoading(false);
      setError('Podcast generation cancelled.');
      setCurrentStep('scenarios');
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to cancel podcast job.');
    }
  };

  const handleCustomScenarioSubmit = async () => {
    if (!customScenario.trim()) {
      setError('Please enter a scenario description');
      return;
    }
    await startPodcastJob(customScenario.trim(), 'custom-scenario');
  };

  const handleScenarioSelect = async (scenario: string) => {
    await startPodcastJob(scenario, 'scenarios');
  };

  const handleClose = () => {
    stopPolling();
    setCurrentStep('personas');
    setPersonaOptions([]);
    setSelectedPersonas(null);
    setCustomPerson1('');
    setCustomPerson2('');
    setScenarioOptions([]);
    setCustomScenario('');
    setActiveJob(null);
    setAudioUrl(null);
    setEpisodeMeta(null);
    setError(null);
    setLoading(false);
    onOpenChange(false);
  };

  const getAudioUrl = () => getMediaUrl(audioUrl);

  return (
    <Dialog open={open} onOpenChange={handleClose}>
      <DialogContent className="max-w-2xl max-h-[80vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Headphones className="w-5 h-5 text-blue-600" />
            Generate Audio Podcast
          </DialogTitle>
          <DialogDescription>
            Convert "{topicName}" into an engaging audio conversation
          </DialogDescription>
        </DialogHeader>

        {/* Error Display */}
        {error && (
          <div className="bg-red-50 border border-red-200 text-red-800 rounded-lg p-3 text-sm">
            {error}
          </div>
        )}

        {/* Step: Personas */}
        {currentStep === 'personas' && (
          <div className="space-y-4">
            <div>
              <h3 className="font-semibold text-gray-900 mb-2">
                Choose Conversation Style
              </h3>
              <p className="text-sm text-gray-600 mb-4">
                Select the pair of personas that will discuss this topic
              </p>
            </div>

            {loading ? (
              <div className="flex items-center justify-center py-12">
                <Loader2 className="w-6 h-6 animate-spin text-blue-600" />
              </div>
            ) : (
              <div className="space-y-2">
                {personaOptions.map((option, index) => (
                  <button
                    key={index}
                    className="w-full p-3 border-2 border-gray-200 rounded-lg hover:border-blue-500 hover:bg-blue-50 transition-colors text-left flex items-center justify-between group"
                    onClick={() => handlePersonaSelect(option)}
                    disabled={loading}
                  >
                    <div className="flex items-center gap-3">
                      <div className="w-8 h-8 bg-gradient-to-br from-blue-500 to-purple-500 rounded-full flex items-center justify-center text-white font-semibold text-sm">
                        {index + 1}
                      </div>
                      <span className="font-medium text-gray-900">
                        {option.person1} ↔ {option.person2}
                      </span>
                    </div>
                    <ChevronRight className="w-5 h-5 text-gray-400 group-hover:text-blue-600" />
                  </button>
                ))}
                
                {/* Custom Personas Option */}
                <button
                  className="w-full p-3 border-2 border-dashed border-gray-300 rounded-lg hover:border-blue-500 hover:bg-blue-50 transition-colors text-left flex items-center justify-between group"
                  onClick={handleCustomPersonaClick}
                  disabled={loading}
                >
                  <div className="flex items-center gap-3">
                    <div className="w-8 h-8 bg-gradient-to-br from-orange-500 to-pink-500 rounded-full flex items-center justify-center text-white font-semibold text-sm">
                      +
                    </div>
                    <span className="font-medium text-gray-900">
                      Enter Custom Personas
                    </span>
                  </div>
                  <ChevronRight className="w-5 h-5 text-gray-400 group-hover:text-blue-600" />
                </button>
              </div>
            )}
          </div>
        )}

        {/* Step: Custom Personas Input */}
        {currentStep === 'custom-personas' && (
          <div className="space-y-4">
            <div>
              <h3 className="font-semibold text-gray-900 mb-2">
                Enter Custom Personas
              </h3>
              <p className="text-sm text-gray-600 mb-4">
                Define your own pair of personas for the conversation
              </p>
            </div>

            <div className="space-y-4">
              <div>
                <label htmlFor="person1" className="block text-sm font-medium text-gray-700 mb-2">
                  First Speaker / Character
                </label>
                <input
                  id="person1"
                  type="text"
                  value={customPerson1}
                  onChange={(e) => setCustomPerson1(e.target.value)}
                  placeholder="e.g., Data Scientist, Tech Enthusiast, Professor"
                  className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
                  disabled={loading}
                />
              </div>

              <div>
                <label htmlFor="person2" className="block text-sm font-medium text-gray-700 mb-2">
                  Second Speaker / Character
                </label>
                <input
                  id="person2"
                  type="text"
                  value={customPerson2}
                  onChange={(e) => setCustomPerson2(e.target.value)}
                  placeholder="e.g., Curious Student, Skeptic, Industry Expert"
                  className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
                  disabled={loading}
                />
              </div>

              <div className="bg-blue-50 border border-blue-200 rounded-lg p-3">
                <p className="text-sm text-blue-800">
                  <strong>Tip:</strong> Be specific with roles or viewpoints (e.g., "AI Ethics Researcher" instead of just "Researcher") for more engaging conversations.
                </p>
              </div>
            </div>

            <div className="flex gap-2">
              <Button
                variant="outline"
                onClick={() => setCurrentStep('personas')}
                className="flex-1"
                disabled={loading}
              >
                Back
              </Button>
              <Button
                onClick={handleCustomPersonaSubmit}
                className="flex-1"
                disabled={loading || !customPerson1.trim() || !customPerson2.trim()}
              >
                {loading ? (
                  <>
                    <Loader2 className="w-4 h-4 mr-2 animate-spin" />
                    Generating...
                  </>
                ) : (
                  'Continue'
                )}
              </Button>
            </div>
          </div>
        )}

        {/* Step: Scenarios */}
        {currentStep === 'scenarios' && (
          <div className="space-y-4">
            <div>
              <h3 className="font-semibold text-gray-900 mb-1">
                Choose Discussion Focus
              </h3>
              <p className="text-sm text-gray-600 mb-1">
                Selected: <span className="font-medium">{selectedPersonas?.person1}</span> and{' '}
                <span className="font-medium">{selectedPersonas?.person2}</span>
              </p>
              <p className="text-sm text-gray-500 mb-3">
                How should they approach the topic?
              </p>
              <div className="mb-4">
                <p className="text-xs font-semibold text-gray-700 mb-2">Learning Format</p>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  {PODCAST_FORMAT_OPTIONS.map((fmt) => (
                    <button
                      key={fmt.value}
                      type="button"
                      onClick={() => setFormatMode(fmt.value)}
                      className={`p-2.5 rounded-lg border text-left transition-colors ${
                        formatMode === fmt.value
                          ? 'border-blue-600 bg-blue-50 text-blue-950'
                          : 'border-gray-200 hover:border-gray-300 text-gray-800'
                      }`}
                    >
                      <p className="text-xs font-semibold">{fmt.label}</p>
                      <p className="text-[11px] text-gray-600 mt-0.5">{fmt.description}</p>
                    </button>
                  ))}
                </div>
              </div>
            </div>

            <div className="space-y-2">
              {scenarioOptions.map((option, index) => (
                <button
                  key={index}
                  className="w-full p-3 border-2 border-gray-200 rounded-lg hover:border-blue-500 hover:bg-blue-50 transition-colors text-left flex items-center justify-between group"
                  onClick={() => handleScenarioSelect(option)}
                  disabled={loading}
                >
                  <div className="flex items-center gap-3">
                    <div className="w-8 h-8 bg-gradient-to-br from-green-500 to-teal-500 rounded-full flex items-center justify-center text-white font-semibold text-sm">
                      {index + 1}
                    </div>
                    <span className="font-medium text-gray-900">{option}</span>
                  </div>
                  <ChevronRight className="w-5 h-5 text-gray-400 group-hover:text-blue-600" />
                </button>
              ))}
              
              {/* Custom Scenario Option */}
              <button
                className="w-full p-3 border-2 border-dashed border-gray-300 rounded-lg hover:border-blue-500 hover:bg-blue-50 transition-colors text-left flex items-center justify-between group"
                onClick={handleCustomScenarioClick}
                disabled={loading}
              >
                <div className="flex items-center gap-3">
                  <div className="w-8 h-8 bg-gradient-to-br from-purple-500 to-pink-500 rounded-full flex items-center justify-center text-white font-semibold text-sm">
                    +
                  </div>
                  <span className="font-medium text-gray-900">
                    Enter Custom Scenario
                  </span>
                </div>
                <ChevronRight className="w-5 h-5 text-gray-400 group-hover:text-blue-600" />
              </button>
            </div>

            <Button
              variant="outline"
              onClick={() => setCurrentStep('personas')}
              className="w-full"
            >
              Back to Personas
            </Button>
          </div>
        )}

        {/* Step: Custom Scenario Input */}
        {currentStep === 'custom-scenario' && (
          <div className="space-y-4">
            <div>
              <h3 className="font-semibold text-gray-900 mb-2">
                Enter Custom Scenario
              </h3>
              <p className="text-sm text-gray-600 mb-1">
                Selected: <span className="font-medium">{selectedPersonas?.person1}</span> and{' '}
                <span className="font-medium">{selectedPersonas?.person2}</span>
              </p>
              <p className="text-sm text-gray-500 mb-4">
                Define your own discussion focus or approach
              </p>
            </div>

            <div className="space-y-4">
              <div>
                <label htmlFor="customScenario" className="block text-sm font-medium text-gray-700 mb-2">
                  Scenario Description
                </label>
                <textarea
                  id="customScenario"
                  value={customScenario}
                  onChange={(e) => setCustomScenario(e.target.value)}
                  placeholder="e.g., Debate the ethical implications, Explain like I'm 5, Compare and contrast different approaches, Discuss real-world applications"
                  rows={4}
                  className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent resize-none"
                  disabled={loading}
                />
              </div>

              <div className="bg-purple-50 border border-purple-200 rounded-lg p-3">
                <p className="text-sm text-purple-800">
                  <strong>Tip:</strong> Be specific about the angle, depth, or style of discussion you want. Examples: "Deep technical analysis", "Beginner-friendly overview", "Critical debate of pros and cons", "Practical implementation guide"
                </p>
              </div>
            </div>

            <div className="flex gap-2">
              <Button
                variant="outline"
                onClick={() => setCurrentStep('scenarios')}
                className="flex-1"
                disabled={loading}
              >
                Back
              </Button>
              <Button
                onClick={handleCustomScenarioSubmit}
                className="flex-1"
                disabled={loading || !customScenario.trim()}
              >
                {loading ? (
                  <>
                    <Loader2 className="w-4 h-4 mr-2 animate-spin" />
                    Generating...
                  </>
                ) : (
                  'Generate Podcast'
                )}
              </Button>
            </div>
          </div>
        )}

        {/* Step: Generating */}
        {currentStep === 'generating' && (
          <div className="flex flex-col items-center justify-center py-10 space-y-4">
            <div className="relative">
              <Loader2 className="w-12 h-12 animate-spin text-blue-600" />
            </div>
            <div className="text-center space-y-1">
              <h3 className="text-lg font-semibold text-gray-900">
                Creating Your Podcast
              </h3>
              <p className="text-sm text-gray-600 max-w-md">
                {activeJob?.progress_message || 'Generating conversation script and synthesizing audio...'}
              </p>
            </div>
            <div className="w-full max-w-sm space-y-1.5">
              <div className="flex items-center justify-between text-xs text-gray-600">
                <span className="capitalize">{(activeJob?.current_stage || activeJob?.status || 'queued').replace(/_/g, ' ')}</span>
                <span className="font-mono">{activeJob?.progress_percent ?? 0}%</span>
              </div>
              <div className="h-2 w-full rounded-full bg-gray-200 overflow-hidden">
                <div
                  className="h-full bg-blue-600 transition-all"
                  style={{ width: `${Math.min(100, Math.max(4, activeJob?.progress_percent ?? 0))}%` }}
                />
              </div>
            </div>
            {activeJob && (
              <Button variant="outline" size="sm" onClick={handleCancelJob}>
                Cancel Job
              </Button>
            )}
          </div>
        )}

        {/* Step: Complete */}
        {currentStep === 'complete' && audioUrl && (
          <div className="space-y-4">
            <AudioEpisodePlayer
              audioUrl={getAudioUrl()}
              title={episodeMeta?.episode_title || `${topicName} — Podcast`}
              summary={episodeMeta?.summary}
              keyTakeaways={episodeMeta?.key_takeaways || []}
              person1={episodeMeta?.person1 || selectedPersonas?.person1}
              person2={episodeMeta?.person2 || selectedPersonas?.person2}
              chapters={episodeMeta?.chapters || []}
              transcript={episodeMeta?.transcript || []}
              durationSeconds={episodeMeta?.duration_seconds}
              ttsModel={episodeMeta?.tts_model}
            />
            <div className="flex justify-end">
              <Button variant="outline" onClick={handleClose}>
                Close
              </Button>
            </div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
