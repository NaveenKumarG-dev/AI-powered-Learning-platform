import { useEffect, useState } from 'react';
import { api } from '../services/http';

interface AuthenticatedMediaState {
  url: string;
  loading: boolean;
  error: string | null;
}

function needsAuthenticatedFetch(rawUrl?: string | null): boolean {
  if (!rawUrl) return false;
  const trimmed = rawUrl.trim();
  if (/^(blob|data):/i.test(trimmed)) return false;
  return /\/api\/media\//i.test(trimmed);
}

/**
 * Resolves protected `/api/media/*` URLs securely without exposing Bearer JWTs in query strings:
 * - For audio/video streams (`.mp4`, `.mp3`, `.webm`, `.wav`, `.m4a`): mints a short-lived,
 *   single-path HMAC stream URL via `POST /api/media/stream-token/` so native `<video>`/`<audio>`
 *   elements stream directly via HTTP `206 Partial Content` Range requests (no full-file RAM buffering!).
 * - For `.vtt` caption tracks or images: falls back to authenticated Blob fetch.
 */
function isStreamableMedia(rawUrl: string): boolean {
  return /\.(mp4|mp3|webm|wav|m4a)(\?|$)/i.test(rawUrl);
}

export function useAuthenticatedMediaUrl(rawUrl?: string | null): AuthenticatedMediaState {
  const [state, setState] = useState<AuthenticatedMediaState>(() => ({
    url: rawUrl && !needsAuthenticatedFetch(rawUrl) ? rawUrl : '',
    loading: Boolean(rawUrl && needsAuthenticatedFetch(rawUrl)),
    error: null,
  }));

  useEffect(() => {
    if (!rawUrl) {
      setState({ url: '', loading: false, error: null });
      return;
    }
    if (!needsAuthenticatedFetch(rawUrl)) {
      setState({ url: rawUrl, loading: false, error: null });
      return;
    }

    let cancelled = false;
    let objectUrl: string | null = null;
    setState({ url: '', loading: true, error: null });

    if (isStreamableMedia(rawUrl)) {
      api
        .post<{ stream_url: string }>('/media/stream-token/', { url: rawUrl })
        .then((res) => {
          if (cancelled) return;
          setState({ url: res.data.stream_url, loading: false, error: null });
        })
        .catch((err) => {
          if (cancelled) return;
          setState({
            url: '',
            loading: false,
            error: err?.response?.data?.detail || err?.message || 'Unable to authorize media stream.',
          });
        });
      return () => {
        cancelled = true;
      };
    }

    api
      .get<Blob>(rawUrl, {
        baseURL: rawUrl.startsWith('/') ? '' : undefined,
        responseType: 'blob',
        timeout: 120_000,
      })
      .then((res) => {
        if (cancelled) return;
        objectUrl = URL.createObjectURL(res.data);
        setState({ url: objectUrl, loading: false, error: null });
      })
      .catch((err) => {
        if (cancelled) return;
        setState({
          url: '',
          loading: false,
          error: err?.response?.data?.detail || err?.message || 'Unable to load protected media.',
        });
      });

    return () => {
      cancelled = true;
      if (objectUrl) {
        URL.revokeObjectURL(objectUrl);
      }
    };
  }, [rawUrl]);

  return state;
}
