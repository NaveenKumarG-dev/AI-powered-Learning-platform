import { beforeEach, describe, expect, test, vi } from 'vitest';
import axios, { AxiosAdapter, AxiosResponse } from 'axios';
import {
  api,
  getAccessToken,
  getMediaUrl,
  resetRefreshMutexForTests,
  setAccessToken,
} from './http';

describe('http client security & single-flight refresh', () => {
  beforeEach(() => {
    setAccessToken(null);
    resetRefreshMutexForTests();
    vi.restoreAllMocks();
  });

  test('getMediaUrl resolves relative paths and rejects dangerous schemes', () => {
    expect(getMediaUrl('')).toBe('');
    expect(getMediaUrl('https://cdn.example.com/a.mp3')).toBe('https://cdn.example.com/a.mp3');
    expect(getMediaUrl('javascript:alert(1)')).toBe('');
    expect(getMediaUrl('data:text/html,<script>alert(1)</script>')).toBe('');
    expect(getMediaUrl('/api/media/podcasts/demo.mp3')).toContain('/api/media/podcasts/demo.mp3');
  });

  test('concurrent 401 responses trigger exactly one refresh request', async () => {
    setAccessToken('expired-token');
    let refreshCalls = 0;

    const refreshSpy = vi.spyOn(axios, 'post').mockImplementation(async () => {
      refreshCalls += 1;
      await new Promise((r) => setTimeout(r, 25));
      return { data: { access: 'fresh-access-token' } } as AxiosResponse;
    });

    const adapter: AxiosAdapter = async (config) => {
      const auth = config.headers?.Authorization;
      if (auth === 'Bearer fresh-access-token') {
        return {
          data: { ok: true, url: config.url },
          status: 200,
          statusText: 'OK',
          headers: {},
          config,
        };
      }
      throw {
        isAxiosError: true,
        config,
        response: { status: 401, data: { detail: 'expired' }, statusText: 'Unauthorized', headers: {}, config },
      };
    };

    const prevAdapter = api.defaults.adapter;
    api.defaults.adapter = adapter;

    try {
      const results = await Promise.all([
        api.get('/enrollments/'),
        api.get('/dashboard/'),
        api.get('/users/me/'),
      ]);

      expect(refreshCalls).toBe(1);
      expect(refreshSpy).toHaveBeenCalledTimes(1);
      expect(getAccessToken()).toBe('fresh-access-token');
      expect(results.map((r) => r.status)).toEqual([200, 200, 200]);
    } finally {
      api.defaults.adapter = prevAdapter;
    }
  });
});
