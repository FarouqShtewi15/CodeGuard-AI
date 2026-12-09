import { useCallback, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { FileX2 } from "lucide-react";
import type { ReviewDetail, SymbolChange } from "@/api/types";
import { useFile, useFindings } from "@/api/hooks";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/Feedback";
import { useI18n } from "@/i18n";
import { parseReviewLocation } from "@/lib/reviewNav";
import { useMediaQuery } from "@/lib/useMediaQuery";
import { DiffViewer, type DiffMode, type FocusTarget } from "./DiffViewer";
import { FileList } from "./FileList";
import { SymbolPanel } from "./SymbolPanel";
import { pickDefaultFile } from "./changeHelpers";

const MODE_KEY = "cg.diff.mode";
const WRAP_KEY = "cg.diff.wrap";

function readPref<T extends string>(key: string, allowed: T[], fallback: T): T {
  try {
    const v = localStorage.getItem(key) as T | null;
    if (v && allowed.includes(v)) return v;
  } catch {
    /* ignore */
  }
  return fallback;
}

function DiffSkeleton() {
  return (
    <div className="card p-4" aria-busy>
      <Skeleton className="mb-4 h-8 w-2/3" />
      {Array.from({ length: 14 }, (_, i) => (
        <Skeleton key={i} className="mb-2 h-4" style={{ width: `${40 + ((i * 37) % 55)}%` }} />
      ))}
    </div>
  );
}

export default function ChangesTab({ review }: { review: ReviewDetail }) {
  const { t } = useI18n();
  const [sp, setSp] = useSearchParams();
  const loc = parseReviewLocation(sp);
  const wide = useMediaQuery("(min-width: 1024px)");
  const [mode, setMode] = useState<DiffMode>(() => readPref<DiffMode>(MODE_KEY, ["split", "unified"], "split"));
  const [wrap, setWrap] = useState(() => readPref(WRAP_KEY, ["1", "0"], "1") === "1");
  const [nonce, setNonce] = useState(0);

  const selected = useMemo(
    () => review.files.find((f) => f.path === loc.file) ?? pickDefaultFile(review.files),
    [review.files, loc.file],
  );

  const fileQ = useFile(review.id, selected?.id);
  const findingsQ = useFindings(selected ? review.id : undefined, { file: selected?.path, lifecycle: ["introduced"] });

  const updateParams = useCallback(
    (mutate: (p: URLSearchParams) => void) =>
      setSp(
        (prev) => {
          const next = new URLSearchParams(prev);
          mutate(next);
          return next;
        },
        { replace: true },
      ),
    [setSp],
  );

  const selectFile = useCallback(
    (path: string) =>
      updateParams((p) => {
        p.set("file", path);
        p.delete("line");
        p.delete("side");
      }),
    [updateParams],
  );

  const jumpToSymbol = useCallback(
    (c: SymbolChange) => {
      const removed = c.status === "removed" || c.line_after === null;
      const line = removed ? c.line_before : c.line_after;
      if (!line) return;
      updateParams((p) => {
        p.set("line", String(line));
        if (removed) p.set("side", "before");
        else p.delete("side");
      });
      setNonce((n) => n + 1);
    },
    [updateParams],
  );

  const changeMode = (m: DiffMode) => {
    setMode(m);
    try {
      localStorage.setItem(MODE_KEY, m);
    } catch {
      /* ignore */
    }
  };
  const changeWrap = (w: boolean) => {
    setWrap(w);
    try {
      localStorage.setItem(WRAP_KEY, w ? "1" : "0");
    } catch {
      /* ignore */
    }
  };

  const focus: FocusTarget | undefined = loc.line ? { line: loc.line, side: loc.side ?? "after", nonce } : undefined;

  if (review.files.length === 0 || !selected) {
    return <div className="card"><EmptyState icon={<FileX2 className="size-6" />} title={t("changes.empty.title")} body={t("changes.empty.body")} /></div>;
  }

  return (
    <div className="grid items-start gap-5 lg:grid-cols-[300px_minmax(0,1fr)]">
      <aside className="min-w-0">
        <FileList files={review.files} selected={selected.path} onSelect={selectFile} />
      </aside>
      <section className="flex min-w-0 flex-col gap-4" aria-live="polite">
        {fileQ.isPending && <DiffSkeleton />}
        {fileQ.isError && <div className="card"><ErrorState error={fileQ.error} onRetry={() => void fileQ.refetch()} /></div>}
        {fileQ.data && (
          <>
            <SymbolPanel key={fileQ.data.id} symbols={fileQ.data.symbols} onJump={jumpToSymbol} />
            <DiffViewer
              key={fileQ.data.id}
              reviewId={review.id}
              file={fileQ.data}
              findings={findingsQ.data?.items ?? []}
              mode={mode}
              onModeChange={changeMode}
              canSplit={wide}
              wrap={wrap}
              onWrapChange={changeWrap}
              focus={focus}
            />
          </>
        )}
      </section>
    </div>
  );
}
