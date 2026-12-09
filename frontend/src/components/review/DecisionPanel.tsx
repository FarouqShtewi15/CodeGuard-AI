import { useEffect, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { Hourglass, MessageSquarePlus, RotateCcw, ShieldAlert, ShieldCheck, ThumbsUp } from "lucide-react";
import { usePatchReview } from "@/api/hooks";
import type { Decision, ReviewDetail } from "@/api/types";
import { Button } from "@/components/ui/Button";
import { Textarea } from "@/components/ui/Field";
import { useToast } from "@/components/ui/Toast";
import { useI18n } from "@/i18n";
import { cn } from "@/lib/cn";
import { DECISION } from "@/lib/styles";

const ICON = { none: Hourglass, approved: ShieldCheck, changes_requested: ShieldAlert } as const;

export function DecisionPanel({ review }: { review: ReviewDetail }) {
  const { t, fmt } = useI18n();
  const toast = useToast();
  const patch = usePatchReview(review.id);
  const saved = review.decision_note ?? "";
  const [note, setNote] = useState(saved);
  const [noteOpen, setNoteOpen] = useState(!!saved);

  useEffect(() => {
    setNote(review.decision_note ?? "");
    if (review.decision_note) setNoteOpen(true);
  }, [review.decision_note]);

  const tone = DECISION[review.decision];
  const Icon = ICON[review.decision];
  const dirty = note.trim() !== saved.trim();

  const save = (decision: Decision) => {
    patch.mutate(
      { decision, decision_note: note.trim() || null },
      {
        onSuccess: () => toast({ tone: decision === "changes_requested" ? "info" : "success", title: t(`decision.saved.${decision}`) }),
        onError: () => toast({ tone: "error", title: t("decision.failed") }),
      },
    );
  };

  const saveNote = () =>
    patch.mutate(
      { decision_note: note.trim() || null },
      {
        onSuccess: () => toast({ tone: "success", title: t("decision.note.saved") }),
        onError: () => toast({ tone: "error", title: t("decision.failed") }),
      },
    );

  const hint =
    review.decision === "none" || !review.decided_at
      ? t("decision.pending.hint")
      : t(review.decision === "approved" ? "decision.approved.hint" : "decision.changes_requested.hint", { when: fmt.relative(review.decided_at) });

  return (
    <section className="no-print card mb-6 overflow-hidden" aria-label={t("decision.title")}>
      <div className="flex flex-wrap items-center gap-x-5 gap-y-3 p-4 sm:px-5">
        <div className="flex min-w-0 flex-1 basis-64 items-center gap-3.5">
          <AnimatePresence mode="wait" initial={false}>
            <motion.div
              key={review.decision}
              initial={{ scale: 0.6, opacity: 0, rotate: -12 }} animate={{ scale: 1, opacity: 1, rotate: 0 }} exit={{ scale: 0.7, opacity: 0 }}
              transition={{ type: "spring", stiffness: 420, damping: 24 }}
              className={cn("grid size-11 shrink-0 place-items-center rounded-2xl border", tone.bg, tone.border, tone.text)}
            >
              <Icon className="size-5" aria-hidden />
            </motion.div>
          </AnimatePresence>
          <div className="min-w-0">
            <div className="flex items-center gap-2 font-display text-[15px] font-semibold tracking-tight">
              {t("decision.title")}
              <span className={cn("text-[13px] font-medium", tone.text)}>· {t(`decision.${review.decision}`)}</span>
            </div>
            <p className="mt-0.5 text-[13px] text-fg-muted">{hint}</p>
          </div>
          <Button
            variant="ghost"
            size="icon"
            onClick={() => setNoteOpen((o) => !o)}
            aria-expanded={noteOpen}
            aria-label={noteOpen ? t("decision.note.hide") : t("decision.note.add")}
            title={noteOpen ? t("decision.note.hide") : t("decision.note.add")}
            className={cn("ms-auto shrink-0", noteOpen && "bg-fg/8 text-fg")}
          >
            <MessageSquarePlus className="size-[18px]" />
          </Button>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant={review.decision === "approved" ? "outline" : "primary"}
            onClick={() => save("approved")}
            loading={patch.isPending && patch.variables?.decision === "approved"}
            disabled={review.decision === "approved" && !dirty}
            icon={<ThumbsUp className="size-4" />}
          >
            {t("decision.approve")}
          </Button>
          <Button
            variant={review.decision === "changes_requested" ? "outline" : "danger"}
            onClick={() => save("changes_requested")}
            loading={patch.isPending && patch.variables?.decision === "changes_requested"}
            disabled={review.decision === "changes_requested" && !dirty}
            icon={<ShieldAlert className="size-4" />}
          >
            {t("decision.request_changes")}
          </Button>
          {review.decision !== "none" && (
            <Button variant="ghost" onClick={() => save("none")} loading={patch.isPending && patch.variables?.decision === "none"} icon={<RotateCcw className="size-4" />}>
              {t("decision.reset")}
            </Button>
          )}
        </div>
      </div>

      <AnimatePresence initial={false}>
        {noteOpen && (
          <motion.div
            initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.22, ease: [0.22, 1, 0.36, 1] }}
            className="overflow-hidden"
          >
            <div className="flex flex-col gap-2 border-t border-line px-4 pb-4 pt-3 sm:px-5">
              <Textarea
                value={note}
                onChange={(e) => setNote(e.target.value)}
                maxLength={4000}
                rows={2}
                placeholder={t("decision.note.placeholder")}
                aria-label={t("decision.note.add")}
              />
              {dirty && (
                <div className="flex justify-end">
                  <Button size="sm" variant="secondary" onClick={saveNote} loading={patch.isPending && patch.variables?.decision === undefined}>
                    {t("decision.note.save")}
                  </Button>
                </div>
              )}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </section>
  );
}
