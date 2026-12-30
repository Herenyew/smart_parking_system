import { Component, type ReactNode } from 'react';

export class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <main className="min-h-screen bg-[#1a1d29] text-white p-8 flex flex-col items-center justify-center gap-4">
        <h1 className="text-2xl font-bold">Something went wrong</h1>
        <p role="alert">We could not display this page. Please reload to try again.</p>
        <p className="text-gray-300">
          If you were booking, check Parking Sessions before submitting again. Reloading does not
          retry a booking or collect payment.
        </p>
        <button
          autoFocus
          onClick={() => window.location.reload()}
          className="bg-[#7a3a4a] rounded-xl px-6 py-3"
        >
          Reload and retry
        </button>
      </main>
    );
  }
}
