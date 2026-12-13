import { useState, useEffect, useCallback } from 'react';
import { useLocation, useMatch, useNavigate } from 'react-router-dom';
import { useTheme } from './lib/theme';
import { api } from './lib/api';
import Sidebar from './components/Sidebar';
import Toolbar from './components/Toolbar';
import StatusBar from './components/StatusBar';
import OperationProgress from './components/OperationProgress';
import Dashboard from './pages/Dashboard';
import SearchPage from './pages/Search';
import Installed from './pages/Installed';
import Updates from './pages/Updates';
import Categories from './pages/Categories';
import SettingsPage from './pages/Settings';
import PackageDetails from './pages/PackageDetails';
import type { Category, Page } from './types';

const navigationPages: Page[] = ['search', 'installed', 'updates', 'categories', 'settings'];

export default function App() {
  const { theme } = useTheme();
  const isDark = theme === 'dark';
  const routerNavigate = useNavigate();
  const location = useLocation();
  const selectedPackage = useMatch('/packages/:name')?.params.name;
  const activePage = selectedPackage ? 'package-details' : navigationPages.find(page => location.pathname === `/${page}`) ?? 'dashboard';
  const [searchQuery, setSearchQuery] = useState('');
  const [backendStatus, setBackendStatus] = useState<'connected' | 'disconnected' | 'checking'>('checking');
  const [version, setVersion] = useState<string | null>(null);
  const [mode, setMode] = useState<'native' | 'container' | null>(null);
  const [statusError, setStatusError] = useState('');
  const [installedCount, setInstalledCount] = useState(0);
  const [categories, setCategories] = useState<Category[] | null>(null);
  const [categoryError, setCategoryError] = useState('');
  const [updatesCount, setUpdatesCount] = useState(0);

  const refreshStatus = useCallback(() => {
    api.health()
      .then(({ mode, version }) => {
        setVersion(version);
        setMode(mode);
        setBackendStatus('connected');
        if (mode === 'native') {
          api.listInstalled().then(data => setInstalledCount(data.count)).catch(() => setStatusError('Could not refresh package counts.'));
          api.checkUpdates().then(data => setUpdatesCount(data.count)).catch(() => setStatusError('Could not refresh package counts.'));
        }
      })
      .catch(() => setBackendStatus('disconnected'));
  }, []);

  useEffect(() => { refreshStatus(); }, [refreshStatus]);

  useEffect(() => {
    let active = true;
    api.listCategories()
      .then(data => { if (active) setCategories(data.results); })
      .catch(() => { if (active) setCategoryError('Could not load categories.'); });
    return () => { active = false; };
  }, []);

  const handleSync = () => {
    setBackendStatus('checking');
    refreshStatus();
  };

  const nativeManagement = mode === 'native';

  const navigate = (page: Page) => {
    routerNavigate(page === 'dashboard' ? '/' : `/${page}`);
  };

  const openSearch = (query: string) => {
    setSearchQuery(query);
    navigate('search');
  };

  const selectPackage = (name: string) => {
    routerNavigate(`/packages/${encodeURIComponent(name)}`, { state: { fromApp: true } });
  };

  const goBack = () => {
    if (location.state?.fromApp) routerNavigate(-1);
    else routerNavigate('/');
  };

  const renderPage = () => {
    if (activePage === 'package-details' && selectedPackage) {
      return <PackageDetails key={selectedPackage} packageName={selectedPackage} onBack={goBack} nativeManagement={nativeManagement} />;
    }
    switch (activePage) {
      case 'dashboard':
        return <Dashboard categories={categories} categoryError={categoryError} onSearch={openSearch} nativeManagement={nativeManagement} onNavigate={navigate} onSelectPackage={selectPackage} />;
      case 'search':
        return <SearchPage initialQuery={searchQuery} onSelectPackage={selectPackage} />;
      case 'installed':
        return <Installed onSelectPackage={selectPackage} />;
      case 'updates':
        return <Updates onSelectPackage={selectPackage} onUpdatesLoaded={setUpdatesCount} />;
      case 'categories':
        return <Categories categories={categories} categoryError={categoryError} onSelectPackage={selectPackage} />;
      case 'settings':
        return <SettingsPage />;
      default:
        return <Dashboard categories={categories} categoryError={categoryError} onSearch={openSearch} nativeManagement={nativeManagement} onNavigate={navigate} onSelectPackage={selectPackage} />;
    }
  };

  return (
    <div className={`h-screen flex flex-col ${isDark ? 'bg-dark-bg text-dark-text' : 'bg-light-bg text-light-text'}`}>
      <div className="flex flex-1 min-h-0">
        <Sidebar nativeManagement={nativeManagement} activePage={activePage} onNavigate={navigate} />
        <div className="flex-1 flex flex-col min-w-0">
          <Toolbar nativeManagement={nativeManagement} onNavigate={navigate} onSync={handleSync} updatesCount={updatesCount} />
          <main className="flex-1 min-h-0 overflow-hidden">
            {statusError && <p role="alert" className="px-4 py-2 text-sm text-red-400">{statusError}</p>}
            {renderPage()}
          </main>
        </div>
      </div>
      <OperationProgress />
      <StatusBar
        mode={mode}
        version={version}
        backendStatus={backendStatus}
        installedCount={installedCount}
        updatesCount={updatesCount}
      />
    </div>
  );
}
