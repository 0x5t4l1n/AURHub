import { useEffect, useState } from 'react';
import { useTheme } from '../lib/theme';
import { api, type AURSettings, type PackageOperation } from '../lib/api';

export default function SettingsPage() {
  const { theme, toggle } = useTheme();
  const isDark = theme === 'dark';
  const [health, setHealth] = useState<{ status: string; database: string; version: string; mode: 'native' | 'container' } | null>(null);
  const [healthLoading, setHealthLoading] = useState(true);
  const [aurSettings, setAurSettings] = useState<AURSettings | null>(null);
  const [aurStatus, setAurStatus] = useState('Loading AUR settings…');
  const [savingAur, setSavingAur] = useState(false);
  const [operations, setOperations] = useState<PackageOperation[]>([]);
  const [historyStatus, setHistoryStatus] = useState('Loading package operations…');
  const [cacheError, setCacheError] = useState('');
  const [clearing, setClearing] = useState(false);

  useEffect(() => {
    api.health().then(setHealth).catch(() => setHealth(null)).finally(() => setHealthLoading(false));
  }, []);

  useEffect(() => {
    if (health?.mode !== 'native') return;
    let current = true;
    api.loadAURSettings()
      .then(settings => {
        if (!current) return;
        setAurSettings(settings);
        setAurStatus('');
      })
      .catch(() => { if (current) setAurStatus('Could not load AUR settings.'); });
    return () => { current = false; };
  }, [health?.mode]);

  const saveAur = async (settings: AURSettings) => {
    setSavingAur(true);
    try {
      setAurSettings(await api.saveAURSettings(settings));
      setAurStatus('AUR settings saved.');
    } catch (err) {
      setAurStatus(err instanceof Error ? err.message : 'Could not save AUR settings.');
    } finally {
      setSavingAur(false);
    }
  };

  useEffect(() => {
    if (health?.mode !== 'native') return;
    let current = true;
    api.recentOperations()
      .then(({ results }) => {
        if (!current) return;
        setOperations(results);
        setHistoryStatus(results.length ? '' : 'No package operations recorded.');
      })
      .catch(() => {
        if (current) setHistoryStatus('Could not load package operations.');
      });
    return () => { current = false; };
  }, [health?.mode]);

  const handleClearCache = async () => {
    setClearing(true);
    setCacheError('');
    try {
      await api.clearCache();
    } catch (err) {
      setCacheError(err instanceof Error ? err.message : 'Could not clear the package cache.');
    } finally {
      setClearing(false);
    }
  };

  const panel = `border rounded-sm ${isDark ? 'bg-dark-panel border-dark-border' : 'bg-light-panel border-light-border'}`;
  const sec = isDark ? 'text-dark-text-secondary' : 'text-light-text-secondary';
  const sel = `px-2 py-1.5 text-sm border rounded-sm ${isDark ? 'bg-dark-bg border-dark-border text-dark-text' : 'bg-light-bg border-light-border text-light-text'}`;
  const hdr = `px-3 py-2 border-b text-lg font-medium ${isDark ? 'border-dark-border text-dark-text' : 'border-light-border text-light-text'}`;
  const row = `flex items-center justify-between px-3 py-2.5 border-b last:border-b-0 ${isDark ? 'border-dark-border' : 'border-light-border'}`;
  const btn = `px-3 py-1 text-xs border rounded-sm ${isDark ? 'border-dark-border text-dark-text-secondary hover:bg-dark-hover' : 'border-light-border text-light-text-secondary hover:bg-light-hover'} disabled:opacity-50`;

  return (
    <div className="p-4 space-y-4 overflow-y-auto h-full">
      <h1 className={`text-3xl font-semibold ${isDark ? 'text-dark-text' : 'text-light-text'}`}>Settings</h1>

      {health?.mode === 'native' && (
        <section className={panel}>
          <h2 className={hdr}>AUR Helper</h2>
          {aurSettings && (
            <>
              <label className={row}>
                <span className="text-sm">Helper used for AUR packages</span>
                <select value={aurSettings.helper} disabled={savingAur} className={sel}
                  onChange={event => { void saveAur({ ...aurSettings, helper: event.target.value as AURSettings['helper'] }); }}>
                  <option value="auto">Detect automatically</option>
                  <option value="yay">yay</option>
                  <option value="paru">paru</option>
                </select>
              </label>
              <label className={row}>
                <span className="text-sm">Include AUR packages in system update checks</span>
                <input type="checkbox" checked={aurSettings.check_aur} disabled={savingAur}
                  onChange={event => { void saveAur({ ...aurSettings, check_aur: event.target.checked }); }} />
              </label>
            </>
          )}
          {aurStatus && <p role="status" className="p-3 text-sm">{aurStatus}</p>}
        </section>
      )}

      <div className={panel}><div className={hdr}>Backend Status</div>
        <div className={row}><div className="text-sm">API Status</div>
          {healthLoading ? <span className={`text-sm ${sec}`}>Checking...</span> : health ? <span className="text-sm text-green-500 flex items-center gap-1.5"><span className="w-2 h-2 rounded-full bg-green-500 inline-block" />{health.status}</span> : <span className="text-sm text-red-400">Disconnected</span>}</div>
        <div className={row}><div className="text-sm">Database</div><span className={`text-sm ${sec}`}>{health?.database || 'Unknown'}</span></div>
        <div className={row}><div className="text-sm">API Version</div><span className={`text-sm font-mono ${sec}`}>{health?.version || '—'}</span></div>
      </div>

      {health?.mode === 'native' && <div className={panel}><div className={hdr}>Cache</div>
        <div className={row}><div><div className="text-sm">Package cache</div><div className={`text-xs mt-0.5 ${sec}`}>Cached metadata (TTL: 15min)</div></div>
          <button onClick={handleClearCache} disabled={clearing} className={btn}>{clearing ? 'Clearing...' : 'Clear Cache'}</button></div>
        {cacheError && <p role="alert" className="p-3 text-sm text-red-400">{cacheError}</p>}
      </div>}

      <div className={panel}><div className={hdr}>Appearance</div>
        <div className={row}><div><div className="text-sm">Theme</div><div className={`text-xs mt-0.5 ${sec}`}>Current: {theme}</div></div>
          <button onClick={toggle} className={btn}>{isDark ? 'Switch to Light' : 'Switch to Dark'}</button></div>
      </div>

      {health?.mode === 'native' && (
        <section className={panel}>
          <h2 className={hdr}>Package Operations</h2>
          {historyStatus && <p role="status" className="p-3 text-sm">{historyStatus}</p>}
          <ul>
            {operations.map(operation => (
              <li key={operation.id} className={row}>
                <span className="text-sm capitalize">{operation.action}{operation.package ? ` ${operation.package}` : ''}</span>
                <span className={sec}>
                  {operation.success ? 'Succeeded' : 'Failed'} · {new Date(operation.completed_at * 1000).toLocaleString()}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}

      <div className={panel}><div className={hdr}>About</div>
        <div className={row}><div className="text-sm">AURHub</div><span className={`text-sm font-mono ${sec}`}>{health?.version ? `v${health.version}` : '—'}</span></div>
        <div className={row}><div className="text-sm">License</div><span className={`text-sm ${sec}`}>GPL-3.0-or-later</span></div>
      </div>
    </div>
  );
}
