import { useState, useSyncExternalStore } from 'react';
import { api } from '../lib/api';
import { dismissOperation, getOperations, subscribeToOperations } from '../lib/operationProgress';

export default function OperationProgress() {
  const jobs = useSyncExternalStore(subscribeToOperations, getOperations);
  const [error, setError] = useState('');

  async function cancel(id: string) {
    setError('');
    try {
      await api.cancelOperation(id);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not cancel the operation.');
    }
  }

  if (!jobs.length) return null;

  return (
    <section aria-label="Package operations" className="max-h-64 overflow-y-auto border-t border-current p-3 text-sm">
      {error && <p role="alert" className="text-red-400">{error}</p>}
      {jobs.map(job => (
        <div key={job.id} className="mb-2">
          <div className="flex items-center gap-3">
            <span role="status" className="capitalize">
              {job.action}{job.package ? ` ${job.package}` : ''} · {job.status}
            </span>
            {job.status === 'queued' ? (
              <button className="underline" onClick={() => { void cancel(job.id); }}>Cancel</button>
            ) : job.status !== 'running' && (
              <button className="underline" onClick={() => dismissOperation(job.id)}>Dismiss</button>
            )}
          </div>
          {(job.output || job.result?.message) && (
            <pre className="max-h-32 overflow-auto whitespace-pre-wrap rounded border border-current p-2 text-xs">
              {job.output || job.result?.message}
            </pre>
          )}
        </div>
      ))}
    </section>
  );
}
