import { useTheme } from '../lib/theme';

interface StatusBarProps {
  version: string | null;
  mode: 'native' | 'container' | null;
  backendStatus: 'connected' | 'disconnected' | 'checking';
  installedCount: number;
  updatesCount: number;
}

export default function StatusBar({ mode, version, backendStatus, installedCount, updatesCount }: StatusBarProps) {
  const { theme } = useTheme();
  const isDark = theme === 'dark';

  const statusColor =
    backendStatus === 'connected'
      ? 'bg-green-500'
      : backendStatus === 'checking'
        ? 'bg-yellow-500'
        : 'bg-red-500';

  return (
    <footer
      className={`h-[24px] flex items-center px-3 text-[11px] gap-4 border-t flex-shrink-0 ${
        isDark
          ? 'bg-dark-panel border-dark-border text-dark-text-secondary'
          : 'bg-light-panel border-light-border text-light-text-secondary'
      }`}
    >
      <span className="flex items-center gap-1.5">
        <span className={`inline-block w-2 h-2 rounded-full ${statusColor}`} />
        Backend: {backendStatus}
      </span>

      {mode === 'container' && <span>Container mode · Catalog browsing only</span>}
      {mode === 'native' && (
        <>
          <span>Installed: {installedCount}</span>
          <span>Updates: {updatesCount}</span>
        </>
      )}

      <div className="flex-1" />

      <span>ArchStore{version && ` v${version}`}</span>
    </footer>
  );
}
