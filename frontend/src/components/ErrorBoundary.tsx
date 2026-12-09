import { Component, type ErrorInfo, type ReactNode } from "react";
import { isRouteErrorResponse, useRouteError, Link } from "react-router-dom";
import { AlertTriangle } from "lucide-react";
import { EmptyState } from "@/components/ui/Feedback";
import { buttonClass } from "@/components/ui/Button";
import { translate, readStoredLanguage } from "@/i18n";

function Fallback({ message }: { message?: string }) {
  const lang = readStoredLanguage();
  return (
    <div className="mx-auto max-w-xl py-20">
      <EmptyState
        icon={<AlertTriangle className="size-6" />}
        title={translate(lang, "error.title")}
        body={message || translate(lang, "error.boundary")}
        action={
          <div className="flex justify-center gap-2">
            <button type="button" className={buttonClass("secondary")} onClick={() => window.location.reload()}>
              {translate(lang, "action.retry")}
            </button>
            <Link to="/" className={buttonClass("primary")}>{translate(lang, "nav.dashboard")}</Link>
          </div>
        }
      />
    </div>
  );
}

export class ErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null };
  static getDerivedStateFromError(error: Error) {
    return { error };
  }
  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("UI error:", error, info.componentStack);
  }
  render() {
    return this.state.error ? <Fallback message={this.state.error.message} /> : this.props.children;
  }
}

/** Used as the router's errorElement (lazy-chunk failures, loader errors). */
export function RouteError() {
  const err = useRouteError();
  const message = isRouteErrorResponse(err) ? `${err.status} ${err.statusText}` : err instanceof Error ? err.message : undefined;
  return <Fallback message={message} />;
}
