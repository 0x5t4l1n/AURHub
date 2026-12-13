export type OperationAction = 'install' | 'remove' | 'upgrade';

export interface OperationResult {
  success: boolean;
  message: string;
}

export interface OperationJob {
  id: string;
  action: OperationAction;
  package: string | null;
  status: 'queued' | 'running' | 'succeeded' | 'failed' | 'cancelled';
  output: string;
  result: OperationResult | null;
}

let jobs: OperationJob[] = [];
const listeners = new Set<() => void>();

export function subscribeToOperations(listener: () => void) {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}

export function getOperations() {
  return jobs;
}

export function publishOperation(job: OperationJob) {
  const existing = jobs.findIndex(item => item.id === job.id);
  jobs = existing === -1
    ? [job, ...jobs].slice(0, 10)
    : jobs.map(item => item.id === job.id ? job : item);
  listeners.forEach(listener => listener());
}

export function dismissOperation(id: string) {
  jobs = jobs.filter(job => job.id !== id);
  listeners.forEach(listener => listener());
}
