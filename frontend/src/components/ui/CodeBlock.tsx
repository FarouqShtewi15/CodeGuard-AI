import { useMemo, useState } from "react";
import { Check, Copy } from "lucide-react";
import { cn } from "@/lib/cn";
import { highlightLines } from "@/lib/highlight";
import { useI18n } from "@/i18n";

interface Props {
  code: string;
  className?: string;
  /** Show a copy button. */
  copy?: boolean;
  lineNumbers?: boolean;
  startLine?: number;
  /** Highlight these (1-based, relative to startLine) lines. */
  highlight?: number[];
  maxHeight?: number | string;
  tone?: "default" | "bad" | "good";
}

const TONE = {
  default: "border-line bg-surface-2/60",
  bad: "border-critical/25 bg-critical/5",
  good: "border-ok/25 bg-ok/5",
};

export function CodeBlock({ code, className, copy = true, lineNumbers = false, startLine = 1, highlight, maxHeight, tone = "default" }: Props) {
  const { t } = useI18n();
  const [copied, setCopied] = useState(false);
  const lines = useMemo(() => {
    const l = highlightLines(code);
    return l.length > 1 && l[l.length - 1]!.length === 0 ? l.slice(0, -1) : l;
  }, [code]);

  const onCopy = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      /* clipboard unavailable */
    }
  };

  return (
    <div className={cn("group relative overflow-hidden rounded-xl border", TONE[tone], className)} dir="ltr">
      <pre className="code m-0 overflow-auto py-3" style={{ maxHeight }}>
        <code className="block min-w-max">
          {lines.map((toks, i) => {
            const no = startLine + i;
            const hl = highlight?.includes(i + 1);
            return (
              <div key={i} className={cn("flex px-4", hl && "bg-brand/10")}>
                {lineNumbers && <span className="me-4 inline-block w-8 shrink-0 select-none text-end text-fg-subtle">{no}</span>}
                <span className="whitespace-pre">
                  {toks.length === 0 ? "​" : toks.map((tok, k) => <span key={k} className={tok.cls}>{tok.text}</span>)}
                </span>
              </div>
            );
          })}
        </code>
      </pre>
      {copy && (
        <button
          type="button"
          onClick={onCopy}
          aria-label={t("action.copy")}
          className="absolute end-2 top-2 inline-flex h-7 items-center gap-1.5 rounded-lg border border-line-strong bg-surface/90 px-2 text-xs text-fg-muted opacity-0 backdrop-blur transition-opacity hover:text-fg focus:opacity-100 group-hover:opacity-100"
        >
          {copied ? <Check className="size-3.5 text-ok" /> : <Copy className="size-3.5" />}
          {copied ? t("action.copied") : t("action.copy")}
        </button>
      )}
    </div>
  );
}
