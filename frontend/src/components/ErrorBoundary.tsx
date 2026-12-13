import { Component, type ReactNode } from 'react';

export default class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidCatch(error: Error) {
    console.error('AURHub failed to render', error);
  }

  render() {
    if (this.state.failed) {
      return (
        <main className="p-6">
          <h1 className="text-xl font-semibold">AURHub encountered an error</h1>
          <button
            className="mt-4 rounded bg-arch-blue px-3 py-2 text-white"
            onClick={() => window.location.reload()}
          >
            Reload AURHub
          </button>
        </main>
      );
    }
    return this.props.children;
  }
}
