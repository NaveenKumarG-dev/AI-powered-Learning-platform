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
 * Resolves protected `/api/media/*` URLs via authenticated Axios blob fetch so native
 * `<video>`, `<track>`, and `<audio>` elements send the in-memory Bearer JWT without
 * exposing tokens in query strings or weakening ProtectedMediaView authorization.
 */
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
