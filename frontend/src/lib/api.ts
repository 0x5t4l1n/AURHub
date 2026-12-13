import type {
  SearchResult,
  InstalledResult,
  UpdatesResult,
  CategoriesResult,
  CategoryPackagesResult,
  Package,
  ScanResult,
} from '../types';

import { publishOperation, type OperationAction, type OperationJob } from './operationProgress';

const BASE = '/api';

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

export const api = {
  cancelOperation: async (id: string) => {
    const job = await request<OperationJob>(`/jobs/${encodeURIComponent(id)}`, { method: 'DELETE' });
    publishOperation(job);
  },
  // Packages
  searchPackages: (query: string, source = 'all') =>
    request<SearchResult>(`/packages/search?q=${encodeURIComponent(query)}&source=${source}`),

  getPackageInfo: (name: string) =>
    request<Package>(`/packages/${encodeURIComponent(name)}`),

  listInstalled: () =>
    request<InstalledResult>('/packages/installed'),

  installPackage: (name: string) => runOperation('install', name),

  removePackage: (name: string) => runOperation('remove', name),

  scanPackage: (name: string) =>
    request<ScanResult>(`/packages/${encodeURIComponent(name)}/scan`),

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
