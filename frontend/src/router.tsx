import { createBrowserRouter } from "react-router-dom";
import { AppShell } from "@/components/layout/AppShell";
import { RouteError } from "@/components/ErrorBoundary";
import NotFoundPage from "@/pages/NotFoundPage";
import { LogoMark } from "@/components/Logo";

/** Shown while the first lazy route chunk loads. */
function Splash() {
  return (
    <div className="grid min-h-screen place-items-center">
      <div className="flex flex-col items-center gap-4">
        <LogoMark size={64} />
        <div className="h-1 w-24 overflow-hidden rounded-full bg-fg/10">
          <div className="brand-gradient h-full w-1/2 animate-[shimmer_1.2s_linear_infinite] rounded-full" />
        </div>
      </div>
    </div>
  );
}

// Route-level code splitting keeps the first load small: CodeMirror and React Flow only load when needed.
const page = (loader: () => Promise<{ default: React.ComponentType }>) => ({
  lazy: async () => ({ Component: (await loader()).default }),
});

export const router = createBrowserRouter([
  {
    path: "/",
    element: <AppShell />,
    errorElement: <RouteError />,
    hydrateFallbackElement: <Splash />,
    children: [
      { index: true, ...page(() => import("@/pages/DashboardPage")) },
      { path: "new", ...page(() => import("@/pages/NewReviewPage")) },
      { path: "reviews", ...page(() => import("@/pages/ReviewsPage")) },
      { path: "reviews/:id", ...page(() => import("@/pages/review/ReviewPage")) },
      { path: "rules", ...page(() => import("@/pages/RulesPage")) },
      { path: "settings", ...page(() => import("@/pages/SettingsPage")) },
      { path: "*", Component: NotFoundPage },
    ],
  },
]);
