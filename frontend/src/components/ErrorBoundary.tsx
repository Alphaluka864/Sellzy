import { Component, type ReactNode } from "react";

// Without this, any error while rendering unmounts the whole app and the browser shows a blank page.
export default class ErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null };
  static getDerivedStateFromError(error: Error) { return { error }; }
  componentDidCatch(error: Error) { console.error("Sellzy crashed:", error); }
  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div role="alert" className="grid min-h-screen place-items-center bg-brand-mint p-4">
        <div className="max-w-lg rounded-2xl bg-white p-8 shadow-sm">
          <h1 className="text-lg font-bold text-slate-900">Something went wrong</h1>
          <p className="mt-2 text-sm text-slate-600">This page crashed. The message below helps find the cause (the browser console, F12, has more detail).</p>
          <pre className="mt-4 overflow-x-auto rounded-lg bg-slate-100 p-3 text-xs text-red-700">{this.state.error.message}</pre>
          <div className="mt-5 flex gap-3">
            <button className="btn-primary" onClick={() => location.reload()}>Reload</button>
            <button className="btn-outline" onClick={() => location.assign("/")}>Go to start page</button>
          </div>
        </div>
      </div>);
  }
}
