import type {
  SearchResult,
  InstalledResult,
  UpdatesResult,
  CategoriesResult,
  CategoryPackagesResult,
  Package,
  ScanResult,
} from '../types';
import { useSyncExternalStore } from 'react';

import { publishOperation, type OperationAction, type OperationJob } from './operationProgress';

const BASE = '/api';

// Tracks package write requests in flight in this tab so their buttons can be disabled.
let writesInFlight = 0;
const busyListeners = new Set<() => void>();

function subscribeWriteBusy(listener: () => void) {
  busyListeners.add(listener);
  return () => { busyListeners.delete(listener); };
}

function trackWrite<T>(run: () => Promise<T>): Promise<T> {
  writesInFlight += 1;
  busyListeners.forEach(l => l());
  return run().finally(() => {
    writesInFlight -= 1;
    busyListeners.forEach(l => l());
  });
}

/** True while a package write (install, remove, upgrade) started from this tab is running. */
export function useWriteBusy(): boolean {
  return useSyncExternalStore(subscribeWriteBusy, () => writesInFlight > 0);
}

async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const headers = new Headers(options?.headers);
  headers.set('Content-Type', 'application/json');
  if (options?.method && options.method !== 'GET' && options.method !== 'HEAD') {
    const { token } = await request<{ token: string }>('/write-token');
    headers.set('X-AURHub-Token', token);
  }
  const timeout = AbortSignal.timeout(65_000);
  const signal = options?.signal ? AbortSignal.any([options.signal, timeout]) : timeout;
  const res = await fetch(`${BASE}${url}`, {
    ...options,
    headers,
    signal,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || 'Request failed');
  }
  return res.json();
}

const updateCheckTtl = 120_000;
let cachedUpdates: { data: UpdatesResult; expires: number } | undefined;
let updateCheck: Promise<UpdatesResult> | undefined;

function checkUpdates(force = false): Promise<UpdatesResult> {
  if (updateCheck) return updateCheck;
  if (!force && cachedUpdates && cachedUpdates.expires > Date.now()) {
    return Promise.resolve(cachedUpdates.data);
  }
  updateCheck = request<UpdatesResult>(`/updates/check?refresh=${force}`)
    .then(data => {
      cachedUpdates = { data, expires: Date.now() + updateCheckTtl };
      return data;
    })
    .finally(() => { updateCheck = undefined; });
  return updateCheck;
}

async function runOperation(action: OperationAction, name?: string) {
  let job = await request<OperationJob>('/jobs', {
    method: 'POST',
    body: JSON.stringify({ action, package: name }),
  });
  publishOperation(job);
  while (job.status === 'queued' || job.status === 'running') {
    await new Promise(resolve => window.setTimeout(resolve, 750));
    job = await request<OperationJob>(`/jobs/${encodeURIComponent(job.id)}`);
    publishOperation(job);
  }
  if (!job.result?.success) {
    throw new Error(job.result?.message || 'Package operation cancelled');
  }
  return job.result;
}

export interface PackageOperation {
  id: number;
  action: string;
  package: string | null;
  success: 0 | 1;
  duration_ms: number;
  completed_at: number;
}

export interface AURSettings {
  helper: 'auto' | 'yay' | 'paru';
  check_aur: boolean;
}

export const api = {
  cancelOperation: async (id: string) => {
    const job = await request<OperationJob>(`/jobs/${encodeURIComponent(id)}`, { method: 'DELETE' });
    publishOperation(job);
  },
  recentOperations: () => request<{ results: PackageOperation[] }>('/operations'),
  loadAURSettings: () => request<AURSettings>('/settings/aur'),
  saveAURSettings: (settings: AURSettings) =>
    request<AURSettings>('/settings/aur', { method: 'PUT', body: JSON.stringify(settings) }),
  // Packages
  searchPackages: (query: string, source = 'all', offset?: number, limit?: number, sort?: string, signal?: AbortSignal) => {
    const params = new URLSearchParams({ q: query, source });
    if (offset !== undefined) params.set('offset', String(offset));
    if (limit !== undefined) params.set('limit', String(limit));
    if (sort !== undefined) params.set('sort', sort);
    return request<SearchResult>(`/packages/search?${params}`, { signal });
  },

  getPackageInfo: (name: string, signal?: AbortSignal) =>
    request<Package>(`/packages/${encodeURIComponent(name)}`, { signal }),

  listInstalled: () =>
    request<InstalledResult>('/packages/installed'),

  installPackage: (name: string) => trackWrite(() => runOperation('install', name)),

  removePackage: (name: string) => trackWrite(() => runOperation('remove', name)),

  previewRemoval: (name: string) =>
    request<{ packages: string[] }>(`/packages/${encodeURIComponent(name)}?dry_run=true`, { method: 'DELETE' }),

  scanPackage: (name: string, signal?: AbortSignal) =>
    request<ScanResult>(`/packages/${encodeURIComponent(name)}/scan`, { signal }),

  // Updates
  checkUpdates,

  applyUpdates: () => trackWrite(() => runOperation('upgrade')),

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
