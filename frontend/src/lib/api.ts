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
  const res = await fetch(`${BASE}${url}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || 'Request failed');
  }
  return res.json();
}

export const api = {
  // Packages
  searchPackages: (query: string, source = 'all') =>
    request<SearchResult>(`/packages/search?q=${encodeURIComponent(query)}&source=${source}`),

  getPackageInfo: (name: string) =>
    request<Package>(`/packages/${encodeURIComponent(name)}`),

  listInstalled: () =>
    request<InstalledResult>('/packages/installed'),

  installPackage: (name: string) =>
    trackWrite(() => request<{ success: boolean; message: string }>(`/packages/${encodeURIComponent(name)}/install`, { method: 'POST' })),

  removePackage: (name: string) =>
    trackWrite(() => request<{ success: boolean; message: string }>(`/packages/${encodeURIComponent(name)}/remove`, { method: 'POST' })),

  scanPackage: (name: string) =>
    request<ScanResult>(`/packages/${encodeURIComponent(name)}/scan`),

  // Updates
  checkUpdates: () =>
    request<UpdatesResult>('/updates/check'),

  applyUpdates: () =>
    trackWrite(() => request<{ success: boolean; message: string }>('/updates/apply', { method: 'POST' })),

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
