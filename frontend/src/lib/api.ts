import type {
  SearchResult,
  InstalledResult,
  UpdatesResult,
  CategoriesResult,
  CategoryPackagesResult,
  Package,
  ScanResult,
} from '../types';

const BASE = '/api';

async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const timeout = AbortSignal.timeout(options?.method ? 660_000 : 65_000);
  const signal = options?.signal ? AbortSignal.any([timeout, options.signal]) : timeout;
  const res = await fetch(`${BASE}${url}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
    signal,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || 'Request failed');
  }
  return res.json();
}

export const api = {
  // Packages
  searchPackages: (query: string, source = 'all', signal?: AbortSignal) =>
    request<SearchResult>(`/packages/search?q=${encodeURIComponent(query)}&source=${encodeURIComponent(source)}`, { signal }),

  getPackageInfo: (name: string, signal?: AbortSignal) =>
    request<Package>(`/packages/${encodeURIComponent(name)}`, { signal }),

  listInstalled: () =>
    request<InstalledResult>('/packages/installed'),

  installPackage: (name: string) =>
    request<{ success: boolean; message: string }>(`/packages/${encodeURIComponent(name)}/install`, { method: 'POST' }),

  removePackage: (name: string) =>
    request<{ success: boolean; message: string }>(`/packages/${encodeURIComponent(name)}/remove`, { method: 'POST' }),

  scanPackage: (name: string, signal?: AbortSignal) =>
    request<ScanResult>(`/packages/${encodeURIComponent(name)}/scan`, { signal }),

  // Updates
  checkUpdates: () =>
    request<UpdatesResult>('/updates/check'),

  applyUpdates: () =>
    request<{ success: boolean; message: string }>('/updates/apply', { method: 'POST' }),

  // Categories
  listCategories: () =>
    request<CategoriesResult>('/categories'),

  getCategoryPackages: (name: string) =>
    request<CategoryPackagesResult>(`/categories/${encodeURIComponent(name)}`),

  // Health
  health: () =>
    request<{ status: string; database: string; version: string; mode: 'native' | 'container' }>('/health'),

  // Cache
  clearCache: () =>
    request<{ status: string; message: string }>('/cache/clear', { method: 'POST' }),
};
