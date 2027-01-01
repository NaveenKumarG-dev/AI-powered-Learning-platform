import { useEffect, useMemo, useRef, useState } from 'react';
import { Video, Subtitles, ListOrdered, CheckCircle2, MessageSquareText } from 'lucide-react';
import { cn } from './ui/utils';
import { useAuthenticatedMediaUrl } from '../../hooks/useAuthenticatedMediaUrl';

export interface VideoChapterItem {
  scene_id: string;
  scene_type: string;
  title: string;
  start_seconds: number;
  end_seconds?: number;
}

export interface VideoTranscriptBeat {
  scene_id: string;
  scene_type?: string;
  chapter_title?: string;
  text: string;
  start_seconds: number;
  end_seconds: number;
}

interface EducationalVideoPlayerProps {
  videoUrl: string;
  captionsUrl?: string | null;
  title: string;
  learningObjective?: string;
  chapters?: VideoChapterItem[];
  transcript?: VideoTranscriptBeat[];
  qualityReport?: {
    passed?: boolean;
    distinct_scene_types?: string[];
    av_duration_delta_seconds?: number;
    mp4?: { av_duration_delta_seconds?: number; duration_seconds?: number };
  } | null;
  storageKey?: string;
}

function makeVideoPoster(title: string): string {
  const safe = (title || 'Educational Video').replace(/[<>&"']/g, '').slice(0, 60);
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="720" viewBox="0 0 1280 720"><rect width="1280" height="720" fill="#111827"/><rect x="64" y="64" width="1152" height="592" rx="28" fill="#1f2937" stroke="#374151" stroke-width="2"/><text x="640" y="330" text-anchor="middle" fill="#9ca3af" font-family="system-ui,sans-serif" font-size="22" letter-spacing="4">LEARNPATH VIDEO</text><text x="640" y="395" text-anchor="middle" fill="#f9fafb" font-family="system-ui,sans-serif" font-size="40" font-weight="700">${safe}</text></svg>`;
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
}

function fmtTime(sec: number): string {
  const s = Math.max(0, Math.round(sec || 0));
  const m = Math.floor(s / 60);
  const r = s % 60;
  return `${m}:${r.toString().padStart(2, '0')}`;
}

/**
 * Redesigned Educational Video Player (Phase C: PQA-04).
 * Includes native WebVTT captions, playback speed, interactive scene chapters,
 * synced narration transcript, QA badge, and resume-position persistence.
 * NOTE: Watching a video never automatically awards concept mastery.
 */
export function EducationalVideoPlayer({
  videoUrl,
  captionsUrl,
  title,
  learningObjective,
  chapters = [],
  transcript = [],
  qualityReport,
  storageKey,
}: EducationalVideoPlayerProps) {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const [currentTime, setCurrentTime] = useState(0);
  const [playbackRate, setPlaybackRate] = useState(1);
  const [tab, setTab] = useState<'chapters' | 'transcript'>('chapters');
  const resumeKey = storageKey || `lp_video_pos:${videoUrl}`;
  const videoMedia = useAuthenticatedMediaUrl(videoUrl);
  const captionsMedia = useAuthenticatedMediaUrl(captionsUrl);

  useEffect(() => {
    const el = videoRef.current;
    if (!el || !videoMedia.url) return;
    const applyResume = () => {
      try {
        const saved = Number(localStorage.getItem(resumeKey) || '0');
        if (Number.isFinite(saved) && saved > 2 && (!el.duration || saved < el.duration - 1)) {
          el.currentTime = saved;
        }
      } catch {
        // Ignore storage errors
      }
    };
    if (el.readyState >= 1) {
      applyResume();
    } else {
      el.addEventListener('loadedmetadata', applyResume, { once: true });
      return () => el.removeEventListener('loadedmetadata', applyResume);
    }
  }, [resumeKey, videoMedia.url]);

  const handleTimeUpdate = () => {
    const el = videoRef.current;
    if (!el) return;
    setCurrentTime(el.currentTime);
    try {
      localStorage.setItem(resumeKey, String(Math.floor(el.currentTime)));
    } catch {
      // Ignore storage errors
    }
  };

  const seekTo = (sec: number) => {
    if (!videoRef.current) return;
    videoRef.current.currentTime = Math.max(0, sec);
    videoRef.current.play().catch(() => undefined);
    setCurrentTime(Math.max(0, sec));
  };

  const setSpeed = (rate: number) => {
    setPlaybackRate(rate);
    if (videoRef.current) videoRef.current.playbackRate = rate;
  };

  const activeChapterIdx = useMemo(() => {
    return chapters.findIndex(
      (c, i) =>
        currentTime >= c.start_seconds &&
        currentTime < (c.end_seconds ?? chapters[i + 1]?.start_seconds ?? Number.POSITIVE_INFINITY)
    );
  }, [chapters, currentTime]);

  const activeBeatIdx = useMemo(() => {
    return transcript.findIndex((b) => currentTime >= b.start_seconds && currentTime <= b.end_seconds);
  }, [transcript, currentTime]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="text-lg font-semibold text-neutral-900 flex items-center gap-2">
            <Video className="w-5 h-5 text-neutral-700" /> {title}
          </h3>
          {learningObjective && <p className="text-xs text-neutral-600 mt-0.5">{learningObjective}</p>}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {qualityReport?.distinct_scene_types && (
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium bg-emerald-50 text-emerald-800 border border-emerald-200">
              <CheckCircle2 className="w-3 h-3" /> {qualityReport.distinct_scene_types.length} scene layouts
            </span>
          )}
          {captionsUrl && (
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium bg-blue-50 text-blue-800 border border-blue-200">
              <Subtitles className="w-3 h-3" /> Captions (CC)
            </span>
          )}
        </div>
      </div>

      <div className="rounded-xl overflow-hidden bg-neutral-950 border border-neutral-200 shadow-sm">
        {videoMedia.error ? (
          <div className="p-8 text-center text-sm text-rose-200">{videoMedia.error}</div>
        ) : (
          <video
            ref={videoRef}
            controls
            preload="metadata"
            poster={makeVideoPoster(title)}
            src={videoMedia.url || undefined}
            onTimeUpdate={handleTimeUpdate}
            className="w-full max-h-[520px]"
          >
            {captionsUrl && (
              <track
                kind="captions"
                srcLang="en"
                label="English"
                src={captionsMedia.url || undefined}
                default
              />
            )}
          </video>
        )}
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className="text-neutral-500">
          Position: {fmtTime(currentTime)} • Viewing does not auto-award mastery
        </span>
        <div className="flex items-center gap-1">
          {[0.75, 1, 1.25, 1.5, 2].map((r) => (
            <button
              key={r}
              type="button"
              onClick={() => setSpeed(r)}
              className={cn(
                'px-2 py-1 rounded-md border text-[11px] font-medium',
                playbackRate === r
                  ? 'bg-neutral-900 text-white border-neutral-900'
                  : 'bg-white text-neutral-700 border-neutral-200 hover:bg-neutral-100'
              )}
            >
              {r}×
            </button>
          ))}
        </div>
      </div>

      {(chapters.length > 0 || transcript.length > 0) && (
        <div className="bg-white border border-neutral-200 rounded-xl overflow-hidden">
          <div className="flex border-b border-neutral-200 bg-neutral-50">
            <button
              type="button"
              onClick={() => setTab('chapters')}
              className={cn(
                'flex-1 py-2.5 text-xs font-semibold flex items-center justify-center gap-1.5 border-b-2',
                tab === 'chapters' ? 'border-neutral-900 text-neutral-900 bg-white' : 'border-transparent text-neutral-500'
              )}
            >
              <ListOrdered className="w-3.5 h-3.5" /> Scenes ({chapters.length})
            </button>
            <button
              type="button"
              onClick={() => setTab('transcript')}
              className={cn(
                'flex-1 py-2.5 text-xs font-semibold flex items-center justify-center gap-1.5 border-b-2',
                tab === 'transcript' ? 'border-neutral-900 text-neutral-900 bg-white' : 'border-transparent text-neutral-500'
              )}
            >
              <MessageSquareText className="w-3.5 h-3.5" /> Transcript ({transcript.length})
            </button>
          </div>
          <div className="max-h-60 overflow-y-auto divide-y divide-neutral-100">
            {tab === 'chapters'
              ? chapters.map((ch, i) => (
                  <button
                    key={ch.scene_id + i}
                    type="button"
                    onClick={() => seekTo(ch.start_seconds)}
                    className={cn(
                      'w-full text-left px-4 py-2.5 flex items-center justify-between gap-2 hover:bg-neutral-50',
                      i === activeChapterIdx && 'bg-emerald-50/70'
                    )}
                  >
                    <div className="min-w-0">
                      <p className="text-sm font-medium text-neutral-900 truncate">{ch.title}</p>
                      <p className="text-[10px] uppercase tracking-wider text-neutral-500">{ch.scene_type.replace(/_/g, ' ')}</p>
                    </div>
                    <span className="text-xs font-mono text-neutral-500 shrink-0">{fmtTime(ch.start_seconds)}</span>
                  </button>
                ))
              : transcript.map((b, i) => (
                  <button
                    key={i}
                    type="button"
                    onClick={() => seekTo(b.start_seconds)}
                    className={cn(
                      'w-full text-left px-4 py-2.5 space-y-0.5 hover:bg-neutral-50',
                      i === activeBeatIdx && 'bg-amber-50/70 border-l-4 border-l-neutral-900'
                    )}
                  >
                    <div className="flex items-center justify-between text-[10px] text-neutral-500">
                      <span>{b.chapter_title}</span>
                      <span className="font-mono">{fmtTime(b.start_seconds)}</span>
                    </div>
                    <p className="text-xs text-neutral-800 leading-relaxed">{b.text}</p>
                  </button>
                ))}
          </div>
        </div>
      )}
    </div>
  );
}
