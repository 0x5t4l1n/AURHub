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
  const res = await fetch(`${BASE}${url}`, {
    ...options,
    headers,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || 'Request failed');
  }
  return res.json();
}

export interface AURSettings {
  helper: 'auto' | 'yay' | 'paru';
  check_aur: boolean;
}

export const api = {
  loadAURSettings: () => request<AURSettings>('/settings/aur'),
  saveAURSettings: (settings: AURSettings) =>
    request<AURSettings>('/settings/aur', { method: 'PUT', body: JSON.stringify(settings) }),
  // Packages
  searchPackages: (query: string, source = 'all', signal?: AbortSignal) =>
    request<SearchResult>(`/packages/search?q=${encodeURIComponent(query)}&source=${encodeURIComponent(source)}`, { signal }),

  getPackageInfo: (name: string, signal?: AbortSignal) =>
    request<Package>(`/packages/${encodeURIComponent(name)}`, { signal }),

  listInstalled: () =>
    request<InstalledResult>('/packages/installed'),

  installPackage: (name: string) => runOperation('install', name),

  removePackage: (name: string) => runOperation('remove', name),

  scanPackage: (name: string, signal?: AbortSignal) =>
    request<ScanResult>(`/packages/${encodeURIComponent(name)}/scan`, { signal }),

  // Updates
  checkUpdates: () =>
    request<UpdatesResult>('/updates/check'),

  applyUpdates: () => runOperation('upgrade'),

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
