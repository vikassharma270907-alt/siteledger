// @vitest-environment node
import { afterEach, describe, expect, it, vi } from 'vitest';
import { API_BASE_URL, fetchHealth, getMediaUrl, verifyPhoto } from './api';

function jsonResponse(body: unknown, init: ResponseInit = {}): Response {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { 'Content-Type': 'application/json' },
    ...init,
  });
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

describe('api client', () => {
  it('surfaces the FastAPI detail message on HTTP errors', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        jsonResponse({ detail: 'Unknown artifact_id: FIX-99' }, { status: 404, statusText: 'Not Found' }),
      ),
    );
    await expect(fetchHealth()).rejects.toThrow('Unknown artifact_id: FIX-99');
  });

  it('falls back to the HTTP status when the error body has no detail', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(new Response('upstream failure', { status: 502, statusText: 'Bad Gateway' })),
    );
    await expect(fetchHealth()).rejects.toThrow('HTTP 502 Bad Gateway');
  });

  it('retries a GET once after a network error', async () => {
    vi.useFakeTimers();
    const fetchMock = vi
      .fn()
      .mockRejectedValueOnce(new TypeError('Failed to fetch'))
      .mockResolvedValueOnce(jsonResponse({ status: 'ok' }));
    vi.stubGlobal('fetch', fetchMock);

    const pending = fetchHealth();
    await vi.advanceTimersByTimeAsync(350);
    await expect(pending).resolves.toMatchObject({ status: 'ok' });
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it('never retries a POST', async () => {
    const fetchMock = vi.fn().mockRejectedValue(new TypeError('Failed to fetch'));
    vi.stubGlobal('fetch', fetchMock);
    await expect(
      verifyPhoto({ fixtureId: 'FIX-01', receivingBay: 'Bay A', mode: 'offline' }),
    ).rejects.toThrow(TypeError);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('sends fixture verification as JSON and scopes the project only when given', async () => {
    const fetchMock = vi.fn().mockImplementation(async () => jsonResponse({}));
    vi.stubGlobal('fetch', fetchMock);

    await verifyPhoto({ fixtureId: 'FIX-08', receivingBay: 'Bay D', mode: 'offline', projectId: 'holdout_chiller_ch01' });
    await verifyPhoto({ fixtureId: 'FIX-01', receivingBay: 'Bay A', mode: 'hybrid' });

    const [url, scoped] = fetchMock.mock.calls[0];
    expect(url).toBe(`${API_BASE_URL}/api/verify-photo`);
    expect(JSON.parse(scoped.body)).toEqual({
      fixture_id: 'FIX-08',
      receiving_bay: 'Bay D',
      mode: 'offline',
      project_id: 'holdout_chiller_ch01',
    });
    expect(JSON.parse(fetchMock.mock.calls[1][1].body)).not.toHaveProperty('project_id');
  });

  it('encodes media IDs into the media URL', () => {
    expect(getMediaUrl('RED-FIX 01/x')).toBe(`${API_BASE_URL}/api/media/RED-FIX%2001%2Fx`);
  });
});
