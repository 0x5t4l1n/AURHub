import { afterEach, describe, expect, it, vi } from 'vitest';
import { api } from './api';

afterEach(() => vi.unstubAllGlobals());

describe('AURHub API client', () => {
  it('encodes the package search term and returns the response', async () => {
    const payload = { results: [], count: 0, query: 'a+b', source: 'aur' };
    const fetchMock = vi.fn().mockResolvedValue(Response.json(payload));
    vi.stubGlobal('fetch', fetchMock);
    await expect(api.searchPackages('a+b', 'aur')).resolves.toEqual(payload);
    expect(fetchMock).toHaveBeenCalledWith('/api/packages/search?q=a%2Bb&source=aur', expect.anything());
  });

  it('surfaces server error details', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(
      Response.json({ detail: 'Backend unavailable' }, { status: 503 }),
    ));
    await expect(api.health()).rejects.toThrow('Backend unavailable');
  });
});
