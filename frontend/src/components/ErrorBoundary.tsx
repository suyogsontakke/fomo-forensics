import { Component, type ErrorInfo, type ReactNode } from "react";

/** Catches render errors and failed lazy chunk loads (for example after the app was rebuilt while open)
 *  so the analyst sees a recoverable message instead of a blank page. */
export class ErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("FOMO view failed", error, info.componentStack);
  }

  render() {
    const { error } = this.state;
    if (!error) return this.props.children;
    const stale = /dynamically imported module|Importing a module script failed|module script/i.test(error.message);
    return (
      <div role="alert" className="mx-auto mt-10 max-w-lg rounded-sm border border-crimson-600/60 bg-crimson-700/15 p-5 text-sm text-coal-200">
        <h1 className="mb-2 font-serif text-xl text-ivory-100">{stale ? "FOMO was updated" : "This view failed to load"}</h1>
        <p>{stale
          ? "A newer build of FOMO is being served. Reload to continue; because sessions are kept in memory only, you will need to sign in again."
          : "Something went wrong while rendering this view. Your case data on the server is unchanged."}</p>
        <p className="mono mt-2 text-xs text-coal-400">{error.message}</p>
        <div className="mt-3 flex gap-3">
          <button className="rounded-sm bg-cyan-600 px-3 py-1.5 font-medium text-coal-950" onClick={() => window.location.reload()}>Reload</button>
          {!stale && <button className="underline" onClick={() => this.setState({ error: null })}>Try again</button>}
        </div>
      </div>
    );
  }
}
