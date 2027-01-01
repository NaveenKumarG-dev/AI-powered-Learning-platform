import { useEffect, useMemo, useRef, useState } from 'react';
import { Headphones, Download, Clock, ListOrdered, MessageSquareText } from 'lucide-react';
import { cn } from './ui/utils';
import { useAuthenticatedMediaUrl } from '../../hooks/useAuthenticatedMediaUrl';

export interface AudioChapter {
  title: string;
  start_seconds: number;
  end_seconds?: number;
}

export interface AudioTranscriptTurn {
  index?: number;
  speaker: string;
  voice?: string;
  chapter_title?: string;
  text: string;
  start_seconds: number;
  end_seconds: number;
  duration_seconds?: number;
}

interface AudioEpisodePlayerProps {
  audioUrl: string;
  title: string;
  summary?: string;
  keyTakeaways?: string[];
  person1?: string;
  person2?: string;
  chapters?: AudioChapter[];
  transcript?: AudioTranscriptTurn[];
  durationSeconds?: number | null;
  ttsModel?: string;
  storageKey?: string;
}

function fmtTime(sec: number): string {
  const s = Math.max(0, Math.round(sec || 0));
  const m = Math.floor(s / 60);
  const r = s % 60;
  return `${m}:${r.toString().padStart(2, '0')}`;
}

/**
 * Consolidated Podcast / Educational Audio Player (Phase C: PQA-05).
 * Supports playback speed, interactive chapter jumps, synced speaker-badged
 * transcript with click-to-seek, resume playback, and MP3 download.
 */
export function AudioEpisodePlayer({
  audioUrl,
  title,
  summary,
  keyTakeaways = [],
  person1,
  person2,
  chapters = [],
  transcript = [],
  durationSeconds,
  ttsModel,
  storageKey,
}: AudioEpisodePlayerProps) {
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [currentTime, setCurrentTime] = useState(0);
  const [playbackRate, setPlaybackRate] = useState(1);
  const [tab, setTab] = useState<'transcript' | 'chapters'>('transcript');
  const resumeKey = storageKey || `lp_audio_pos:${audioUrl}`;
  const audioMedia = useAuthenticatedMediaUrl(audioUrl);
  const safeDownloadName = `${title.replace(/[^a-z0-9-_]+/gi, '_').slice(0, 60) || 'podcast'}.mp3`;

  useEffect(() => {
    const el = audioRef.current;
    if (!el || !audioMedia.url) return;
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
  }, [resumeKey, audioMedia.url]);

  const handleTimeUpdate = () => {
    const el = audioRef.current;
    if (!el) return;
    setCurrentTime(el.currentTime);
    try {
      localStorage.setItem(resumeKey, String(Math.floor(el.currentTime)));
    } catch {
      // Ignore storage errors
    }
  };

  const handleRateChange = (rate: number) => {
    setPlaybackRate(rate);
    if (audioRef.current) {
      audioRef.current.playbackRate = rate;
    }
  };

  const seekTo = (sec: number) => {
    if (!audioRef.current) return;
    audioRef.current.currentTime = Math.max(0, sec);
    audioRef.current.play().catch(() => undefined);
    setCurrentTime(Math.max(0, sec));
  };

  const activeTurnIndex = useMemo(() => {
    return transcript.findIndex((t) => currentTime >= t.start_seconds && currentTime <= t.end_seconds);
  }, [transcript, currentTime]);

  const activeChapterIndex = useMemo(() => {
    return chapters.findIndex(
      (c, idx) =>
        currentTime >= c.start_seconds &&
        currentTime < (c.end_seconds ?? chapters[idx + 1]?.start_seconds ?? Number.POSITIVE_INFINITY)
    );
  }, [chapters, currentTime]);

  return (
    <div className="space-y-5 p-4 sm:p-6 bg-[#fcfbf9] rounded-xl border border-neutral-200">
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-3 min-w-0">
          <div className="w-11 h-11 rounded-xl bg-neutral-900 text-white flex items-center justify-center shrink-0">
            <Headphones className="w-5 h-5" />
          </div>
          <div className="min-w-0">
            <h3 className="text-lg font-semibold text-neutral-900 leading-snug">{title}</h3>
            <p className="text-xs text-neutral-500 mt-0.5 flex flex-wrap items-center gap-2">
              {person1 && person2 && <span>{person1} &amp; {person2}</span>}
              {durationSeconds ? (
                <span className="inline-flex items-center gap-1">
                  <Clock className="w-3 h-3" /> {fmtTime(durationSeconds)}
                </span>
              ) : null}
              {ttsModel && <span className="px-1.5 py-0.5 rounded bg-neutral-200/70 text-[10px] font-medium">{ttsModel}</span>}
            </p>
          </div>
        </div>
        <a
          href={audioMedia.url || undefined}
          download={safeDownloadName}
          aria-disabled={!audioMedia.url}
          className={cn(
            'inline-flex items-center gap-1.5 text-xs font-medium px-3 py-1.5 rounded-lg border border-neutral-300 bg-white text-neutral-800 hover:bg-neutral-50',
            !audioMedia.url && 'opacity-50 pointer-events-none'
          )}
        >
          <Download className="w-3.5 h-3.5" /> Download MP3
        </a>
      </div>

      {summary && <p className="text-sm text-neutral-700 leading-relaxed">{summary}</p>}

      {/* Native Audio + Speed Controls */}
      <div className="bg-white border border-neutral-200 rounded-xl p-4 space-y-3">
        {audioMedia.error ? (
          <p className="text-sm text-rose-700">{audioMedia.error}</p>
        ) : (
          <audio
            ref={audioRef}
            controls
            preload="metadata"
            src={audioMedia.url || undefined}
            onTimeUpdate={handleTimeUpdate}
            className="w-full"
          />
        )}
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
          <span className="text-neutral-500">Playback position: {fmtTime(currentTime)} (auto-saved)</span>
          <div className="flex items-center gap-1">
            {[0.75, 1, 1.25, 1.5, 2].map((r) => (
              <button
                key={r}
                type="button"
                onClick={() => handleRateChange(r)}
                className={cn(
                  'px-2 py-1 rounded-md border text-[11px] font-medium transition-colors',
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
      </div>

      {/* Key Takeaways */}
      {keyTakeaways.length > 0 && (
        <div className="bg-white border border-neutral-200 rounded-xl p-4 space-y-2">
          <p className="text-xs font-semibold uppercase tracking-wider text-neutral-500">Key Takeaways</p>
          <ul className="space-y-1.5 list-disc list-inside text-sm text-neutral-800">
            {keyTakeaways.map((kt, idx) => (
              <li key={idx}>{kt}</li>
            ))}
          </ul>
        </div>
      )}

      {/* Chapters & Synced Transcript */}
      {(chapters.length > 0 || transcript.length > 0) && (
        <div className="bg-white border border-neutral-200 rounded-xl overflow-hidden">
          <div className="flex border-b border-neutral-200 bg-neutral-50">
            <button
              type="button"
              onClick={() => setTab('transcript')}
              className={cn(
                'flex-1 py-2.5 px-4 text-xs font-semibold flex items-center justify-center gap-1.5 border-b-2 transition-colors',
                tab === 'transcript'
                  ? 'border-neutral-900 text-neutral-900 bg-white'
                  : 'border-transparent text-neutral-500 hover:text-neutral-800'
              )}
            >
              <MessageSquareText className="w-3.5 h-3.5" /> Synced Transcript ({transcript.length})
            </button>
            <button
              type="button"
              onClick={() => setTab('chapters')}
              className={cn(
                'flex-1 py-2.5 px-4 text-xs font-semibold flex items-center justify-center gap-1.5 border-b-2 transition-colors',
                tab === 'chapters'
                  ? 'border-neutral-900 text-neutral-900 bg-white'
                  : 'border-transparent text-neutral-500 hover:text-neutral-800'
              )}
            >
              <ListOrdered className="w-3.5 h-3.5" /> Chapters ({chapters.length})
            </button>
          </div>

          <div className="max-h-72 overflow-y-auto divide-y divide-neutral-100">
            {tab === 'chapters' ? (
              chapters.map((ch, idx) => (
                <button
                  key={idx}
                  type="button"
                  onClick={() => seekTo(ch.start_seconds)}
                  className={cn(
                    'w-full text-left px-4 py-3 flex items-center justify-between gap-3 hover:bg-neutral-50 transition-colors',
                    idx === activeChapterIndex && 'bg-emerald-50/70'
                  )}
                >
                  <span className="text-sm font-medium text-neutral-900">{ch.title}</span>
                  <span className="text-xs font-mono text-neutral-500 shrink-0">{fmtTime(ch.start_seconds)}</span>
                </button>
              ))
            ) : (
              transcript.map((turn, idx) => {
                const isHost1 = person1 ? turn.speaker.toLowerCase() === person1.toLowerCase() : idx % 2 === 0;
                const active = idx === activeTurnIndex;
                return (
                  <button
                    key={idx}
                    type="button"
                    onClick={() => seekTo(turn.start_seconds)}
                    className={cn(
                      'w-full text-left px-4 py-3 space-y-1 hover:bg-neutral-50 transition-colors',
                      active && 'bg-amber-50/70 border-l-4 border-l-neutral-900'
                    )}
                  >
                    <div className="flex items-center justify-between gap-2 text-[11px]">
                      <span
                        className={cn(
                          'px-2 py-0.5 rounded-full font-semibold',
                          isHost1 ? 'bg-teal-50 text-teal-800' : 'bg-orange-50 text-orange-800'
                        )}
                      >
                        {turn.speaker}
                      </span>
                      <span className="font-mono text-neutral-400">{fmtTime(turn.start_seconds)}</span>
                    </div>
                    <p className="text-sm text-neutral-800 leading-relaxed">{turn.text}</p>
                  </button>
                );
              })
            )}
          </div>
        </div>
      )}
    </div>
  );
}
