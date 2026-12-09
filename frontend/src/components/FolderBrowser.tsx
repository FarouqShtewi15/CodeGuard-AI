import { useEffect, useState } from "react";
import { ArrowUp, Folder, FolderGit2, HardDrive, Home, Loader2 } from "lucide-react";
import { api } from "@/api/client";
import type { GitBrowse } from "@/api/types";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { errorMessage } from "@/components/ui/Feedback";
import { useI18n } from "@/i18n";
import { cn } from "@/lib/cn";
import { BRAND } from "@/lib/styles";

/** Pick a folder on the computer running CodeGuard (browsers can't hand a real folder path to a web page). */
export function FolderBrowser({
  open, start, onClose, onPick,
}: { open: boolean; start?: string; onClose: () => void; onPick: (path: string) => void }) {
  const { t } = useI18n();
  const [data, setData] = useState<GitBrowse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const go = async (path?: string) => {
    setLoading(true);
    setError(null);
    try {
      setData(await api.gitBrowse(path));
    } catch (e) {
      setError(errorMessage(e, t));
      if (!data) {
        try {
          setData(await api.gitBrowse());
        } catch {
          /* keep the error */
        }
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (open) void go(start?.trim() && !/^(https?|ssh):\/\//i.test(start.trim()) ? start.trim() : undefined);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={t("new.git.browse.title")}
      description={t("new.git.browse.sub")}
      className="max-w-2xl"
      footer={
        <>
          <span className="me-auto line-clamp-2 min-w-0 text-xs leading-snug text-fg-subtle">{data && !data.repo ? t("new.git.browse.notrepo") : null}</span>
          <Button variant="ghost" onClick={onClose}>{t("action.cancel")}</Button>
          <Button variant="primary" disabled={!data?.repo} onClick={() => data && onPick(data.path)} icon={<FolderGit2 className="size-4" />}>
            {t("new.git.browse.choose")}
          </Button>
        </>
      }
    >
      <div className="grid gap-3">
        {/* places */}
        {data && (
          <div className="flex flex-wrap gap-1.5" role="group" aria-label={t("new.git.browse.places")}>
            {data.places.map((p) => (
              <button
                key={p.path} type="button" onClick={() => void go(p.path)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-surface-2/60 px-2.5 py-1 text-xs text-fg-muted hover:bg-surface-3 hover:text-fg"
              >
                {p.name === "~" ? <Home className="size-3.5" /> : <HardDrive className="size-3.5" />}
                <span dir="ltr">{p.name === "~" ? t("new.git.browse.home") : p.name}</span>
              </button>
            ))}
          </div>
        )}

        {/* current folder */}
        <div className="flex items-center gap-2">
          <Button
            variant="secondary" size="icon-sm" disabled={!data?.parent || loading}
            onClick={() => data?.parent && void go(data.parent)} aria-label={t("new.git.browse.up")} title={t("new.git.browse.up")}
          >
            <ArrowUp className="size-4" />
          </Button>
          {/* rtl box + ltr text: a long path loses its start, not the folder you're in */}
          <div className="min-w-0 flex-1 truncate rounded-xl border border-line bg-surface-2/50 px-3 py-2 text-left font-mono text-[12.5px] [direction:rtl]" title={data?.path}>
            <bdi dir="ltr">{data?.path ?? "…"}</bdi>
          </div>
          {data?.repo && <Badge tone={BRAND} size="sm"><FolderGit2 className="size-3" />Git</Badge>}
        </div>

        {error && <p role="alert" className="rounded-xl border border-critical/30 bg-critical/10 px-3 py-2 text-[13px] text-critical">{error}</p>}

        {/* entries */}
        <ul className={cn("h-80 overflow-y-auto rounded-xl border border-line p-1", loading && "opacity-60")} aria-busy={loading}>
          {loading && !data && (
            <li className="grid h-full place-items-center text-fg-subtle"><Loader2 className="size-5 animate-spin" /></li>
          )}
          {data && data.entries.length === 0 && <li className="px-3 py-8 text-center text-[13px] text-fg-subtle">{t("new.git.browse.empty")}</li>}
          {data?.entries.map((e) => (
            <li key={e.path}>
              <div className="group flex items-center gap-1 rounded-lg hover:bg-fg/5">
                <button
                  type="button" onClick={() => void go(e.path)}
                  className="flex min-w-0 flex-1 items-center gap-2.5 rounded-lg px-2.5 py-1.5 text-start text-[13px] focus-visible:bg-fg/5 focus-visible:outline-none"
                >
                  {e.repo ? <FolderGit2 className="size-4 shrink-0 text-brand" /> : <Folder className="size-4 shrink-0 text-fg-subtle" />}
                  <span className="min-w-0 flex-1 truncate" dir="auto">{e.name}</span>
                </button>
                {e.repo && (
                  <Button variant="ghost" size="sm" className="me-1 shrink-0" onClick={() => onPick(e.path)}>
                    {t("new.git.open")}
                  </Button>
                )}
              </div>
            </li>
          ))}
        </ul>
      </div>
    </Dialog>
  );
}
