import { Fragment } from "react";
import { cn } from "@/lib/cn";

/** Renders `inline code` spans found in AI / engine text. Code is always isolated left-to-right (safe inside RTL prose). */
export function RichText({ text, className }: { text: string; className?: string }) {
  const parts = text.split(/(`[^`\n]+`)/g);
  return (
    <>
      {parts.map((part, i) =>
        part.length > 2 && part.startsWith("`") && part.endsWith("`") ? (
          <code
            key={i}
            dir="ltr"
            className={cn("mx-px rounded-md border border-line bg-surface-2/80 px-1.5 py-px font-mono text-[0.86em] text-fg [unicode-bidi:isolate]", className)}
          >
            {part.slice(1, -1)}
          </code>
        ) : (
          <Fragment key={i}>{part}</Fragment>
        ),
      )}
    </>
  );
}

export const stripCode = (s: string) => s.replace(/`/g, "");
