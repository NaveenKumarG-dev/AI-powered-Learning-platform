import React, { useState, useRef, useEffect } from 'react';
import { Sidebar } from '../components/Sidebar';
import { AudioEpisodePlayer } from '../components/AudioEpisodePlayer';
import { PODCAST_FORMAT_OPTIONS } from '../components/podcastFormats';
import {
  podcastAPI,
  mediaJobsAPI,
  getMediaUrl,
  type PodcastFormatMode,
  type MultimediaJobResponse,
} from '../../services/api';

interface PersonaOption {
  person1: string;
  person2: string;
}

type Step = 'input' | 'personas' | 'scenarios' | 'generating' | 'complete';

const PodcastPage: React.FC = () => {
  const [currentStep, setCurrentStep] = useState<Step>('input');
  const [content, setContent] = useState('');
  const [personaOptions, setPersonaOptions] = useState<PersonaOption[]>([]);
  const [selectedPersonas, setSelectedPersonas] = useState<PersonaOption | null>(null);
  const [scenarioOptions, setScenarioOptions] = useState<string[]>([]);
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const [episodeMeta, setEpisodeMeta] = useState<any>(null);
  const [lengthMode, setLengthMode] = useState<'concise' | 'standard'>('standard');
  const [formatMode, setFormatMode] = useState<PodcastFormatMode>('detailed_discussion');
  const [activeJob, setActiveJob] = useState<MultimediaJobResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const pollTimerRef = useRef<number | null>(null);

  const stopPolling = () => {
    if (pollTimerRef.current !== null) {
      window.clearInterval(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  };

  useEffect(() => stopPolling, []);

  const handleContentSubmit = async () => {
    if (!content.trim()) {
      setError('Please enter some content');
      return;
    }

    setLoading(true);
    setError(null);

    try {
      const response = await podcastAPI.generatePersonaOptions(content);
      setPersonaOptions(response.options);
      setCurrentStep('personas');
    } catch (err: any) {
      setError(err.response?.data?.error || 'Failed to generate persona options');
    } finally {
      setLoading(false);
    }
  };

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

  const handleScenarioSelect = async (scenario: string) => {
    setCurrentStep('generating');
    setLoading(true);
    setError(null);
    stopPolling();

    try {
      const topicTitle = content.trim().split('\n')[0].slice(0, 80) || 'Educational Podcast';
      const job = await mediaJobsAPI.create({
        job_type: 'podcast',
        topic: topicTitle,
        text: content,
        instruction: scenario,
        person1: selectedPersonas?.person1,
        person2: selectedPersonas?.person2,
        length_mode: lengthMode,
        format_mode: formatMode,
      });
      setActiveJob(job);

      const finish = (j: MultimediaJobResponse) => {
        stopPolling();
        setLoading(false);
        if (j.status === 'completed' && j.artifact_url) {
          const sb = j.storyboard_data || {};
          setAudioUrl(j.artifact_url);
          setEpisodeMeta({
            episode_title: sb.episode_title || 'Generated Educational Podcast',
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
        } else if (j.status === 'cancelled') {
          setError('Podcast generation was cancelled.');
          setCurrentStep('scenarios');
        } else {
          setError(j.error_message || 'Failed to generate podcast');
          setCurrentStep('scenarios');
        }
      };

      if (job.status === 'completed' || job.status === 'failed' || job.status === 'cancelled') {
        finish(job);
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
            finish(updated);
          }
        } catch (pollErr: any) {
          stopPolling();
          setLoading(false);
          setError(pollErr?.response?.data?.detail || 'Failed to poll podcast status');
          setCurrentStep('scenarios');
        }
      }, 3000);
    } catch (err: any) {
      setError(err.response?.data?.error || 'Failed to generate podcast');
      setCurrentStep('scenarios');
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
      setError(err?.response?.data?.detail || 'Failed to cancel podcast job');
    }
  };

  const resetFlow = () => {
    stopPolling();
    setCurrentStep('input');
    setContent('');
    setPersonaOptions([]);
    setSelectedPersonas(null);
    setScenarioOptions([]);
    setActiveJob(null);
    setAudioUrl(null);
    setEpisodeMeta(null);
    setError(null);
    setLoading(false);
  };

  return (
    <div className="app-shell">
      <Sidebar />
      <main className="app-main">
      <div className="app-content max-w-4xl">
        {/* Header */}
        <div className="bg-white rounded-lg shadow-sm p-6 mb-6">
          <h1 className="text-3xl font-bold text-neutral-900 mb-2">Podcast Generator</h1>
          <p className="text-neutral-600">
            Transform your content into engaging audio conversations
          </p>
        </div>

        {/* Progress Steps */}
        <div className="bg-white rounded-lg shadow-sm p-6 mb-6">
          <div className="flex items-center justify-between">
            {['Input', 'Personas', 'Scenarios', 'Generate'].map((step, index) => {
              const stepKeys: Step[] = ['input', 'personas', 'scenarios', 'generating'];
              const currentIndex = stepKeys.indexOf(currentStep);
              const stepIndex = index;
              const isActive = stepIndex === currentIndex;
              const isCompleted = stepIndex < currentIndex || currentStep === 'complete';

              return (
                <React.Fragment key={step}>
                  <div className="flex flex-col items-center">
                    <div
                      className={`w-10 h-10 rounded-full flex items-center justify-center font-semibold ${
                        isCompleted
                          ? 'bg-green-500 text-white'
                          : isActive
                          ? 'bg-neutral-900 text-white'
                          : 'bg-gray-200 text-neutral-600'
                      }`}
                    >
                      {isCompleted ? '✓' : index + 1}
                    </div>
                    <span
                      className={`mt-2 text-sm font-medium ${
                        isActive ? 'text-neutral-700' : 'text-neutral-600'
                      }`}
                    >
                      {step}
                    </span>
                  </div>
                  {index < 3 && (
                    <div
                      className={`flex-1 h-1 mx-4 ${
                        isCompleted ? 'bg-green-500' : 'bg-gray-200'
                      }`}
                    />
                  )}
                </React.Fragment>
              );
            })}
          </div>
        </div>

        {/* Error Message */}
        {error && (
          <div className="bg-red-50 border border-red-200 text-red-800 rounded-lg p-4 mb-6">
            <p className="font-medium">Error</p>
            <p className="text-sm">{error}</p>
          </div>
        )}

        {/* Step 1: Input Content */}
        {currentStep === 'input' && (
          <div className="bg-white rounded-lg shadow-sm p-6">
            <h2 className="text-xl font-bold text-neutral-900 mb-4">Enter Your Content</h2>
            <p className="text-neutral-600 mb-4">
              Paste the text content you want to convert into a podcast conversation.
            </p>
            <textarea
              className="w-full h-64 p-4 border border-gray-300 rounded-lg focus:ring-2 focus:ring-neutral-900/20 focus:border-transparent"
              placeholder="Enter your content here..."
              value={content}
              onChange={(e) => setContent(e.target.value)}
            />
            <div className="mt-4 flex justify-end">
              <button
                className="px-6 py-2 bg-neutral-900 text-white rounded-lg hover:bg-neutral-800 disabled:bg-gray-400 disabled:cursor-not-allowed"
                onClick={handleContentSubmit}
                disabled={loading || !content.trim()}
              >
                {loading ? 'Generating...' : 'Next: Choose Personas'}
              </button>
            </div>
          </div>
        )}

        {/* Step 2: Select Personas */}
        {currentStep === 'personas' && (
          <div className="bg-white rounded-lg shadow-sm p-6">
            <h2 className="text-xl font-bold text-neutral-900 mb-4">Choose Conversation Style</h2>
            <p className="text-neutral-600 mb-6">
              Select the pair of personas that will have the conversation
            </p>
            <div className="space-y-4">
              {personaOptions.map((option, index) => (
                <button
                  key={index}
                  className="w-full p-4 border-2 border-neutral-200 rounded-lg hover:border-neutral-700 hover:bg-neutral-100 transition-colors text-left"
                  onClick={() => handlePersonaSelect(option)}
                  disabled={loading}
                >
                  <div className="flex items-center justify-between">
                    <div>
                      <p className="font-semibold text-neutral-900">
                        {option.person1} ↔ {option.person2}
                      </p>
                    </div>
                    <svg
                      className="w-6 h-6 text-gray-400"
                      fill="none"
                      stroke="currentColor"
                      viewBox="0 0 24 24"
                    >
                      <path
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        strokeWidth={2}
                        d="M9 5l7 7-7 7"
                      />
                    </svg>
                  </div>
                </button>
              ))}
            </div>
            <div className="mt-6 flex justify-between">
              <button
                className="px-6 py-2 border border-gray-300 text-gray-700 rounded-lg hover:bg-neutral-50"
                onClick={() => setCurrentStep('input')}
              >
                Back
              </button>
            </div>
          </div>
        )}

        {/* Step 3: Select Scenario */}
        {currentStep === 'scenarios' && (
          <div className="bg-white rounded-lg shadow-sm p-6">
            <h2 className="text-xl font-bold text-neutral-900 mb-4">Choose Conversation Topic</h2>
            <p className="text-neutral-600 mb-2">
              Selected: <span className="font-semibold">{selectedPersonas?.person1}</span> and{' '}
              <span className="font-semibold">{selectedPersonas?.person2}</span>
            </p>
            <p className="text-neutral-600 mb-4">Select the conversation style or focus</p>
            <div className="mb-5 space-y-3">
              <div>
                <p className="text-xs font-semibold uppercase tracking-wide text-neutral-600 mb-2">
                  Learning Format
                </p>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  {PODCAST_FORMAT_OPTIONS.map((fmt) => (
                    <button
                      key={fmt.value}
                      type="button"
                      onClick={() => setFormatMode(fmt.value)}
                      className={`p-3 rounded-lg border text-left transition-colors ${
                        formatMode === fmt.value
                          ? 'border-neutral-900 bg-neutral-100 text-neutral-900'
                          : 'border-neutral-200 hover:border-neutral-400 text-neutral-800'
                      }`}
                    >
                      <p className="text-sm font-semibold">{fmt.label}</p>
                      <p className="text-xs text-neutral-600 mt-0.5">{fmt.description}</p>
                    </button>
                  ))}
                </div>
              </div>
              <div className="flex items-center gap-2">
                <span className="text-xs font-semibold uppercase tracking-wide text-neutral-600">
                  Length:
                </span>
                {(['concise', 'standard'] as const).map((len) => (
                  <button
                    key={len}
                    type="button"
                    onClick={() => setLengthMode(len)}
                    className={`px-3 py-1 rounded-md text-xs font-medium border ${
                      lengthMode === len
                        ? 'bg-neutral-900 text-white border-neutral-900'
                        : 'bg-white text-neutral-700 border-neutral-300 hover:bg-neutral-50'
                    }`}
                  >
                    {len === 'standard' ? 'Standard' : 'Concise'}
                  </button>
                ))}
              </div>
            </div>
            <div className="space-y-4">
              {scenarioOptions.map((option, index) => (
                <button
                  key={index}
                  className="w-full p-4 border-2 border-neutral-200 rounded-lg hover:border-neutral-700 hover:bg-neutral-100 transition-colors text-left"
                  onClick={() => handleScenarioSelect(option)}
                  disabled={loading}
                >
                  <div className="flex items-center justify-between">
                    <p className="font-semibold text-neutral-900">{option}</p>
                    <svg
                      className="w-6 h-6 text-gray-400"
                      fill="none"
                      stroke="currentColor"
                      viewBox="0 0 24 24"
                    >
                      <path
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        strokeWidth={2}
                        d="M9 5l7 7-7 7"
                      />
                    </svg>
                  </div>
                </button>
              ))}
            </div>
            <div className="mt-6 flex justify-between">
              <button
                className="px-6 py-2 border border-gray-300 text-gray-700 rounded-lg hover:bg-neutral-50"
                onClick={() => setCurrentStep('personas')}
              >
                Back
              </button>
            </div>
          </div>
        )}

        {/* Step 4: Generating */}
        {currentStep === 'generating' && (
          <div className="bg-white rounded-lg shadow-sm p-6">
            <div className="flex flex-col items-center justify-center py-10 space-y-4">
              <div className="animate-spin rounded-full h-14 w-14 border-b-2 border-neutral-800"></div>
              <div className="text-center">
                <h2 className="text-xl font-bold text-neutral-900 mb-1">Generating Your Podcast</h2>
                <p className="text-neutral-600 text-sm">
                  {activeJob?.progress_message || 'Creating conversation script and synthesizing audio...'}
                </p>
              </div>
              <div className="w-full max-w-sm space-y-1.5">
                <div className="flex items-center justify-between text-xs text-neutral-600">
                  <span className="capitalize">
                    {(activeJob?.current_stage || activeJob?.status || 'queued').replace(/_/g, ' ')}
                  </span>
                  <span className="font-mono">{activeJob?.progress_percent ?? 0}%</span>
                </div>
                <div className="h-2 w-full rounded-full bg-neutral-200 overflow-hidden">
                  <div
                    className="h-full bg-neutral-900 transition-all"
                    style={{ width: `${Math.min(100, Math.max(4, activeJob?.progress_percent ?? 0))}%` }}
                  />
                </div>
              </div>
              {activeJob && (
                <button
                  type="button"
                  onClick={handleCancelJob}
                  className="px-4 py-1.5 border border-neutral-300 text-neutral-700 rounded-lg text-sm hover:bg-neutral-50"
                >
                  Cancel Job
                </button>
              )}
            </div>
          </div>
        )}

        {/* Step 5: Complete */}
        {currentStep === 'complete' && audioUrl && (
          <div className="bg-white rounded-lg shadow-sm p-6 space-y-5">
            <AudioEpisodePlayer
              audioUrl={getMediaUrl(audioUrl) || audioUrl}
              title={episodeMeta?.episode_title || 'Generated Educational Podcast'}
              summary={episodeMeta?.summary}
              keyTakeaways={episodeMeta?.key_takeaways || []}
              person1={episodeMeta?.person1 || selectedPersonas?.person1}
              person2={episodeMeta?.person2 || selectedPersonas?.person2}
              chapters={episodeMeta?.chapters || []}
              transcript={episodeMeta?.transcript || []}
              durationSeconds={episodeMeta?.duration_seconds}
              ttsModel={episodeMeta?.tts_model}
            />
            <div className="flex flex-wrap gap-3">
              <button
                className="flex-1 px-6 py-2 bg-neutral-900 text-white rounded-lg hover:bg-neutral-800"
                onClick={resetFlow}
              >
                Create Another Podcast
              </button>
              <button
                className="px-4 py-2 border border-neutral-300 text-neutral-700 rounded-lg text-sm hover:bg-neutral-50"
                onClick={() => setLengthMode(lengthMode === 'standard' ? 'concise' : 'standard')}
              >
                Next length: {lengthMode === 'standard' ? 'Standard' : 'Concise'}
              </button>
            </div>
          </div>
        )}
      </div>
      </main>
    </div>
  );
};

export default PodcastPage;
