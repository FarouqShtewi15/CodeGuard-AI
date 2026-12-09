import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { AnimatePresence, motion } from "motion/react";
import { BookOpenCheck, FilePlus2, Settings2, LayoutDashboard, ListChecks, Menu as MenuIcon, Moon, Search, Sun, X, Languages, WifiOff } from "lucide-react";
import { Logo } from "@/components/Logo";
import { CommandPalette } from "@/components/layout/CommandPalette";
import { Button } from "@/components/ui/Button";
import { Kbd } from "@/components/ui/Feedback";
import { ApiError } from "@/api/client";
import { useConfig } from "@/api/hooks";
import { useI18n, type TKey } from "@/i18n";
import { useTheme } from "@/lib/theme";
import { providerText } from "@/lib/aiProvider";
import { cn } from "@/lib/cn";

const NAV: { to: string; key: TKey; icon: typeof LayoutDashboard; end?: boolean }[] = [
  { to: "/", key: "nav.dashboard", icon: LayoutDashboard, end: true },
  { to: "/new", key: "nav.new", icon: FilePlus2 },
  { to: "/reviews", key: "nav.reviews", icon: ListChecks },
  { to: "/rules", key: "nav.rules", icon: BookOpenCheck },
  { to: "/settings", key: "nav.settings", icon: Settings2 },
];

function NavList({ onNavigate }: { onNavigate?: () => void }) {
  const { t } = useI18n();
  return (
    <nav className="flex flex-col gap-1" aria-label="Primary">
      {NAV.map(({ to, key, icon: Icon, end }) => (
        <NavLink key={to} to={to} end={end} onClick={onNavigate} className="relative rounded-lg outline-none focus-visible:ring-2 focus-visible:ring-brand">
          {({ isActive }) => (
            <span
              className={cn(
                "relative flex h-10 items-center gap-3 rounded-lg px-3 text-[14.5px] transition-colors",
                isActive ? "bg-surface-2 font-semibold text-fg" : "text-fg-muted hover:bg-surface-2/70 hover:text-fg",
              )}
            >
              {isActive && <span className="absolute inset-y-2 start-0 w-0.5 rounded-full bg-brand" aria-hidden />}
              <Icon className={cn("size-[18px]", isActive ? "text-fg" : "text-fg-subtle")} aria-hidden />
              <span>{t(key)}</span>
            </span>
          )}
        </NavLink>
      ))}
    </nav>
  );
}

function AIStatus() {
  const { t } = useI18n();
  const { data } = useConfig();
  if (!data) return null;
  const { label, hint, live } = providerText(t, data.ai.provider, data.ai.model);
  return (
    <div className="border-t border-line px-1 pt-4">
      <div className="flex items-center gap-2 text-[13px] font-medium">
        <span className={cn("size-2 shrink-0 rounded-full", live ? "bg-ok" : "bg-fg-subtle")} aria-hidden />
        <span className="truncate">{label}</span>
      </div>
      <p className="mt-1.5 text-xs leading-relaxed text-fg-subtle">{hint}</p>
      <NavLink to="/settings" className="mt-1.5 inline-block text-xs font-medium text-brand hover:underline">
        {t(live ? "settings.change" : "settings.add_key")}
      </NavLink>
    </div>
  );
}

export function ThemeButton({ className }: { className?: string }) {
  const { theme, toggle } = useTheme();
  const { t } = useI18n();
  return (
    <Button variant="ghost" size="icon" onClick={toggle} aria-label={t("theme.toggle")} title={t("theme.toggle")} className={className}>
      <AnimatePresence mode="wait" initial={false}>
        <motion.span
          key={theme}
          initial={{ rotate: -60, opacity: 0, scale: 0.6 }} animate={{ rotate: 0, opacity: 1, scale: 1 }} exit={{ rotate: 60, opacity: 0, scale: 0.6 }}
          transition={{ duration: 0.18 }}
        >
          {theme === "dark" ? <Moon className="size-[18px]" /> : <Sun className="size-[18px]" />}
        </motion.span>
      </AnimatePresence>
    </Button>
  );
}

export function LangButton({ className }: { className?: string }) {
  const { t, toggleLang } = useI18n();
  return (
    <Button variant="ghost" size="md" onClick={toggleLang} aria-label={t("lang.toggle.label")} title={t("lang.toggle.label")} className={cn("gap-1.5 px-2.5 sm:px-3", className)}>
      <Languages className="size-[18px]" />
      <span className="hidden text-[13px] sm:inline">{t("lang.toggle")}</span>
    </Button>
  );
}

export function AppShell() {
  const { t, isRtl } = useI18n();
  const { data: config, error: configError } = useConfig();
  const [drawer, setDrawer] = useState(false);
  const [palette, setPalette] = useState(false);
  const location = useLocation();
  const navigate = useNavigate();

  useEffect(() => setDrawer(false), [location.pathname]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPalette((p) => !p);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const offline = configError instanceof ApiError && configError.status === 0;
  const pageKey = location.pathname.split("/").slice(0, 3).join("/");

  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[264px_minmax(0,1fr)]">
      <a href="#main" className="sr-only z-[300] rounded-lg bg-surface px-4 py-2 focus:not-sr-only focus:fixed focus:start-4 focus:top-4">
        {t("nav.skip")}
      </a>

      {/* ---- desktop sidebar */}
      <aside className="sticky top-0 hidden h-screen flex-col gap-6 border-e border-line bg-surface px-4 py-5 lg:flex">
        <button type="button" onClick={() => navigate("/")} className="rounded-xl px-1.5 py-1 text-start" aria-label={t("app.name")}>
          <Logo />
        </button>
        <NavList />
        <div className="mt-auto flex flex-col gap-3">
          <AIStatus />
          <div className="flex items-center justify-between px-1">
            <span className="text-xs text-fg-subtle">{config && t("footer.version", { version: config.version })}</span>
            <div className="flex items-center gap-0.5">
              <LangButton />
              <ThemeButton />
            </div>
          </div>
        </div>
      </aside>

      <div className="flex min-w-0 flex-col">
        {/* ---- top bar */}
        <header className="no-print sticky top-0 z-40 flex h-16 items-center gap-3 border-b border-line bg-bg px-4 sm:px-6 lg:px-8">
          <Button variant="ghost" size="icon" className="lg:hidden" onClick={() => setDrawer(true)} aria-label={t("nav.menu")}>
            <MenuIcon className="size-5" />
          </Button>
          <div className="lg:hidden"><Logo compact /></div>
          <button
            type="button"
            onClick={() => setPalette(true)}
            className="group flex h-10 min-w-0 flex-1 items-center gap-3 rounded-lg border border-line-strong bg-surface px-3.5 text-sm text-fg-subtle transition-colors hover:border-fg-subtle/60 lg:max-w-md lg:flex-none lg:basis-full"
          >
            <Search className="size-4" aria-hidden />
            <span className="flex-1 truncate text-start">{t("palette.placeholder")}</span>
            <span className="hidden items-center gap-1 sm:flex"><Kbd>Ctrl</Kbd><Kbd>K</Kbd></span>
          </button>
          <div className="ms-auto flex items-center lg:hidden">
            <LangButton className="px-2" />
            <ThemeButton />
          </div>
        </header>

        {offline && (
          <div className="flex items-center gap-2 border-b border-medium/30 bg-medium/10 px-6 py-2 text-[13px] text-medium">
            <WifiOff className="size-4" /> {t("offline.banner")}
          </div>
        )}

        <main id="main" className="mx-auto w-full max-w-[1440px] flex-1 px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
          <AnimatePresence mode="wait" initial={false}>
            <motion.div
              key={pageKey}
              initial={false} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}
              transition={{ duration: 0.22, ease: [0.22, 1, 0.36, 1] }}
            >
              <Outlet />
            </motion.div>
          </AnimatePresence>
        </main>
      </div>

      {/* ---- mobile drawer */}
      <AnimatePresence>
        {drawer && (
          <div className="fixed inset-0 z-[90] lg:hidden">
            <motion.div className="absolute inset-0 bg-black/45" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => setDrawer(false)} />
            <motion.aside
              className="glass absolute inset-y-0 start-0 flex w-[280px] flex-col gap-6 rounded-none border-0 border-e px-4 py-5"
              initial={{ x: isRtl ? 300 : -300 }} animate={{ x: 0 }} exit={{ x: isRtl ? 300 : -300 }}
              transition={{ type: "spring", stiffness: 380, damping: 36 }}
            >
              <div className="flex items-center justify-between">
                <Logo />
                <Button variant="ghost" size="icon-sm" onClick={() => setDrawer(false)} aria-label={t("action.close")}><X className="size-4" /></Button>
              </div>
              <NavList onNavigate={() => setDrawer(false)} />
              <div className="mt-auto"><AIStatus /></div>
            </motion.aside>
          </div>
        )}
      </AnimatePresence>

      <CommandPalette open={palette} onClose={() => setPalette(false)} />
    </div>
  );
}
